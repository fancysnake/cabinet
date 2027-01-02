"""Your open issues once each, which want identifying, and which can be built."""

from typing_extensions import override

from cabinet.pacts.issues import SIZES, Issue, Issues, Listing, Unbuildable
from cabinet.pacts.project import Project
from cabinet.pacts.services import BacklogProtocol


class Backlog(BacklogProtocol):
    # An issue you opened and are assigned is listed in both, and it is yours.
    @override
    def merged(self, issues: Issues) -> Listing:
        mine: dict[str, bool] = {"mine": True}
        found = {one.number: one for one in issues.assigned}
        found |= {one.number: one.model_copy(update=mine) for one in issues.authored}
        return Listing(
            issues=[found[number] for number in sorted(found)],
            truncated=issues.truncated,
        )

    # Identified is a type and then a size, or a type and the epic label: an epic
    # is sized by its sub-issues, and asking for its own size again would bring
    # it back every cast.
    @override
    def unidentified(self, issues: list[Issue]) -> list[Issue]:
        return [one for one in issues if not _identified(one)]

    # An epic is more than one pull request, and a branch named for a type needs
    # the issue to wear one.
    @override
    def buildable(
        self, mine: Listing, project: Project, number: int
    ) -> Issue | Unbuildable:
        issue = next((one for one in mine.issues if one.number == number), None)
        if issue is None:
            cut = ", and the forge did not list them all" if mine.truncated else ""
            return Unbuildable(reason=f"no open issue of yours is #{number}{cut}")
        if issue.epic:
            return Unbuildable(
                reason=f"#{number} is an epic: fabricate builds one plain issue"
            )
        if project.branch_is_typed and not issue.kind:
            return Unbuildable(
                reason=f"#{number} wears no type label, and issue_branch names"
                " {type}: cast identify first"
            )
        return issue

    # Whoever the project knows opened the first, and nobody it knows the
    # second: the agent reads the first with nobody attending.
    @override
    def split(self, issues: list[Issue]) -> tuple[list[Issue], list[Issue]]:
        read: list[Issue] = []
        outside: list[Issue] = []
        for one in issues:
            (read if one.known else outside).append(one)
        return read, outside


def _identified(issue: Issue) -> bool:
    sized = issue.epic or not set(SIZES).isdisjoint(issue.labels)
    return issue.kind is not None and sized
