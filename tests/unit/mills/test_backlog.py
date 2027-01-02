"""Which issues still want identifying."""

import pytest

from cabinet.mills.backlog import Backlog
from cabinet.pacts.issues import Issue, Issues, Listing, Unbuildable
from cabinet.pacts.project import Project


def _issue(*labels: str, number: int = 1, mine: bool = False) -> Issue:
    return Issue(
        number=number,
        title="t",
        url=f"https://example.test/{number}",
        labels=list(labels),
        mine=mine,
    )


class TestMerged:
    @staticmethod
    def test_each_issue_once_lowest_number_first() -> None:
        issues = Issues(assigned=[_issue(number=9), _issue(number=2)])

        assert Backlog().merged(issues) == Listing(
            issues=[_issue(number=2), _issue(number=9)]
        )

    @staticmethod
    def test_an_issue_you_opened_is_yours_though_also_assigned() -> None:
        issues = Issues(authored=[_issue(number=4)], assigned=[_issue(number=4)])

        assert Backlog().merged(issues).issues == [_issue(number=4, mine=True)]

    @staticmethod
    def test_an_issue_you_are_only_assigned_is_not_yours() -> None:
        issues = Issues(authored=[_issue(number=3)], assigned=[_issue(number=8)])

        assert Backlog().merged(issues).issues == [
            _issue(number=3, mine=True),
            _issue(number=8),
        ]

    @staticmethod
    @pytest.mark.parametrize("truncated", [True, False])
    def test_whether_the_forge_cut_it_short_passes_through(*, truncated: bool) -> None:
        issues = Issues(assigned=[_issue()], truncated=truncated)

        assert Backlog().merged(issues).truncated is truncated


class TestUnidentified:
    @staticmethod
    @pytest.mark.parametrize(
        "labels",
        [(), ("feature",), ("M",), ("epic",), ("spike", "M"), ("backlog", "P1")],
    )
    def test_missing_a_type_or_a_size_is_unidentified(labels: tuple[str, ...]) -> None:
        issue = _issue(*labels)

        assert Backlog().unidentified([issue]) == [issue]

    @staticmethod
    @pytest.mark.parametrize(
        "labels", [("feature", "M"), ("bug", "S", "backlog"), ("chore", "epic")]
    )
    def test_a_type_and_a_size_or_the_epic_label_is_identified(
        labels: tuple[str, ...],
    ) -> None:
        assert Backlog().unidentified([_issue(*labels)]) == []


class TestBuildable:
    @staticmethod
    def test_the_issue_with_the_number_asked_for() -> None:
        issues = [_issue("feature", number=5), _issue("bug", number=6)]

        assert Backlog().buildable(Listing(issues=issues), Project(), 6) == issues[1]

    @staticmethod
    @pytest.mark.parametrize(
        ("truncated", "reason"),
        [
            (False, "no open issue of yours is #7"),
            (True, "no open issue of yours is #7, and the forge did not list them all"),
        ],
    )
    def test_an_issue_that_is_not_yours_is_not(*, truncated: bool, reason: str) -> None:
        mine = Listing(issues=[_issue("feature", number=5)], truncated=truncated)

        assert Backlog().buildable(mine, Project(), 7) == Unbuildable(reason=reason)

    @staticmethod
    def test_an_epic_is_not() -> None:
        mine = Listing(issues=[_issue("feature", "epic")])

        assert Backlog().buildable(mine, Project(), 1) == Unbuildable(
            reason="#1 is an epic: fabricate builds one plain issue"
        )

    @staticmethod
    def test_an_untyped_issue_is_not_where_the_branch_names_the_type() -> None:
        mine = Listing(issues=[_issue("M", number=5)])

        assert Backlog().buildable(mine, Project(), 5) == Unbuildable(
            reason="#5 wears no type label, and issue_branch names"
            " {type}: cast identify first"
        )

    @staticmethod
    def test_an_untyped_issue_is_where_the_branch_does_not() -> None:
        plain = _issue("M")
        untyped = Project(issue_branch="issue/{issue}")

        assert Backlog().buildable(Listing(issues=[plain]), untyped, 1) == plain


class TestSplit:
    @staticmethod
    def test_the_ones_somebody_known_opened_apart_from_the_rest() -> None:
        yours = _issue(number=1, mine=True)
        strangers = _issue(number=2)
        app = _issue(number=3).model_copy(update={"bot": True})

        assert Backlog().split([yours, strangers, app]) == ([yours, app], [strangers])
