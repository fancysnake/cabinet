"""Your open issues once each, and which still want identifying."""

from typing_extensions import override

from cabinet.pacts.issues import EPIC, KINDS, SIZES, Issue, Issues, Listing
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
    worn = set(issue.labels)
    typed = not worn.isdisjoint(KINDS)
    sized = not worn.isdisjoint(SIZES) or EPIC in worn
    return typed and sized
