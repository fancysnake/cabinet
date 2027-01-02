"""What a heal cast carries, branch by branch, and what it leaves behind."""

from typing import Annotated, Literal, Self, TypeAlias, TypeVar, get_args

from pydantic import BaseModel, BeforeValidator, Field

from cabinet.pacts.budgets import BATCH, Batch, Budgeted
from cabinet.pacts.components import Components
from cabinet.pacts.hops import Hop
from cabinet.pacts.project import Project
from cabinet.pacts.pulls import (
    Board,
    Bound,
    Opened,
    PullListing,
    PullRequest,
    Unopened,
    Watched,
)
from cabinet.pacts.threads import Thread

_RunT = TypeVar("_RunT", bound="Run")
_WorkT = TypeVar("_WorkT", bound="Work")
_AnyT = TypeVar("_AnyT", bound="AnyBranch")

# What a branch may need next, in the order a cast does it: the base merged
# in, CI made green, a review posted, the threads answered, the guide posted:
# the smoke-test instructions, as a comment. The review comes before the
# answers, so one triage takes its findings with the threads already open.
Task = Literal["merge", "ci", "review", "answer", "guide"]
TASKS: tuple[Task, ...] = get_args(Task)


def _tasks() -> list[Task]:
    return list(TASKS)


class Heal(Components):
    # Survey, say what each branch needs, and change nothing: a cast that may
    # work no task.
    plan_only: bool = False
    bound: Bound = 3
    # How many open threads one round of `answer` reads, answers and settles
    # before the next round fetches what the forge still holds open.
    batch: Batch = BATCH

    # The tasks a cast may work, in the order a cast does them: the ones
    # named, every one where none is, and none at all for a plan.
    def working(self, *tasks: Task) -> list[Task]:
        named = tasks or TASKS
        return [] if self.plan_only else [task for task in TASKS if task in named]


# A flag typed at a terminal reaches the model as one string, `merge,ci`; a
# vigil's `args` and `heal.mine`'s queue hold a list.
def _split(said: str | list[str]) -> list[str]:
    if isinstance(said, str):
        return [name.strip() for name in said.split(",") if name.strip()]
    return said


# What a ritual that may work any task takes. A task ritual takes `Heal`, so
# vekna refuses `--tasks` on one as it refuses any flag the ritual lacks.
class Sweep(Heal):
    # None works every task. An empty list is refused: `plan_only` is the
    # way to work none.
    tasks: (
        Annotated[list[Task], BeforeValidator(_split), Field(min_length=1)] | None
    ) = None


# One pull request, by number, wherever the cwd stands: what `heal.mine`
# queues for each branch it surveyed work on.
class HealPr(Sweep):
    number: Annotated[int, Field(ge=1)]


# One open issue, by number: what `fabricate` plans, builds and opens a pull
# request for.
class Fabricate(Components):
    number: Annotated[int, Field(ge=1)]
    bound: Bound = 3


# A branch `heal.mine` handed to a cast of its own.
class Queued(BaseModel):
    pr: PullRequest
    cast: str


# Everything the survey reads about one pull request, read once.
class Facts(BaseModel):
    pull: PullRequest
    board: Board
    threads: list[Thread]
    # The base has a commit the branch has not, as git reads the remote.
    behind: bool


# What the survey made of one pull request, or of the base, which has no
# number.
class Surveyed(BaseModel):
    number: int | None
    branch: str
    url: str
    todos: list[Task]
    # The configured CI jobs whose checks are red, and the open threads: what
    # `ci` and `answer` would work through.
    red: list[Watched]
    threads: int


# A pull request the forge or git would not answer about, and what it said.
# No todos, because none were read.
class Unsurveyed(BaseModel):
    number: int
    branch: str
    url: str
    note: str


Outcome = Literal["worked", "blocked"]


class Checked(BaseModel):
    # None for a branch whose pull request was never opened.
    number: int | None
    branch: str
    url: str
    # Whether the branch's tasks were worked through, or it was given up on.
    # `worked` says nothing of the gate, which only merge, ci and answer run.
    outcome: Outcome
    # None when git could not say. Nothing to push and "we could not tell" are
    # different answers, and the report prints them differently.
    unpushed: int | None
    note: str = ""

    # The one way a row is built, for the branch `pull` names.
    @classmethod
    def of(
        cls,
        pull: Opened | Unopened,
        outcome: Outcome,
        *,
        unpushed: int | None,
        note: str,
    ) -> Self:
        number: int | None
        match pull:
            case Opened():
                number, url = pull.number, pull.url
            case Unopened():
                number, url = None, ""
        return cls(
            number=number,
            branch=pull.branch,
            url=url,
            outcome=outcome,
            unpushed=unpushed,
            note=note,
        )


# A note grows by joining rather than replacing, so no half of it writes over
# another's. The separator is decided here and nowhere else.
def joined(*parts: str) -> str:
    return "; ".join(part for part in parts if part)


# Every field a cast's step may route forward, in one annotation, so the copy
# that carries them can be one method.
_RunUpdate: TypeAlias = dict[
    str,
    list[PullRequest]
    | list[Surveyed | Unsurveyed]
    | list[Checked]
    | list[str]
    | list[Queued]
    | str
    | bool,
]


# Every step carries this, because the report is owed however the cast ends.
class Run(Hop):
    project: Project
    bound: Bound = 3
    attended: bool
    batch: Batch = BATCH
    # Which tasks this cast may work: every one for `heal`, one for a task
    # ritual, none for a plan or `fabricate`. The survey still says everything a
    # branch needs.
    tasks: list[Task] = Field(default_factory=_tasks)
    queue: list[PullRequest] = Field(default_factory=list)
    surveyed: list[Surveyed | Unsurveyed] = Field(default_factory=list)
    checked: list[Checked] = Field(default_factory=list)
    stopped: str = ""
    # The forge listed as many of your open pull requests as it gives, and
    # the rest never reached this cast.
    truncated: bool = False
    # Every verdict a gate on this cast has given up on, carried across
    # branches so the next one can recognise it: a cast where the same thing
    # is broken everywhere should pay for that answer once, not once per pull
    # request.
    seen: list[str] = Field(default_factory=list)
    # `heal.mine`: the branches it handed to a cast of their own.
    queued: list[Queued] = Field(default_factory=list)

    # The cast's own steps and no others: `pacts/heal.py` names one class per
    # step, and the ones that take a branch are `Work`'s, not these.
    def to(self, kind: type[_RunT]) -> _RunT:
        return self._rebuilt(kind)

    # Every step routes state forward by building the next payload from the
    # last, and `model_copy` takes an untyped mapping — so the field list is
    # spelled here once, typed, and `None` means "whatever this one had".
    # `summoned` is a builder of its own, and both copy through `_copied`.
    def but(
        self,
        *,
        queue: list[PullRequest] | None = None,
        surveyed: list[Surveyed | Unsurveyed] | None = None,
        checked: list[Checked] | None = None,
        stopped: str | None = None,
        seen: list[str] | None = None,
    ) -> Self:
        update: _RunUpdate = {}
        if queue is not None:
            update["queue"] = queue
        if surveyed is not None:
            update["surveyed"] = surveyed
        if checked is not None:
            update["checked"] = checked
        if stopped is not None:
            update["stopped"] = stopped
        if seen is not None:
            update["seen"] = seen
        return self._copied(update)

    # The head of the queue taken off it, its row added.
    def took(self, row: Surveyed | Unsurveyed) -> Self:
        return self.but(queue=self.queue[1:], surveyed=[*self.surveyed, row])

    # Whether `listing` stopped short of your last open pull request.
    def listed(self, listing: PullListing) -> Self:
        return self._copied({"truncated": listing.truncated})

    # `queued` handed to a cast of its own.
    def summoned(self, queued: Queued) -> Self:
        return self._copied({"queued": [*self.queued, queued]})

    # The branches this cast gave up on, whose tasks are then still owed.
    def blocked(self) -> list[Checked]:
        return [row for row in self.checked if row.outcome == "blocked"]

    # The branches this cast worked.
    def succeeded(self) -> list[Checked]:
        return [row for row in self.checked if row.outcome == "worked"]

    # Whether the cast fails: it stopped, or it gave up on a branch.
    def failed(self) -> bool:
        return bool(self.stopped or self.blocked())

    # The one way a `Run` is copied, typed on the way in as `Work._copied` is.
    def _copied(self, update: _RunUpdate) -> Self:
        return self.model_copy(update=update)

    # What of `todos` this cast may work, in the order it works them. Never
    # `answer` with nobody at the terminal: every item of a triage is yours to
    # decide, and the threads wait for a cast you attend.
    def worked(self, todos: list[Task]) -> list[Task]:
        return [
            task
            for task in self.tasks
            if task in todos and (task != "answer" or self.attended)
        ]

    # The surveyed pull requests whose threads this cast could have answered
    # and left for you, because nobody was there to decide them.
    def waiting(self) -> list[Surveyed]:
        if self.attended or "answer" not in self.tasks:
            return []
        return [
            row
            for row in self.surveyed
            if isinstance(row, Surveyed) and "answer" in row.todos
        ]

    # Whether the ending has anything to say past the lines already said. A
    # plan adds nothing to the survey's, bar a listing cut short, which they
    # would pass off as the whole of it.
    def has_news(self) -> bool:
        return bool(self.stopped or self.tasks or self.checked or self.truncated)

    # `pull` taken with the tasks it will get and the red checks `ci` works
    # through. A fresh `Work` per pull request, so no budget survives the
    # branch change.
    def take(self, row: Surveyed, pull: PullRequest) -> "Work":
        todos = self.worked(row.todos)
        return Work(run=self, pr=pull, todos=todos, taken=todos, red=row.red)

    def rowed(self, row: Checked) -> Self:
        return self.but(checked=[*self.checked, row])


# Every field a step may route forward, in one annotation, so the copy that
# carries them can be one method.
_Update: TypeAlias = dict[
    str, Run | Opened | dict[str, int] | list[Task] | list[Watched] | bool | str
]


# The red checks `ci` has still to work, the one in hand first.
class Red(BaseModel):
    red: list[Watched] = Field(default_factory=list)

    # The check in hand: the first of those still red.
    @property
    def in_hand(self) -> Watched:
        return self.red[0]


# What a branch is handed: the tasks, and the red checks `ci` works through them.
class Handing(Red):
    # The tasks still to work on this branch, the next one first.
    todos: list[Task] = Field(default_factory=list)
    # Every task this cast has handed the branch. The branch is surveyed
    # again when its todos run out, and a task named here is not handed to it
    # a second time: a check still red after `ci` would be worked for ever.
    taken: list[Task] = Field(default_factory=list)

    # The survey after the tasks ran out handed the branch these, none of them
    # given before. The checks that survey read are `ci`'s only when `ci` is
    # among the tasks; otherwise they are what `ci` left, and must not count
    # towards a later repair escalating its model.
    def handed(self, todos: list[Task], red: list[Watched]) -> Self:
        update: dict[str, list[Task] | list[Watched]] = {
            "todos": todos,
            "taken": [*self.taken, *todos],
        }
        if "ci" in todos:
            update["red"] = red
        return self.model_copy(update=update)


# `budgets` dies with this payload, which is what "a branch change clears all
# budgets" means — a fresh Work is built per pull request and inherits nothing.
class Work(Budgeted, Handing, Hop):
    run: Run
    pr: PullRequest | Opened | Unopened
    merging: bool = False
    # What the repair loop should run next, empty for the step's own gate: the
    # narrow task named when the gate broke, so an agent's attempt is judged by
    # the thing that was wrong rather than by the whole chain in front of it.
    gate: str = ""
    # This cast committed on the branch since it last pushed.
    changed: bool = False
    note: str = ""
    # What stopped this branch, in the words of whatever stopped it. Written
    # once, by the step that gave up, and never written over: read by the
    # review agent, which is told not to raise it, and by the report, which
    # tells it first.
    reason: str = ""

    # This branch's gate will not be made green by this cast, and the rest of
    # its tasks are worked anyway: only a step that gives up says why.
    @property
    def blocked(self) -> bool:
        return bool(self.reason)

    # The base as the remote has it: no step stands on the base itself.
    @property
    def base_ref(self) -> str:
        return f"{self.run.project.remote}/{self.pr.base}"

    # The steps any branch can take, and no others: `Pulled.holding` is the way
    # to the ones that need a pull request, and ending a branch means routing the
    # `Run` this carries, which has a `to` of its own.
    def to(self, kind: type[_AnyT]) -> _AnyT:
        return self._rebuilt(kind)

    # The fields a step routes forward on its way through a branch, with
    # `None` meaning "whatever this one had". The flags each have a builder of
    # their own below, named for the decision they record rather than the
    # field they set — and every one of them, this included, copies through
    # `_copied`.
    def but(
        self,
        *,
        run: Run | None = None,
        budgets: dict[str, int] | None = None,
        todos: list[Task] | None = None,
        gate: str | None = None,
        note: str | None = None,
    ) -> Self:
        update: _Update = {}
        if run is not None:
            update["run"] = run
        if budgets is not None:
            update["budgets"] = budgets
        if todos is not None:
            update["todos"] = todos
        if gate is not None:
            update["gate"] = gate
        if note is not None:
            update["note"] = note
        return self._copied(update)

    # The merge stopped, and this is what git said about it.
    def merging_on(self, note: str) -> Self:
        return self._copied({"merging": True, "note": note})

    # The merge is closed and committed: there is something to push. The push
    # starts a CI run of its own, so the checks the survey read are the old
    # head's, and `ci` waits for the next cast to read the new one.
    def merged(self) -> Self:
        update: _Update = {"merging": False, "changed": True}
        if "ci" in self.todos:
            todos: list[Task] = [todo for todo in self.todos if todo != "ci"]
            update["todos"] = todos
            update["red"] = []
            left = "ci is left for the run this merge starts"
            update["note"] = joined(self.note, left)
        return self._copied(update)

    # The fix loop takes one check per configured job, which is what the share
    # budgets for: a matrix job's entries all match its one key, and the fix
    # for one entry is usually every entry's. The rest wait for the next cast.
    def one_per_job(self) -> Self:
        kept: dict[str, Watched] = {}
        left: list[str] = []
        for red in self.red:
            if red.key in kept:
                left.append(red.check.name)
            else:
                kept[red.key] = red
        if not left:
            return self
        names = ", ".join(left)
        note = joined(self.note, f"left for the next cast, one check per job: {names}")
        return self._copied({"red": list(kept.values()), "note": note})

    # The check in hand is done with, and what fixed it is committed.
    def landed(self) -> Self:
        return self._copied({"red": self.red[1:], "changed": True})

    # The check in hand is left red, and this says why.
    # Said after whatever the row already says, not over it.
    def noting(self, *parts: str) -> Self:
        return self._copied({"note": joined(self.note, *parts)})

    def passed_over(self, note: str) -> Self:
        return self._copied({"red": self.red[1:], "note": joined(self.note, note)})

    # The answers are committed: there is something to push.
    def committed(self) -> Self:
        return self._copied({"changed": True})

    def pushed(self) -> Self:
        return self._copied({"changed": False})

    # The branch has its pull request now, one no listing has read.
    def opened(self, pull: Opened) -> Self:
        return self._copied({"pr": pull})

    # The step that gives up on the branch says why, once.
    def stopped_by(self, reason: str) -> Self:
        return self._copied({"reason": reason})

    # The job in hand stood the branch down, and the task ends with it: the
    # checks behind it are named, since nothing works them now.
    def leaving_red(self) -> Self:
        left = ", ".join(red.check.name for red in self.red[1:])
        note = f"left red behind it: {left}" if left else ""
        return self._copied({"red": [], "note": joined(self.note, note)})

    # The worktree is released and the rest of the tasks are worked anyway.
    # Whatever the merge had already committed is still to push.
    def standing_down(self, note: str) -> Self:
        return self._copied({"changed": True, "note": joined(self.note, note)})

    # The one way a `Work` is copied. Typed on the way in: a bare literal
    # handed to `model_copy` is read as `dict[str, Any]`, which the checker
    # here refuses.
    def _copied(self, update: _Update) -> Self:
        return self.model_copy(update=update)

    # --- budgets ---------------------------------------------------------

    # The counting is `Budgeted`'s, shared with every other loop; what a
    # branch adds is the bound, which lives on the run.
    def exhausted(self, name: str) -> bool:
        return self.spent(name) >= self.run.bound

    # --- endings ---------------------------------------------------------

    # Why the branch stopped comes first, which is the order the report wants
    # it in. Every ending goes through here, so no ending can write over
    # another's half.
    def telling(self, *extra: str) -> str:
        return joined(self.reason, self.note, *extra)

    def checked(self, outcome: Outcome, *, unpushed: int | None, note: str) -> Checked:
        return Checked.of(self.pr, outcome, unpushed=unpushed, note=note)

    # The cast gives up with a pull request in flight: it goes into the report
    # as blocked, because the branch is left wherever the failure left it. What
    # the branch had already noted stays with it.
    def abandoned(self, reason: str) -> Run:
        row = self.checked(
            "blocked",
            unpushed=None,
            note=joined(f"left mid-flight: {reason}", self.note),
        )
        return self.run.rowed(row).but(stopped=reason)


# The base of every step class any branch can take.
class AnyBranch(Work):
    pass


# A branch with a listed pull request: what every step that reads or writes the
# pull request takes. From here every step is in reach.
class Pulled(Work):
    pr: PullRequest

    # `work` with its pull request in hand.
    @classmethod
    def holding(cls, work: Work, pr: PullRequest) -> Self:
        update: _Update = {"pr": pr}
        held = work.model_copy(update=update)
        return cls.model_validate_json(held.model_dump_json())

    def to(self, kind: type[_WorkT]) -> _WorkT:
        return self._rebuilt(kind)


# What a cast that worked branches came to: every pull request's survey and
# what became of each branch.
class Healed(BaseModel):
    surveyed: list[Surveyed | Unsurveyed] = []
    checked: list[Checked] = []


# What `heal.mine` came to: every pull request's survey and the cast each
# branch with work went to.
class Handed(BaseModel):
    surveyed: list[Surveyed | Unsurveyed] = []
    queued: list[Queued] = []
