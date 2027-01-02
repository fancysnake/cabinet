"""Fabricate: an issue planned, the plan approved, and the plan built.

An agent reads the issue and the code and proposes a plan. The plan is put to
you, and every word of yours but ``approve`` and ``reject`` goes back to the
agent, whose next plan is put to you. Nothing is written before you approve:
the branch is cut then, from the base as the remote has it, and the agent that
wrote the plan builds it in the same session. The gate is then made green the
way the merge task makes it, in that session too, and what was built is one
commit. From there the branch goes the way ``heal.main``'s does: pushed, and
opened as a pull request that closes the issue.

A plan you reject ends the cast with no branch cut. A branch its gate will not
go green on stands down: what was built is stashed, no pull request is opened,
and the report names the stash.
"""

from vekna.lexicon import emit_delta, step

from cabinet.gates.ritual.vekna.heal.agents import agent_for, session
from cabinet.gates.ritual.vekna.heal.repair import repaired
from cabinet.pacts.agent import Fallen, Rejected
from cabinet.pacts.heal import (
    BuildGate,
    BuildIssue,
    Chart,
    LandBuild,
    PlanIssue,
    SetAside,
    StandDown,
    Tend,
)
from cabinet.pacts.project import CiJob
from cabinet.pacts.scm import ScmError
from cabinet.pacts.services import services

# The one session a branch is planned, built and repaired in, and the budget
# its gate spends: the agent that fixes the gate is the one that knows the plan.
_THREAD = "fabricate"


# The plan, discussed until you approve or reject it. The branch is cut once you
# approve: every other ending leaves the worktree on the base, on no branch.
@step
async def plan_issue(planning: PlanIssue) -> Chart | BuildIssue:
    work = planning.work
    project = work.run.project
    issue = planning.issue
    said = await agent_for(work).approved(
        services().prompts.plan(project, issue), job="plan", key=session(work, _THREAD)
    )
    if isinstance(said, Fallen):
        return work.run.but(stopped=said.reason).to(Chart)
    if isinstance(said, Rejected):
        emit_delta(f"the plan for #{issue.number} was rejected: no branch was cut")
        return work.run.to(Chart)
    try:
        await services().scm(project).branch(work.pr.branch, work.base_ref)
    except ScmError as error:
        return work.run.but(stopped=str(error)).to(Chart)
    return work.to(BuildIssue)


# The agent builds what it planned. Nothing reads what it says back: the gate
# judges what it left in the worktree.
@step
async def build_issue(work: BuildIssue) -> Chart | BuildGate:
    prompt = services().prompts.build(work.run.project)
    if fallen := await agent_for(work).ask(
        prompt, job="build", key=session(work, _THREAD)
    ):
        return work.abandoned(fallen.reason).to(Chart)
    return work.to(BuildGate)


# Run the gate, and repair it until it is green or the budget is gone. A branch
# given up on is set aside and not stood down: `tend` would send it on to
# `open_pull`, and a commit the agent made against its instructions would be
# enough to open one.
@step
async def build_gate(work: BuildGate) -> BuildGate | LandBuild | SetAside | Chart:
    against = CiJob(gate=work.run.project.gate)
    gated = await repaired(work, against, name=_THREAD, then=LandBuild)
    return gated.to(SetAside) if isinstance(gated, StandDown) else gated


# What was built and what the repairs left, in one commit under the issue's
# title. After the gate and not before it: a commit hook is a gate of its own,
# and one that refuses a red tree would cost the branch its build.
@step
async def land_build(work: LandBuild) -> SetAside | Tend:
    try:
        await services().scm(work.run.project).commit(work.pr.title)
    except ScmError as error:
        return work.noting(f"could not commit the build: {error}").to(SetAside)
    return work.to(Tend)
