"""The cast: mustering the pull requests, surveying each, and the report.

``heal.mine`` surveys every open pull request of yours not wearing the wait
label, oldest-modified first, and works none of them itself: each one with
work goes to a ``heal.pr`` of its own, queued on the daemon, which runs it in
a pooled worktree, and the cast reports which cast took which branch and ends.
With no daemon listening it says so and fails. ``heal.pr`` takes the pull
request it is given the number of; ``heal.this`` and the task rituals take the
pull request of the branch at the cwd. A task ritual is ``heal.this`` that may
work one task and no other.

``heal.main`` takes no pull request: it reads the configured CI jobs on the
base. Where one is red and no fix of yours is open, it cuts
``main_fix_branch`` from the base as the remote has it, fixes each red job
the way the ci task does, without the rerun, pushes, and opens a pull
request. A branch its gate will not go green on is opened all the same, and
the pull request says what stopped it. Where nothing was committed, nothing
is opened.

``fabricate`` takes no pull request either: it takes one open issue of yours
by number, names the branch ``issue_branch`` gives it, and hands both to the
plan. It ends first where nobody attends the cast, where the issue is an epic,
where a pull request of yours is already open on a branch for the issue, and
where the branch it would cut is already here.

The surveys share one fetch of the remote, made after the pull requests are
listed. Each pull request is surveyed first: whether it is behind its base,
which of the configured CI jobs are red, how many review threads are open, and
which labels it wears. That becomes its todo list, in the order a cast works it:
merge, ci, review, answer, guide. Facts make a todo; the reviewed and qa labels
only take one away. The list is printed a line per pull request as it is read.
With ``--plan-only true`` that is all: no checkout, no commit, no label.

A branch whose tasks have run out is surveyed again, and what that finds is
worked in the same cast: the review's comments are threads to answer, and a
branch with nothing else left gets its guide. No task is handed to a branch
twice in one cast, so a survey that finds nothing new ends the branch.

A cast works a branch only where the worst the branch can spend fits the
engine's step budget. Where the ``--bound`` and the configured CI jobs make
that worst too big, the cast fails at its muster and says so, before any
branch is touched.

Two things end the whole cast rather than one branch: a worktree that is not
clean, and an agent that dies mid-flight. Both still print the report first,
then fail the cast. A cast is attended unless vekna was told ``--unattended``.
"""

from typing import TypeVar

from vekna.folio.flow import enqueue
from vekna.lexicon import Done, NoDaemonError, RitualError, attended, emit_delta, step

from cabinet.gates.ritual.vekna.heal.branch import uncommitted
from cabinet.pacts.forge import ForgeError
from cabinet.pacts.heal import (
    Chart,
    CheckClean,
    FinishPr,
    Handoff,
    MusterIssue,
    MusterMain,
    MusterMine,
    MusterPr,
    MusterThis,
    PickJob,
    PlanIssue,
    Resurvey,
    Summon,
    Survey,
    Tend,
)
from cabinet.pacts.healing import (
    Facts,
    Handed,
    Heal,
    Healed,
    HealPr,
    Queued,
    Run,
    Surveyed,
    Task,
    Unsurveyed,
    Work,
)
from cabinet.pacts.issues import Issue, Unbuildable
from cabinet.pacts.project import HEAL_NEEDS, Project
from cabinet.pacts.pulls import PullRequest, Unopened, Watched
from cabinet.pacts.scm import ScmError
from cabinet.pacts.services import services

_RunT = TypeVar("_RunT", bound=Run)


# What every heal ritual's body makes of its components: the first step's
# payload, working `tasks`, or every task where none is named. Whether anybody
# is there to ask is vekna's to say.
def mustered(kind: type[_RunT], components: Heal, *tasks: Task) -> _RunT:
    return kind(
        project=services().project(HEAL_NEEDS),
        bound=components.bound,
        attended=attended(),
        batch=components.batch,
        tasks=components.working(*tasks),
    )


# Before the first fetch: an ssh remote would ask for a passphrase on a
# terminal no command under a cast has, and the answer is a config line. The
# run comes back already marked with whether the listing was cut short, so no
# exit can drop that.
async def _listed(run: _RunT) -> tuple[_RunT, list[PullRequest]]:
    await services().scm(run.project).preflight()
    listing = await services().forge(run.project).pulls()
    return run.listed(listing), listing.pulls


# Why a cast that would work `branches` branches may not start, or nothing
# where it may. Asked once, before any branch is touched: running out of the
# engine's budget instead would raise past `chart` with a branch half-merged.
# A plan works no task, so it spends nothing on a branch.
def _overrun(run: Run, branches: int) -> str:
    return services().steps.overrun(run, branches) if run.tasks else ""


# Queued for the survey, where the worst the queue can spend fits.
def _queued(run: Run, queue: list[PullRequest]) -> Chart | Survey:
    run = run.but(queue=queue)
    if stopped := _overrun(run, len(queue)):
        return run.but(stopped=stopped).to(Chart)
    return run.to(Survey)


# Every open pull request of yours the forge lists, bar the parked ones.
@step
async def muster_mine(run: MusterMine) -> Handoff | Summon:
    try:
        run, pulls = await _listed(run)
        await services().scm(run.project).fetch()
    except (ScmError, ForgeError) as error:
        return run.but(stopped=str(error)).to(Handoff)
    # Each queued `heal.pr` works one branch.
    if stopped := _overrun(run, 1):
        return run.but(stopped=stopped).to(Handoff)
    queue = services().pulls.wanted(pulls, run.project)
    return run.but(queue=queue).to(Summon)


# The open pull request of yours for the branch at the cwd.
@step
async def muster_this(run: MusterThis) -> Chart | Survey:
    try:
        run, pulls = await _listed(run)
        await services().scm(run.project).fetch()
        here = await services().scm(run.project).here()
    except (ScmError, ForgeError) as error:
        return run.but(stopped=str(error)).to(Chart)
    if not (queue := services().pulls.at(pulls, here)):
        stopped = f"no open pull request of yours has {here} as its branch"
        return run.but(stopped=stopped).to(Chart)
    return _queued(run, queue)


# The open pull request of yours `heal.mine` queued this cast for. Surveyed
# again rather than trusted from the parent: the queue may have held this
# cast for a while, and the facts decide.
@step
async def muster_pr(mustering: MusterPr) -> Chart | Survey:
    run = mustering.run
    try:
        run, pulls = await _listed(run)
        await services().scm(run.project).fetch()
    except (ScmError, ForgeError) as error:
        return run.but(stopped=str(error)).to(Chart)
    if not (queue := services().pulls.numbered(pulls, mustering.number)):
        stopped = f"no open pull request of yours is #{mustering.number}"
        return run.but(stopped=stopped).to(Chart)
    return _queued(run, queue)


# The base itself, where a configured job is red on it and no fix of yours is
# open: a branch cut from the base as the remote has it, handed straight to
# the job loop. No rerun first: `rerun_jobs` counts a check's runs on the
# pull request's branch, and this branch has none.
@step
async def muster_main(run: MusterMain) -> Chart | PickJob:
    project = run.project
    try:
        run, red = await _base_read(run)
        if not (red and run.tasks):
            return run.to(Chart)
        if stopped := _overrun(run, 1):
            return run.but(stopped=stopped).to(Chart)
        if dirty := await uncommitted(project):
            return run.but(stopped=dirty).to(Chart)
        branch = await _fix_cut(project)
    except (ScmError, ForgeError) as error:
        return run.but(stopped=str(error)).to(Chart)
    pull = Unopened(
        title=f"fix: make {project.base} green",
        branch=branch,
        base=project.base,
        body=f"`heal.main` found `{project.base}` red and worked on it on this branch.",
    )
    return Work(run=run, pr=pull, red=red).one_per_job().to(PickJob)


# The configured jobs red on the base, said on one line as a pull request's
# todos are. None while a fix of yours is open: one fix at a time.
async def _base_read(run: MusterMain) -> tuple[MusterMain, list[Watched]]:
    project = run.project
    run, pulls = await _listed(run)
    if fixing := services().pulls.fixing(pulls, project):
        fix = fixing[0]
        emit_delta(
            f"a fix for {project.base} is already open: #{fix.number} {fix.branch}"
        )
        return run, []
    board = await services().forge(project).board(project.base)
    row = services().todos.base(board, project)
    emit_delta(services().report.surveyed(row))
    return run.but(surveyed=[row]), row.red


# Stand on the fix branch, cut from the base as the remote has it now.
async def _fix_cut(project: Project) -> str:
    scm = services().scm(project)
    await scm.fetch(forward=True)
    branch = project.fix_branch(await scm.head(project.base_ref))
    await scm.branch(branch, project.base_ref)
    return branch


# One open issue of yours, for `fabricate`: its branch named and not cut yet,
# and the worktree standing on the base as the remote has it, which is the
# code the plan is made against. Where a pull request of yours is already open
# on a branch for the issue, the cast says so and ends: `heal.mine` tends that
# one.
@step
async def muster_issue(mustering: MusterIssue) -> Chart | PlanIssue:
    run = mustering.run
    if not run.attended:
        stopped = "fabricate puts its plan to you: cast it without --unattended"
        return run.but(stopped=stopped).to(Chart)
    project = run.project
    try:
        run, issue = await _issue_read(run, mustering.number)
        if issue is None:
            return run.to(Chart)
        if isinstance(issue, Unbuildable):
            return run.but(stopped=issue.reason).to(Chart)
        # Untyped only where `issue_branch` names no type.
        branch = project.branch_for(issue.number, issue.kind or "", issue.title)
        if stopped := await _on_base(project, branch):
            return run.but(stopped=stopped).to(Chart)
    except (ScmError, ForgeError) as error:
        return run.but(stopped=str(error)).to(Chart)
    pull = Unopened(
        title=f"{issue.kind}: {issue.title}" if issue.kind else issue.title,
        branch=branch,
        base=project.base,
        body=f"Closes #{issue.number}.",
    )
    return PlanIssue(work=Work(run=run, pr=pull), issue=issue)


# The issue numbered `number`, or why it cannot be built. None while a pull
# request of yours is open on a branch for it, which is said here.
async def _issue_read(run: Run, number: int) -> tuple[Run, Issue | Unbuildable | None]:
    project = run.project
    backlog = services().backlog
    run, pulls = await _listed(run)
    mine = backlog.merged(await services().forge(project).issues(project.bots))
    issue = backlog.buildable(mine, project, number)
    if isinstance(issue, Issue) and (
        building := services().pulls.building(pulls, project, number)
    ):
        already = building[0]
        emit_delta(
            f"#{number} already has a pull request open:"
            f" #{already.number} {already.branch}"
        )
        return run, None
    return run, issue


# Stand on the base as the remote has it now, on no branch, or say what in the
# checkout prevents it. A `branch` left by an earlier cast would be built on as
# it is: on an older base than the plan's, with commits the plan never covered.
# It may hold work, so what becomes of it is yours to say.
async def _on_base(project: Project, branch: str) -> str:
    scm = services().scm(project)
    if await scm.exists(branch):
        return (
            f"there is already a local branch {branch}: open a pull request"
            " from it, rename it or delete it, then cast again"
        )
    if dirty := await uncommitted(project):
        return dirty
    await scm.fetch(forward=True)
    await scm.checkout(project.base_ref, detach=True)
    return ""


# Read the next pull request's facts, say what it needs, and take it where
# this cast works any of that.
@step
async def survey(run: Survey) -> Chart | Survey | CheckClean:
    if not run.queue:
        return run.to(Chart)
    pull = run.queue[0]
    row = await _surveyed(run.project, pull)
    emit_delta(services().report.surveyed(row))
    after = run.took(row)
    if isinstance(row, Unsurveyed) or not after.worked(row.todos):
        return after.to(Survey)
    return after.take(row, pull).to(CheckClean)


# `heal.mine`'s survey: read the next pull request's facts, say what it
# needs, and hand it to a `heal.pr` of its own where any of that is work.
# The daemon runs each in a pooled worktree as it has a slot and a tree, so
# this cast takes no branch and asks for no share. Queued and not awaited: a
# cast that waits holds a place on the daemon its own `heal.pr` casts could
# run in, and each branch's rows are its own cast's to say.
# Every component is passed on as this cast took it, so the children work the
# way the parent was asked to; `--unattended` reaches them through vekna.
@step
async def summon(run: Summon) -> Handoff | Summon:
    if not run.queue:
        return run.to(Handoff)
    pull = run.queue[0]
    row = await _surveyed(run.project, pull)
    emit_delta(services().report.surveyed(row))
    after = run.took(row)
    if isinstance(row, Unsurveyed) or not after.worked(row.todos):
        return after.to(Summon)
    asked = HealPr(
        number=pull.number, bound=run.bound, batch=run.batch, tasks=run.tasks
    )
    try:
        cast = await enqueue("heal.pr", asked)
    except NoDaemonError as error:
        stopped = (
            f"heal.mine queues a cast per pull request and needs the daemon: {error}"
        )
        # Casts already handed off keep running: the report names each.
        return after.but(stopped=stopped).to(Handoff)
    return after.summoned(Queued(pr=pull, cast=cast)).to(Summon)


# One pull request the forge or git would not answer about is a row saying
# so, not the end of the cast: the next one may answer fine.
async def _surveyed(project: Project, pull: PullRequest) -> Surveyed | Unsurveyed:
    forge = services().forge(project)
    try:
        board = await forge.board(pull.branch)
        threads = await forge.threads(pull.number, project.bots)
        behind = await services().scm(project).behind(pull.base, pull.branch)
    except (ForgeError, ScmError) as error:
        return Unsurveyed(
            number=pull.number, branch=pull.branch, url=pull.url, note=str(error)
        )
    facts = Facts(pull=pull, board=board, threads=threads, behind=behind)
    return services().todos.surveyed(facts, project)


# The branch read again once its tasks run out: what they made is work too,
# as the review's comments are threads to answer. The pull request is read
# again, alone, for the labels the tasks put on; one closed or merged since is
# a read the forge refuses, which ends the branch. A task the branch was
# already handed is not handed to it twice, so a survey that finds nothing new
# ends it.
@step
async def resurvey(work: Resurvey) -> Tend | FinishPr:
    project = work.run.project
    try:
        pull = await services().forge(project).pull(work.pr.number)
    except ForgeError as error:
        return work.noting(str(error)).to(FinishPr)
    row = await _surveyed(project, pull)
    if isinstance(row, Unsurveyed):
        return work.noting(row.note).to(FinishPr)
    todos = [task for task in work.run.worked(row.todos) if task not in work.taken]
    if not todos:
        return work.to(FinishPr)
    emit_delta(services().report.surveyed(row))
    return work.handed(todos, row.red).to(Tend)


# Nothing to await: this routes and renders. The summary is said before the
# failure is raised, which is the whole reason every ending routes here rather
# than raising where it happened.
@step
def chart(run: Chart) -> Done[Healed]:
    if run.has_news():
        emit_delta(services().report.healed(run))
    if run.failed():
        # The rows above name the branches; the error only counts them.
        raise RitualError(run.stopped or f"branches blocked: {len(run.blocked())}")
    return Done(Healed(surveyed=run.surveyed, checked=run.checked))


# `heal.mine`'s ending: it says which cast took each branch and does not wait
# for them. Said before the failure is raised, as `chart` does.
@step
def handoff(run: Handoff) -> Done[Handed]:
    if run.has_news():
        emit_delta(services().report.handed(run))
    if run.stopped:
        raise RitualError(run.stopped)
    return Done(Handed(surveyed=run.surveyed, queued=run.queued))
