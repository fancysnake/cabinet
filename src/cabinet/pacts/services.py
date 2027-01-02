"""The services a step reaches, and the one seam they reach them through.

vekna finds steps by sweeping a module and routes between them by reference,
so nothing constructs a step and nothing can inject into one. What is left is
the seam vekna itself uses for its foci: a slot filled once, at wiring, and
read at call time. `inits` binds it; a step reads it; nothing else touches it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from vekna.lexicon import RitualError

if TYPE_CHECKING:
    from cabinet.pacts.agent import AgentProtocol, Prompt
    from cabinet.pacts.forge import ForgeProtocol
    from cabinet.pacts.healing import Facts, Run, Surveyed, Unsurveyed
    from cabinet.pacts.issues import Identifying, Issue, Issues, Listing, Unbuildable
    from cabinet.pacts.project import Project
    from cabinet.pacts.pulls import Board, PullRequest
    from cabinet.pacts.repairs import Attempt, Failing, Reading, Ruling, Weak
    from cabinet.pacts.scm import ScmProtocol
    from cabinet.pacts.tasks import Ran, TasksProtocol
    from cabinet.pacts.threads import Answer, Finding, Thread, Told, TriageItem


class PullsProtocol(Protocol):
    # Parked branches dropped, oldest-modified first.
    def wanted(
        self, pulls: list[PullRequest], project: Project
    ) -> list[PullRequest]: ...

    # The open pull requests whose head is `branch`.
    def at(self, pulls: list[PullRequest], branch: str) -> list[PullRequest]: ...

    # The open pull request numbered `number`, or none.
    def numbered(self, pulls: list[PullRequest], number: int) -> list[PullRequest]: ...

    # The open pull requests on a branch `heal.main` fixes the base on.
    def fixing(
        self, pulls: list[PullRequest], project: Project
    ) -> list[PullRequest]: ...

    # The open pull requests on a branch `fabricate` builds issue `number` on.
    def building(
        self, pulls: list[PullRequest], project: Project, number: int
    ) -> list[PullRequest]: ...


class TodosProtocol(Protocol):
    # What the base needs: `ci` where a configured job is red on `board`.
    def base(self, board: Board, project: Project) -> Surveyed: ...

    # What the pull request needs next, in the order a cast does it, and what
    # each todo would work through.
    def surveyed(self, facts: Facts, project: Project) -> Surveyed: ...


class BacklogProtocol(Protocol):
    # Each issue once, lowest number first, and yours where you opened it
    # though you are also assigned it.
    def merged(self, issues: Issues) -> Listing: ...

    # The issues without a type, or without a size unless they are an epic.
    def unidentified(self, issues: list[Issue]) -> list[Issue]: ...

    # The open issue numbered `number`, or why `fabricate` cannot build it.
    def buildable(
        self, mine: Listing, project: Project, number: int
    ) -> Issue | Unbuildable: ...

    # The issues an agent nobody attends may read, and the ones it may not.
    def split(self, issues: list[Issue]) -> tuple[list[Issue], list[Issue]]: ...


class VerdictsProtocol(Protocol):
    # Both streams, trimmed to the budget an agent is worth reading.
    def said(self, ran: Ran) -> str: ...

    # A CI job's log, its end kept to the same budget.
    def logged(self, log: str) -> str: ...

    # The last dozen lines of what the tool said, for a person.
    def verdict(self, ran: Ran) -> str: ...

    # The one task the runner named as broken, or empty where it did not.
    def narrowed(self, ran: Ran) -> str: ...

    # The coverage report from its banner on, or the trimmed log where none
    # was printed.
    def coverage_report(self, ran: Ran) -> str: ...

    # Whether the report names a line no test reached.
    def uncovered(self, report: str) -> bool: ...

    def already_seen(self, verdict: str, seen: list[str]) -> bool: ...


class PromptsProtocol(Protocol):
    def resolve(
        self, project: Project, *, base: str, branch: str, files: str
    ) -> Prompt: ...

    def fix_gates(self, project: Project, output: str, *, gate: str) -> Prompt: ...

    def cover_gap(self, project: Project, report: str, *, partial: bool) -> Prompt: ...

    # Asked of an agent that did not write the tests a gap bought.
    def judge_tests(self, project: Project) -> Prompt: ...

    # The tests the judge failed, sent back to the agent that wrote them.
    def rewrite_tests(self, project: Project, weak: list[Weak]) -> Prompt: ...

    # `gate` is the command that reproduces the job here, empty where none does.
    def fix_job(self, project: Project, log: str, *, job: str, gate: str) -> Prompt: ...

    def triage_read(
        self, project: Project, number: int, threads: list[Thread]
    ) -> Prompt: ...

    def triage_work(
        self, project: Project, number: int, told: list[Told]
    ) -> Prompt: ...

    # One drafted answer sent back to its writer, with what you want changed.
    def redraft(self, project: Project, answer: Answer, said: str) -> Prompt: ...

    def review(
        self, project: Project, *, base: str, threads: list[Thread], reason: str
    ) -> Prompt: ...

    def guide(self, project: Project, *, base: str) -> Prompt: ...

    def identify(
        self, project: Project, issues: list[Issue], *, briefed: bool
    ) -> Prompt: ...

    # Asked for a plan of `issue` that is put to you, and built only once you
    # approve it.
    def plan(self, project: Project, issue: Issue) -> Prompt: ...

    # Said in the session that wrote the plan, once you approved it.
    def build(self, project: Project) -> Prompt: ...


class RepairsProtocol(Protocol):
    # What one round of a repair loop comes to: green, given up on, or one
    # more attempt with the asking already written.
    def ruling(self, attempt: Attempt) -> Ruling: ...

    # What the judge's reading comes to: the budget is gone with a weak test
    # left, or the weak ones go back to be rewritten. Nothing where every test
    # holds.
    def judged(self, reading: Reading) -> Failing | None: ...


class SizesProtocol(Protocol):
    # Whether a call moves to the escalated model: the problem is big by one
    # of its counts, or the step already spent an attempt on it.
    def escalates(
        self, *, conflicts: int = 0, red: int = 0, threads: int = 0, spent: int = 0
    ) -> bool: ...


class StepsProtocol(Protocol):
    # Why the worst a cast can spend working `branches` branches, at its
    # bound and its configured CI jobs, does not fit the engine's step budget,
    # or nothing where it fits.
    def overrun(self, run: Run, branches: int) -> str: ...


class ReportProtocol(Protocol):
    # The review's items as they go on the pull request, each headed with the
    # review's own title.
    def findings(self, project: Project, found: list[Finding]) -> list[Finding]: ...

    def healed(self, run: Run) -> str: ...

    # `heal.mine`'s ending: the cast each branch went to.
    def handed(self, run: Run) -> str: ...

    # The page `identify` hands its agent, before it is identified.
    def page(self, issues: list[Issue]) -> str: ...

    def identify(self, identifying: Identifying) -> str: ...

    # One pull request's todos, on one line, or why it could not be read.
    def surveyed(self, row: Surveyed | Unsurveyed) -> str: ...

    # Each triaged item with its card, most urgent first: the priority orders
    # the cards and shows on none.
    def cards(
        self, pull: PullRequest, items: list[TriageItem]
    ) -> list[tuple[TriageItem, str]]: ...

    # A card with the question under it, naming the answers it takes.
    def asked(self, card: str) -> str: ...

    # Whether an answer takes what was proposed, by the words the questions
    # above and below announce.
    def agreed(self, said: str) -> bool: ...

    # One drafted reply as it would be posted, with the question under it:
    # `last` where saying anything but yes leaves the reply unposted.
    def drafted(
        self, pull: PullRequest, thread: Thread, answer: Answer, *, last: bool
    ) -> str: ...


# What another tome reaches through `cabinet.api`: the repository's config, its
# forge and its git, and nothing of cabinet's own machinery.
class SurfaceProtocol(Protocol):
    # What the repository standing at the cwd says about itself.
    def project(self, needs: frozenset[str]) -> Project: ...

    def forge(self, project: Project) -> ForgeProtocol: ...

    def scm(self, project: Project) -> ScmProtocol: ...


class ServicesProtocol(SurfaceProtocol, Protocol):
    @property
    def pulls(self) -> PullsProtocol: ...

    @property
    def todos(self) -> TodosProtocol: ...

    @property
    def backlog(self) -> BacklogProtocol: ...

    @property
    def verdicts(self) -> VerdictsProtocol: ...

    @property
    def prompts(self) -> PromptsProtocol: ...

    @property
    def repairs(self) -> RepairsProtocol: ...

    @property
    def sizes(self) -> SizesProtocol: ...

    @property
    def steps(self) -> StepsProtocol: ...

    @property
    def report(self) -> ReportProtocol: ...

    def tasks(self, project: Project) -> TasksProtocol: ...

    # `attended` says somebody is at the terminal to be asked.
    def agent(self, project: Project, *, attended: bool) -> AgentProtocol: ...


class ServicesUnboundError(RitualError):
    pass


_BOUND: list[ServicesProtocol] = []


def bind(bound: ServicesProtocol) -> None:
    _BOUND[:] = [bound]


def services() -> ServicesProtocol:
    if not _BOUND:
        msg = (
            "no services bound: import cabinet.rituals or cabinet.api, which wire them"
        )
        raise ServicesUnboundError(msg)
    return _BOUND[0]
