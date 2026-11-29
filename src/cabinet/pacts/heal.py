"""One class per heal step, named for it.

A step is reached by returning its class. The carriers these rebuild are in
`pacts/healing.py`: the cast's steps take a `Run`, a branch's take a `Work`,
or a `Pulled` where they need its pull request. The three in the middle of an
`answer` round carry what the round has read beside the `Work`, and hand the
`Work` back on when the round is done.
"""

from pydantic import BaseModel

from cabinet.pacts.agent import Prompt
from cabinet.pacts.healing import Pulled, Run, Work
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


class Survey(Run):
    pass


class Summon(Run):
    pass


class Handoff(Run):
    pass


class Chart(Run):
    pass


class CheckClean(Work):
    pass


class SyncBranch(Work):
    pass


class Tend(Work):
    pass


class Resurvey(Pulled):
    pass


class MergeBase(Work):
    pass


class ResolveConflicts(Work):
    pass


class GateCheck(Work):
    pass


class FinishMerge(Work):
    pass


class PushWork(Work):
    pass


class RerunJobs(Work):
    pass


class PickJob(Work):
    pass


class MendJob(Work):
    pass


class JobGate(Work):
    pass


class CloseGap(Work):
    pass


class LandJob(Work):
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


class AnswerGate(Pulled):
    pass


class LandAnswers(Pulled):
    pass


class QualityReview(Pulled):
    pass


class PostGuide(Pulled):
    pass


class StandDown(Work):
    pass


class OpenPull(Work):
    pass


class FinishPr(Work):
    pass


class SetAside(Work):
    pass
