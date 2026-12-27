"""How much of a cast's step budget a branch can spend, and whether it fits."""

from cabinet.mills.steps import Steps
from cabinet.pacts.healing import Run
from cabinet.pacts.project import Project
from cabinet.pacts.pulls import PULL_LIMIT
from cabinet.specs import HEAL_STEPS

_STEPS = Steps()


_PROJECT = Project()


def _jobs(count: int) -> Project:
    jobs = {f"job{index}": {"gate": "true"} for index in range(count)}
    return Project.model_validate({"ci": {"jobs": jobs}})


def _run(project: Project = _PROJECT, *, bound: int = 3) -> Run:
    return Run(attended=True, project=project, bound=bound)


class TestOpening:
    @staticmethod
    def test_the_muster_a_survey_per_branch_the_last_survey_and_chart() -> None:
        branches = 2

        assert _STEPS.opening(branches) == 1 + branches + 1 + 1

    # `heal.mine` on the most pull requests a forge lists: every step
    # `opening` counts.
    @staticmethod
    def test_the_most_the_forge_lists_fits() -> None:
        assert _STEPS.opening(PULL_LIMIT) == HEAL_STEPS


class TestHealShare:
    # A bound of three: fifteen steps walked once, eleven for the surveys
    # again and the guide they can hand out, four `resolve_conflicts`,
    # seven runs of the gate's loop, ten for each of the three default jobs
    # plus the `pick_job` that finds none left, four `judge_tests` for the one
    # covering job among them, and thirty-seven for `answer`.
    _WORST = 109

    def test_the_worst_a_branch_can_spend(self) -> None:
        assert _STEPS.heal_share(_run()) == self._WORST


class TestOverrun:
    @staticmethod
    def test_one_branch_fits_at_the_default_bound_and_jobs() -> None:
        assert not _STEPS.overrun(_run(), 1)

    # The highest bound: fourteen steps a job, ninety-one for the rest of
    # the branch and four around it.
    @staticmethod
    def test_the_most_jobs_one_branch_fits() -> None:
        assert not _STEPS.overrun(_run(_jobs(64), bound=5), 1)

    @staticmethod
    def test_one_job_more_does_not_fit() -> None:
        assert _STEPS.overrun(_run(_jobs(65), bound=5), 1) == (
            "65 CI jobs at --bound 5 can take more steps than a cast has: "
            "configure fewer CI jobs or cast with a smaller --bound"
        )

    # Two pull requests on one head branch are two branches' worth of steps.
    @staticmethod
    def test_every_branch_of_the_queue_is_counted() -> None:
        assert not _STEPS.overrun(_run(_jobs(29), bound=5), 2)
        assert _STEPS.overrun(_run(_jobs(30), bound=5), 2) == (
            "30 CI jobs at --bound 5 on 2 pull requests can take more steps than"
            " a cast has: configure fewer CI jobs or cast with a smaller --bound"
        )
