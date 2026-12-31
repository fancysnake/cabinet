"""Which pull requests are taken."""

from cabinet.mills.pulls import Pulls
from cabinet.pacts.project import Project
from cabinet.pacts.pulls import PullRequest

_PULLS = Pulls()
_PROJECT = Project()


def _pull(
    number: int, *, updated_at: str, labels: list[str] | None = None
) -> PullRequest:
    return PullRequest(
        number=number,
        title=f"pr {number}",
        url=f"https://example.test/pull/{number}",
        branch=f"feature-{number}",
        base="main",
        updated_at=updated_at,
        labels=labels or [],
    )


class TestWanted:
    @staticmethod
    def test_oldest_modified_first() -> None:
        newer = _pull(1, updated_at="2026-08-02T00:00:00Z")
        older = _pull(2, updated_at="2026-08-01T00:00:00Z")

        assert _PULLS.wanted([newer, older], _PROJECT) == [older, newer]

    @staticmethod
    def test_a_parked_branch_is_dropped() -> None:
        parked = _pull(1, updated_at="2026-08-01T00:00:00Z", labels=["pr::wait"])
        wanted = _pull(2, updated_at="2026-08-02T00:00:00Z")

        assert _PULLS.wanted([parked, wanted], _PROJECT) == [wanted]

    @staticmethod
    def test_the_wait_label_is_the_projects() -> None:
        project = Project.model_validate({"labels": {"wait": "hold"}})
        parked = _pull(1, updated_at="2026-08-01T00:00:00Z", labels=["hold"])
        not_parked = _pull(2, updated_at="2026-08-02T00:00:00Z", labels=["pr::wait"])

        assert _PULLS.wanted([parked, not_parked], project) == [not_parked]


class TestAt:
    @staticmethod
    def test_only_the_branch_asked_for() -> None:
        here = _pull(1, updated_at="2026-08-01T00:00:00Z")
        elsewhere = _pull(2, updated_at="2026-08-01T00:00:00Z")

        assert _PULLS.at([elsewhere, here], "feature-1") == [here]

    @staticmethod
    def test_one_head_against_two_bases_is_both() -> None:
        into_main = _pull(1, updated_at="2026-08-01T00:00:00Z")
        into_release = into_main.model_copy(update={"number": 2, "base": "release"})

        assert _PULLS.at([into_main, into_release], "feature-1") == [
            into_main,
            into_release,
        ]


class TestNumbered:
    # Parked or not: whoever queued it asked for it by number.
    @staticmethod
    def test_only_the_number_asked_for() -> None:
        asked = _pull(1, updated_at="2026-08-01T00:00:00Z", labels=["pr::wait"])
        other = _pull(2, updated_at="2026-08-01T00:00:00Z")

        assert _PULLS.numbered([other, asked], 1) == [asked]


class TestFixing:
    @staticmethod
    def test_only_a_branch_of_the_fix_branch_s_shape() -> None:
        feature = _pull(1, updated_at="2026-08-01T00:00:00Z")
        fix = feature.model_copy(update={"number": 2, "branch": "fix/main-abc1234"})
        bare = feature.model_copy(update={"number": 3, "branch": "fix/main-"})

        assert _PULLS.fixing([feature, fix, bare], _PROJECT) == [fix]

    @staticmethod
    def test_the_shape_is_the_projects() -> None:
        project = Project(main_fix_branch="mend/{sha}/main")
        fix = _pull(1, updated_at="2026-08-01T00:00:00Z").model_copy(
            update={"branch": "mend/abc1234/main"}
        )

        assert _PULLS.fixing([fix], project) == [fix]
        assert project.fix_branch("abc1234") == "mend/abc1234/main"
        assert _PULLS.fixing([fix], _PROJECT) == []


class TestBuilding:
    # The number, whatever type and title the branch was cut under: an issue
    # relabelled or retitled since still has its pull request.
    @staticmethod
    def test_only_a_branch_for_the_issue() -> None:
        other = _pull(1, updated_at="2026-08-01T00:00:00Z")
        built = other.model_copy(update={"number": 2, "branch": "bug/13-old-title"})
        longer = other.model_copy(update={"number": 3, "branch": "bug/136-a-thing"})

        assert _PULLS.building([other, built, longer], _PROJECT, 13) == [built]

    @staticmethod
    def test_the_shape_is_the_projects() -> None:
        project = Project(issue_branch="issue/{issue}")
        built = _pull(1, updated_at="2026-08-01T00:00:00Z").model_copy(
            update={"branch": "issue/13"}
        )

        assert _PULLS.building([built], project, 13) == [built]
        assert _PULLS.building([built], project, 1) == []
