"""The ci task: each red job rerun or fixed, one check at a time.

For the configured jobs: where a job has ``rerun`` and has not been rerun on
this head, it runs again, and the task ends there for the next cast to read.
Otherwise an agent reads the job's log and fixes it; a job with a ``gate``
then goes round the repair loop against it, ``fast`` between rounds, and one
without is committed as the agent left it. A ``covering`` job's gap is
measured here and covered with tests, and an agent that did not write those
tests judges them before they are committed. Each job's fix is a commit of its own,
and a job gets one check fixed per cast however many of its matrix entries are
red. A job that stands the branch down ends the task, and the checks behind it
are named. A fix that changes nothing leaves its job red, and the row says it
passes here. A branch whose merge was committed leaves ci for the next cast:
the push starts a run of its own.
"""

from typing import TypeVar

from vekna.lexicon import step

from cabinet.gates.ritual.vekna.heal.agents import agent_for, asked, session
from cabinet.gates.ritual.vekna.heal.repair import gave_up, repaired
from cabinet.pacts.agent import Fallen, Misread
from cabinet.pacts.forge import ForgeError
from cabinet.pacts.heal import (
    Chart,
    CloseGap,
    JobGate,
    JudgeTests,
    LandJob,
    MendJob,
    PickJob,
    RerunJobs,
    SetAside,
    StandDown,
    Tend,
)
from cabinet.pacts.healing import AnyBranch, Work
from cabinet.pacts.project import CiJob
from cabinet.pacts.repairs import Fixed, Judged, Reading, Stalled
from cabinet.pacts.scm import ScmError
from cabinet.pacts.services import services

_WorkT = TypeVar("_WorkT", bound=Work)
_NextT = TypeVar("_NextT", bound=AnyBranch)


# A job loop's name for the check in hand: the budget it spends, and the
# session every round continues, from the mend that read the log through the
# gate. The next job starts on a session of its own.
def _loop(work: Work, name: str) -> str:
    return f"{name}-{work.in_hand.check.name}"


# Rerun first, wherever the job asks for it. Whatever went again is CI's to
# answer, so the task ends there: a fix pushed on top would start a run of its
# own and waste the rerun. The next cast reads the result. A rerun is a
# flake's second chance, not a loop: a check this head has already run more
# than once is fixed instead.
@step
async def rerun_jobs(work: RerunJobs) -> Tend | PickJob:
    project = work.run.project
    forge = services().forge(project)
    went: list[str] = []
    notes: list[str] = []
    for red in work.red:
        check = red.check
        if not red.job.rerun:
            continue
        try:
            if await forge.runs(work.pr.branch, check) > 1:
                continue
            await forge.rerun(check)
            went.append(check.name)
        except ForgeError as error:
            notes.append(str(error))
    if went:
        notes.append(f"reran {', '.join(went)}")
        return work.noting(*notes).to(Tend)
    return work.noting(*notes).one_per_job().to(PickJob)


# The next red check, handed to the loop that fixes its kind of job.
@step
def pick_job(work: PickJob) -> Tend | CloseGap | MendJob:
    if not work.red:
        return work.to(Tend)
    if work.in_hand.job.covering:
        return work.to(CloseGap)
    return work.to(MendJob)


# The agent reads how the job failed on CI and fixes it. A job with a gate
# then goes round the repair loop against it, in the same session; one without
# is committed as the agent left it, and the push is what checks it.
@step
async def mend_job(work: MendJob) -> PickJob | JobGate | LandJob | Chart:
    project = work.run.project
    check = work.in_hand.check
    gate = work.in_hand.job.gate
    try:
        log = await services().forge(project).log(check)
    except ForgeError as error:
        # The gate can still find what the log would have said.
        if gate:
            return work.noting(str(error)).to(JobGate)
        return work.passed_over(str(error)).to(PickJob)
    prompt = services().prompts.fix_job(
        project, services().verdicts.logged(log), job=check.name, gate=gate
    )
    escalated = services().sizes.escalates(red=len(work.red))
    if fallen := await asked(
        work, prompt, key=_loop(work, job_gate.name), escalated=escalated
    ):
        return work.abandoned(fallen.reason).to(Chart)
    return work.to(JobGate) if gate else work.to(LandJob)


# A job's repair loop. Standing down ends the ci task, so the checks still
# behind the one in hand are named rather than carried off unread.
async def _mended(
    work: _WorkT, against: CiJob, *, name: str, then: type[_NextT]
) -> _NextT | _WorkT | StandDown | Chart:
    went = await repaired(work, against, name=name, then=then)
    return went.leaving_red() if isinstance(went, StandDown) else went


# The job's gate, repaired until it is green: the merge's loop, run against
# the job's own commands.
@step
async def job_gate(work: JobGate) -> JobGate | LandJob | StandDown | Chart:
    name = _loop(work, job_gate.name)
    return await _mended(work, work.in_hand.job, name=name, then=LandJob)


# Close the coverage gap, repairing a red suite like any other gate. The first
# measurement is the whole one, because it decides whether there is a gap at
# all; a repair round re-runs the fast one, or the single task that broke.
@step
async def close_gap(work: CloseGap) -> CloseGap | JudgeTests | StandDown | Chart:
    # Anything but the full measurement is a reason to spend the full
    # measurement, not a branch that is covered.
    name = _loop(work, close_gap.name)
    went = await _mended(work, work.in_hand.job, name=name, then=JudgeTests)
    # Green hands a loop its budget back, and this loop is not done: the judge
    # may send the tests back, and that round is paid from what bought them.
    return went.but(budgets=work.budgets) if isinstance(went, JudgeTests) else went


# The number is whole, which says the lines ran and nothing of what was
# asserted about them. So the tests are read by an agent that did not write
# them, in a session of its own, before they are committed. A test it fails
# goes back to its writer on the coverage loop's budget, and is measured and
# judged again. A loop that paid for no attempt bought no test, and is not
# judged. A judge that answers in the wrong shape has judged nothing: the
# tests are committed, and the row says so.
@step
async def judge_tests(work: JudgeTests) -> CloseGap | LandJob | StandDown | Chart:
    name = _loop(work, close_gap.name)
    if not work.spent(name):
        return work.to(LandJob)
    project = work.run.project
    read = await agent_for(work).ask_for(
        services().prompts.judge_tests(project),
        output=Judged,
        job="review",
        key=session(work, _loop(work, judge_tests.name)),
    )
    if isinstance(read, Fallen):
        return work.abandoned(read.reason).to(Chart)
    if isinstance(read, Misread):
        unread = f"the tests for the coverage gap were not judged: {read.reason}"
        return work.noting(unread).cleared(name).to(LandJob)
    return await _ruled(work, read, name=name)


# What the judge's reading comes to for the branch: its tests landed, the
# branch stood down with the weak ones named, or the writer asked again in the
# session that wrote them.
async def _ruled(
    work: JudgeTests, read: Judged, *, name: str
) -> CloseGap | LandJob | StandDown | Chart:
    ruling = services().repairs.judged(
        Reading(
            project=work.run.project,
            weak=read.weak,
            fast=work.in_hand.job.fast,
            spent=work.spent(name),
            bound=work.run.bound,
            seen=work.run.seen,
        )
    )
    if isinstance(ruling, Fixed):
        return work.cleared(name).to(LandJob)
    if isinstance(ruling, Stalled):
        return gave_up(work, ruling.reason, ruling.seen).to(StandDown).leaving_red()
    escalated = services().sizes.escalates(red=len(work.red), spent=work.spent(name))
    if fallen := await asked(work, ruling.asking, key=name, escalated=escalated):
        return work.abandoned(fallen.reason).to(Chart)
    return work.but(gate=ruling.next_gate).charged(name).to(CloseGap)


# Each job's fix is a commit of its own. A fix that changed nothing is no
# commit at all, and no fix either: green here and red on CI, the job is left
# red and the row says so.
@step
async def land_job(work: LandJob) -> PickJob | SetAside:
    name = work.in_hand.check.name
    message = (
        "test: cover the lines this branch changes"
        if work.in_hand.job.covering
        else f"fix: make the {name} job green"
    )
    try:
        committed = await services().scm(work.run.project).commit(message)
    except ScmError as error:
        return work.noting(f"could not commit the {name} fix: {error}").to(SetAside)
    if not committed:
        return work.passed_over(f"`{name}` passes here; CI is still red").to(PickJob)
    return work.landed().to(PickJob)
