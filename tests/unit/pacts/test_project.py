"""What one repository tells the rituals, and the labels that follow from it."""

import tomllib
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from cabinet.pacts.agent import Job
from cabinet.pacts.project import (
    FORGE_NEEDS,
    HEAL_NEEDS,
    IDENTIFY_NEEDS,
    LABELS_NEEDS,
    Ci,
    CiJob,
    Labels,
    Models,
    Project,
)

# A hex triplet without the hash, the way GitHub takes it.
_HEX = 6

_PAGE = Path(__file__).parents[3] / "docs" / "configuration.md"
_FENCE = "```"


class _Documented(BaseModel):
    cabinet: Project


# The first fenced block on the page is the `[cabinet]` section with every
# default written out.
def _shown() -> str:
    lines = _PAGE.read_text(encoding="utf-8").splitlines()
    opened = lines.index(f"{_FENCE}toml") + 1
    return "\n".join(lines[opened : lines.index(_FENCE, opened)])


# The page and `Project` are two spellings of one set of defaults, and only
# prose asked them to agree. Parsing one into the other is what keeps them in
# step: a default that moves, or a key the page invents, dies here rather than
# in a cast — `extra="forbid"` is what refuses the invented one.
class TestDocumented:
    @staticmethod
    def test_the_configuration_page_shows_the_defaults() -> None:
        assert _Documented.model_validate(tomllib.loads(_shown())).cabinet == Project()


class TestAgrees:
    @staticmethod
    def test_the_path_must_match_a_pattern() -> None:
        project = Project(agree_fixes=["*.py", "docs/*"])

        assert project.agrees("src/deep/thing.py")
        assert project.agrees("docs/page.md")
        assert not project.agrees("mise.toml")

    # A thread on no file has an empty path, which `*` matches.
    @staticmethod
    def test_no_path_and_no_pattern_are_asked() -> None:
        assert not Project(agree_fixes=["*"]).agrees("")
        assert not Project().agrees("src/thing.py")


class TestFixBranch:
    # Without the commit in it, a branch an earlier fix left behind would take
    # the next fix's name.
    @staticmethod
    def test_a_name_without_the_commit_is_refused() -> None:
        with pytest.raises(ValidationError, match="main_fix_branch"):
            Project(main_fix_branch="fix/red-main")

    # `fixes_main` splits on the one `{sha}`; a second would leave the branches
    # the template makes unrecognised.
    @staticmethod
    def test_a_name_with_the_commit_twice_is_refused() -> None:
        with pytest.raises(ValidationError, match="main_fix_branch"):
            Project(main_fix_branch="fix/{sha}/{sha}")


class TestIssueBranch:
    @staticmethod
    def test_the_type_the_number_and_the_first_words_of_the_title() -> None:
        title = "heal.pr: Reads its ONE pull request, by number & more"

        assert Project().branch_for(129, "edit", title) == (
            "edit/129-heal-pr-reads-its-one"
        )

    @staticmethod
    def test_the_shape_is_the_projects() -> None:
        project = Project(issue_branch="issues/{issue}")

        assert project.branch_for(129, "edit", "A title") == "issues/129"
        assert not project.branch_is_typed
        assert Project().branch_is_typed

    # The type and the title may have changed since the branch was cut: the
    # number is what says whose branch it is.
    @staticmethod
    def test_a_branch_is_read_back_by_its_number() -> None:
        project = Project()

        assert project.builds("bug/13-an-older-title", 13)
        assert not project.builds("bug/136-an-older-title", 13)
        assert not project.builds("fix/main-abc1234", 13)
        assert not project.builds("bug/extra/13-a-title", 13)

    @staticmethod
    @pytest.mark.parametrize(
        ("template", "branch"),
        [("{type}{issue}", "bug113"), ("{type}/{issue}{type}", "bug/136bug")],
    )
    def test_a_number_is_read_back_whole(template: str, branch: str) -> None:
        assert not Project(issue_branch=template).builds(branch, 13)

    # Punctuation in the shape is the branch's own, never a pattern.
    @staticmethod
    def test_the_shape_is_matched_to_the_letter() -> None:
        project = Project(issue_branch="work.{issue}")

        assert project.builds("work.13", 13)
        assert not project.builds("workx13", 13)

    @staticmethod
    @pytest.mark.parametrize("template", ["feature/{slug}", "{issue}/{issue}"])
    def test_a_name_without_the_number_once_is_refused(template: str) -> None:
        with pytest.raises(ValidationError, match="issue_branch"):
            Project(issue_branch=template)

    # A title that starts or ends with a digit would read as part of the number.
    @staticmethod
    @pytest.mark.parametrize(
        "template", ["{type}/{issue}{slug}", "{slug}{issue}", "v1{issue}", "{issue}0"]
    )
    def test_a_number_that_runs_into_a_digit_is_refused(template: str) -> None:
        with pytest.raises(ValidationError, match="apart from"):
            Project(issue_branch=template)


class TestBaseRef:
    @staticmethod
    def test_it_is_the_base_as_the_remote_has_it() -> None:
        project = Project(remote="upstream", base="trunk")

        assert project.base_ref == "upstream/trunk"


class TestConjured:
    @staticmethod
    def test_every_label_heal_touches_with_the_defaults() -> None:
        assert [spec.name for spec in Labels().conjured()] == [
            "pr::thermo",
            "pr::wait",
            "v:guide:done",
            "v:answer:done",
        ]

    @staticmethod
    def test_the_names_follow_the_config() -> None:
        labels = Labels(
            reviewed="cabinet::reviewed", wait="hold", qa="qa", answered="said"
        )

        assert [spec.name for spec in labels.conjured()] == [
            "cabinet::reviewed",
            "hold",
            "qa",
            "said",
        ]

    @staticmethod
    def test_each_label_says_what_it_means() -> None:
        reviewed, wait, qa, answered = Labels().conjured()

        assert "remove to ask again" in reviewed.description
        assert "Hands off" in wait.description
        assert "guide was posted" in qa.description
        assert "answered" in answered.description
        assert all(len(spec.color) == _HEX for spec in Labels().conjured())


class TestModels:
    @staticmethod
    @pytest.mark.parametrize(
        ("job", "model"),
        [
            ("plan", "opus"),
            ("build", "opus"),
            ("review", "opus"),
            ("fix", "sonnet"),
            ("doc", "sonnet"),
        ],
    )
    def test_a_job_starts_on_its_first_choice(job: Job, model: str) -> None:
        assert Models().of(job) == model

    @staticmethod
    def test_a_job_can_be_given_another_model() -> None:
        project = Project.model_validate(
            {"agent": {"models": {"fix": "claude-opus-5-5"}}}
        )

        assert project.agent.models.of("fix") == "claude-opus-5-5"
        assert project.agent.models.of("doc") == "sonnet"

    @staticmethod
    def test_an_escalated_fix_moves_to_the_escalated_model() -> None:
        models = Models(fix="small", escalated="big")

        assert models.of("fix", escalated=True) == "big"

    @staticmethod
    def test_no_other_job_escalates() -> None:
        models = Models(plan="first", escalated="big")

        assert models.of("plan", escalated=True) == "first"

    @staticmethod
    def test_one_model_for_every_job_is_refused() -> None:
        with pytest.raises(ValidationError, match="model"):
            Project.model_validate({"agent": {"model": "opus"}})


class TestLongTasks:
    @staticmethod
    def test_the_rituals_own_first_then_the_projects() -> None:
        project = Project.model_validate(
            {"agent": {"may_not_run": ["mise run test:e2e"]}}
        )

        assert project.long_tasks() == [
            "mise run pr-fix",
            "mise run diff-cover",
            "mise run test:py:cov:diff",
            "mise run test:e2e",
        ]

    # A repository whose two measurements are one command, like this one.
    @staticmethod
    def test_a_command_named_twice_is_listed_once() -> None:
        same = "mise run test:py:cov:diff"
        project = Project(coverage=same, fast_coverage=same)

        assert project.long_tasks().count(same) == 1


class TestCiJobs:
    @staticmethod
    def test_a_check_belongs_to_the_job_its_name_starts_with() -> None:
        assert Project().ci.key("test-postgres") == "test"

    @staticmethod
    def test_the_longest_key_wins() -> None:
        ci = Ci.model_validate(
            {"jobs": {"codecov/": {}, "codecov/patch": {"covering": True}}}
        )

        assert ci.key("codecov/patch") == "codecov/patch"
        assert ci.key("codecov/project") == "codecov/"

    @staticmethod
    def test_a_check_no_key_matches_has_no_job() -> None:
        assert Project().ci.key("docs") is None

    @staticmethod
    def test_a_job_refuses_a_key_it_does_not_know() -> None:
        with pytest.raises(ValidationError):
            CiJob.model_validate({"cover": True})


class TestNeeds:
    # A name that is no key of `Project` would filter nothing and check nothing.
    @staticmethod
    @pytest.mark.parametrize(
        "needs", [HEAL_NEEDS, IDENTIFY_NEEDS, LABELS_NEEDS, FORGE_NEEDS]
    )
    def test_every_need_is_a_key(needs: frozenset[str]) -> None:
        assert needs <= Project.model_fields.keys()
