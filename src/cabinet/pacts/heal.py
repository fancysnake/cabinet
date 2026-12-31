"""One class per heal step, named for it.

A step is reached by returning its class. The carriers these rebuild are in
`pacts/healing.py`: the cast's steps take a `Run`. A branch's take an
`AnyBranch`, or a `Pulled` where they need its pull request. The three in the
middle of an `answer` round carry what the round has read beside the `Pulled`,
and hand it back on when the round is done.
"""

from pydantic import BaseModel

from cabinet.pacts.agent import Prompt
from cabinet.pacts.healing import AnyBranch, Pulled, Run, Work
from cabinet.pacts.issues import Issue
from cabinet.pacts.threads import Answer, Thread, TriageItem


class MusterMine(Run):
    pass


class MusterThis(Run):
    pass


# The run beside the one pull request it is for.
class MusterPr(BaseModel):
    run: Run
    number: int


class MusterMain(Run):
    pass


# The run beside the one issue it builds.
class MusterIssue(BaseModel):
    run: Run
    number: int


# The branch the issue will be built on, not cut yet, beside the issue the
# agent plans.
class PlanIssue(BaseModel):
    work: Work
    issue: Issue


class BuildIssue(AnyBranch):
    pass


class BuildGate(AnyBranch):
    pass


class LandBuild(AnyBranch):
    pass


class Survey(Run):
    pass


class Summon(Run):
    pass


class Handoff(Run):
    pass


class Chart(Run):
    pass


class CheckClean(AnyBranch):
    pass


class SyncBranch(AnyBranch):
    pass


class Tend(AnyBranch):
    pass


class Resurvey(Pulled):
    pass


class MergeBase(AnyBranch):
    pass


class ResolveConflicts(AnyBranch):
    pass


class GateCheck(AnyBranch):
    pass


class FinishMerge(AnyBranch):
    pass


class PushWork(AnyBranch):
    pass


class RerunJobs(AnyBranch):
    pass


class PickJob(AnyBranch):
    pass


class MendJob(AnyBranch):
    pass


class JobGate(AnyBranch):
    pass


class CloseGap(AnyBranch):
    pass


class JudgeTests(AnyBranch):
    pass


class LandJob(AnyBranch):
    pass


class SettleLeft(Pulled):
    pass


class ReadThreads(Pulled):
    pass


# The triage, waiting for your answer to each item, beside the batch it read.
class AskTriage(BaseModel):
    work: Pulled
    items: list[TriageItem]
    threads: list[Thread]
    # Every thread open on the pull request, the ones past the batch too: how
    # big the answering is.
    unsettled: int


class AnswerThreads(BaseModel):
    work: Pulled
    unsettled: int
    # The whole thing the agent is sent, assembled where the triage and your
    # answers to it are both in hand.
    prompt: Prompt
    # The open threads the triage named: what the answers are owed under, so
    # the step that posts them can tell one the agent made up from one that
    # was triaged, and has what the forge needs to settle it.
    threads: list[Thread]


# What the agent answered, one entry per triaged thread, waiting to be posted
# by the step that can reach the forge.
class PostAnswers(BaseModel):
    work: Pulled
    items: list[Answer]
    threads: list[Thread]


# The answers before they are posted: `drafts` wait for your word, and `items`
# are the ones you took.
class ApproveReplies(BaseModel):
    work: Pulled
    drafts: list[Answer]
    items: list[Answer] = []
    threads: list[Thread]


class AnswerGate(AnyBranch):
    pass


class LandAnswers(AnyBranch):
    pass


class QualityReview(Pulled):
    pass


class PostGuide(Pulled):
    pass


class StandDown(AnyBranch):
    pass


class OpenPull(AnyBranch):
    pass


class FinishPr(AnyBranch):
    pass


class SetAside(AnyBranch):
    pass
