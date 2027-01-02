"""Mustering pull requests, surveying them into todo lists, and planning."""

import json

import pytest
from pydantic import BaseModel
from typing_extensions import override
from vekna.lexicon import CAST_QUEUE, CastEnded, CastQueueProtocol, NoDaemonError
from vekna.trial import Trial

from cabinet.gates.ritual.vekna.heal.cast import (
    muster_mine,
    muster_pr,
    muster_this,
    resurvey,
    summon,
    survey,
)
from cabinet.pacts.forge import ForgeLimitedError
from cabinet.pacts.heal import (
    Chart,
    CheckClean,
    FinishPr,
    Handoff,
    MusterMine,
    MusterPr,
    MusterThis,
    Resurvey,
    Summon,
    Survey,
    Tend,
)
from cabinet.pacts.healing import (
    TASKS,
    Handed,
    HealPr,
    Queued,
    Run,
    Surveyed,
    Sweep,
    Unsurveyed,
    Work,
)
from cabinet.pacts.project import Project
from cabinet.pacts.pulls import Check, PullRequest
from cabinet.rituals.heal_mine import heal_mine
from cabinet.rituals.heal_this import heal_this
from tests.conftest import (
    HERE,
    LIST,
    OVERRUN,
    THREADS,
    VIEW,
    board,
    comment,
    crowded,
    listing,
    node,
    page,
    row,
    strangers,
    threads_page,
    viewed,
    watched,
)

_URL = "https://github.com/o/r/pull/7"
_RED = json.dumps(
    [
        {
            "total_count": 2,
            "check_runs": [
                {"id": 1, "name": "checks", "conclusion": "failure"},
                {"id": 2, "name": "docs", "conclusion": "failure"},
            ],
        }
    ]
)
_GREEN = json.dumps([{"total_count": 0, "check_runs": []}])
_CHECKS = watched(Check(name="checks", passed=False, id=1))[0]
_OPEN = threads_page(page([node("PRRT_1", page([comment(101)]))]))
_NONE = threads_page(page([]))
_BEHIND = "git merge-base --is-ancestor origin/main origin/feature"
# The preflight's two, the listing, the fetch, the board, the threads, the
# plain comments with the login they are read by, and the ancestor question.
_READS = 9
_FETCH = "git fetch --prune origin"
# A branch behind its base with red checks and no threads, as `summon` reads it.
_QUEUED = Surveyed(
    number=7,
    branch="feature",
    url=_URL,
    todos=["merge", "ci", "review"],
    red=[_CHECKS],
    threads=0,
)

_NO_DAEMON = "heal.mine queues a cast per pull request and needs the daemon: heal.pr"


# The cast `summon` queued for `pull`.
def _cast(pull: PullRequest) -> Queued:
    return Queued(pr=pull, cast="c1")


# What a cast meets with no daemon listening, as vekna's own CLI binds it.
class _Daemonless(CastQueueProtocol):
    @override
    async def enqueue(self, *, ritual: str, components: BaseModel) -> str:
        raise NoDaemonError(ritual)

    @override
    async def await_end(self, cast_id: str) -> CastEnded:
        raise NoDaemonError(cast_id)


def _preflight(trial: Trial) -> None:
    trial.shell.replies(
        when="git remote get-url origin", stdout="https://github.com/o/r.git\n"
    )
    trial.shell.replies(when="git config --get-urlmatch*", stdout="!gh auth\n")
    # No reply for the base fast-forward: a muster that runs it fails the test.
    trial.shell.replies(when=_FETCH)


# Unattended, so open threads are said rather than taken.
def _surveying(pull: PullRequest, project: Project) -> Survey:
    return Survey(project=project, attended=False, queue=[pull])


def _planning(pull: PullRequest, project: Project) -> Survey:
    return Survey(attended=True, project=project, tasks=[], queue=[pull])


def _labelled(*names: str) -> list[dict[str, str]]:
    return [{"name": name} for name in names]


class TestMuster:
    @staticmethod
    def test_mine_queues_what_is_wanted_oldest_first(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(
            when=LIST,
            stdout=listing(
                row(8, updatedAt="2026-08-02T00:00:00Z"),
                row(9, labels=_labelled("pr::wait")),
                row(7),
            ),
        )

        transition = trial.walk(muster_mine, MusterMine(attended=True, project=project))

        assert isinstance(transition, Summon)
        assert [pull.number for pull in transition.queue] == [7, 8]

    @staticmethod
    def test_mine_carries_a_listing_cut_short_to_the_report(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(
            when=LIST, stdout=listing(*(row(number) for number in range(1, 1001)))
        )

        transition = trial.walk(muster_mine, MusterMine(attended=True, project=project))

        assert isinstance(transition, Summon)
        assert transition.truncated

    # The one branch it wants may be past the end of the listing.
    @staticmethod
    def test_this_missing_from_a_listing_cut_short_says_so(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(
            when=LIST, stdout=listing(*(row(number) for number in range(8, 1008)))
        )
        trial.shell.replies(when=HERE, stdout="elsewhere\n")

        assert trial.walk(
            muster_this, MusterThis(attended=True, project=project)
        ) == Run(
            attended=True,
            project=project,
            stopped="no open pull request of yours has elsewhere as its branch",
            truncated=True,
        ).to(
            Chart
        )

    # A branch may have a second pull request, against another base, past the
    # end of the listing.
    @staticmethod
    def test_this_found_in_a_listing_cut_short_says_so(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(
            when=LIST, stdout=listing(*(row(number) for number in range(7, 1007)))
        )
        trial.shell.replies(when=HERE, stdout="feature\n")

        transition = trial.walk(muster_this, MusterThis(attended=True, project=project))

        assert isinstance(transition, Survey)
        assert transition.truncated

    @staticmethod
    def test_this_takes_the_branch_at_the_cwd(trial: Trial, project: Project) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(8), row(7)))
        trial.shell.replies(when=HERE, stdout="feature\n")

        transition = trial.walk(muster_this, MusterThis(attended=True, project=project))

        assert isinstance(transition, Survey)
        assert [pull.number for pull in transition.queue] == [7]

    @staticmethod
    def test_this_without_a_pull_request_goes_to_the_report(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(8)))
        trial.shell.replies(when=HERE, stdout="feature\n")

        assert trial.walk(
            muster_this, MusterThis(attended=True, project=project)
        ) == Run(
            attended=True,
            project=project,
            stopped="no open pull request of yours has feature as its branch",
        ).to(
            Chart
        )

    # Said by this cast, rather than by every `heal.pr` it would have queued.
    @staticmethod
    def test_mine_with_more_ci_jobs_than_fit_queues_nothing(trial: Trial) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(7)))
        run = crowded(MusterMine)

        assert trial.walk(muster_mine, run) == run.but(stopped=OVERRUN).to(Handoff)

    # Wherever the cwd stands, and wait label or not: it was asked for by
    # number.
    @staticmethod
    def test_pr_takes_the_one_it_was_queued_for(trial: Trial, project: Project) -> None:
        _preflight(trial)
        trial.shell.replies(
            when=LIST, stdout=listing(row(8), row(7, labels=_labelled("pr::wait")))
        )

        transition = trial.walk(
            muster_pr, MusterPr(run=Run(attended=True, project=project), number=7)
        )

        assert isinstance(transition, Survey)
        assert [pull.number for pull in transition.queue] == [7]

    # Stopped at the muster, before a branch is read: running out of steps
    # mid-branch would lose the report.
    @staticmethod
    def test_this_with_more_ci_jobs_than_fit_fails_the_cast(
        trial: Trial, pull: PullRequest
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(7)))
        trial.shell.replies(when=HERE, stdout="feature\n")
        run = crowded(MusterThis)

        assert trial.walk(muster_this, run) == run.but(
            queue=[pull], stopped=OVERRUN
        ).to(Chart)

    @staticmethod
    def test_pr_with_more_ci_jobs_than_fit_fails_the_cast(
        trial: Trial, pull: PullRequest
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(7)))
        run = crowded(Run)

        assert trial.walk(muster_pr, MusterPr(run=run, number=7)) == run.but(
            queue=[pull], stopped=OVERRUN
        ).to(Chart)

    # A plan works no branch, so it spends no steps on one.
    @staticmethod
    def test_a_plan_with_more_ci_jobs_than_fit_is_surveyed(
        trial: Trial, pull: PullRequest
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(7)))
        trial.shell.replies(when=HERE, stdout="feature\n")
        run = crowded(MusterThis, tasks=())

        assert trial.walk(muster_this, run) == run.but(queue=[pull]).to(Survey)

    @staticmethod
    def test_pr_found_in_a_listing_cut_short_says_so(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(
            when=LIST, stdout=listing(*(row(number) for number in range(7, 1007)))
        )

        transition = trial.walk(
            muster_pr, MusterPr(run=Run(attended=True, project=project), number=7)
        )

        assert isinstance(transition, Survey)
        assert transition.truncated

    @staticmethod
    def test_pr_that_is_no_longer_open_goes_to_the_report(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(8)))

        assert trial.walk(
            muster_pr, MusterPr(run=Run(attended=True, project=project), number=7)
        ) == Run(
            attended=True,
            project=project,
            stopped="no open pull request of yours is #7",
        ).to(
            Chart
        )

    @staticmethod
    def test_pr_with_a_forge_that_will_not_list_goes_to_the_report(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, exit_code=1, stderr="not logged in")

        assert trial.walk(
            muster_pr, MusterPr(run=Run(attended=True, project=project), number=7)
        ) == Run(
            attended=True,
            project=project,
            stopped="gh could not list your pull requests: not logged in",
        ).to(
            Chart
        )

    @staticmethod
    def test_a_forge_that_will_not_list_goes_to_the_report(
        trial: Trial, project: Project
    ) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, exit_code=1, stderr="not logged in")

        assert trial.walk(
            muster_mine, MusterMine(attended=True, project=project)
        ) == Run(
            attended=True,
            project=project,
            stopped="gh could not list your pull requests: not logged in",
        ).to(
            Handoff
        )

    @staticmethod
    def test_a_fetch_that_fails_ends_the_cast(trial: Trial, project: Project) -> None:
        trial.shell.replies(
            when="git remote get-url origin", stdout="https://github.com/o/r.git\n"
        )
        trial.shell.replies(when="git config --get-urlmatch*", stdout="!gh auth\n")
        trial.shell.replies(when=LIST, stdout=listing(row()))
        trial.shell.replies(when=_FETCH, exit_code=128, stderr="no network")

        assert trial.walk(
            muster_mine, MusterMine(attended=True, project=project)
        ) == Run(
            attended=True, project=project, stopped="could not fetch origin: no network"
        ).to(
            Handoff
        )

    @staticmethod
    def test_an_ssh_remote_stops_before_anything_is_fetched(
        trial: Trial, project: Project
    ) -> None:
        trial.shell.replies(
            when="git remote get-url origin", stdout="git@github.com:o/r.git\n"
        )

        transition = trial.walk(muster_this, MusterThis(attended=True, project=project))

        assert isinstance(transition, Chart)
        assert "not https" in transition.stopped
        assert LIST not in trial.shell.commands


class TestSurvey:
    @staticmethod
    def test_an_empty_queue_is_charted(trial: Trial, project: Project) -> None:
        run = Survey(attended=True, project=project)

        assert trial.walk(survey, run) == run.to(Chart)

    @staticmethod
    def test_the_facts_become_todos_and_a_line(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_OPEN)
        strangers(trial)
        trial.shell.replies(when=_BEHIND, exit_code=1)

        transition = trial.walk(survey, _planning(pull, project))

        assert isinstance(transition, Survey)
        assert transition.queue == []
        assert transition.surveyed == [
            Surveyed(
                number=7,
                branch="feature",
                url=_URL,
                todos=["merge", "ci", "review", "answer"],
                red=[_CHECKS],
                threads=1,
            )
        ]
        assert trial.deltas == [
            "#7 feature: merge, ci (checks), review, answer (1 thread)"
        ]

    @staticmethod
    def test_a_branch_behind_its_base_is_merged(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        reviewed = pull.model_copy(update={"labels": ["pr::thermo", "v:guide:done"]})

        transition = trial.walk(survey, _planning(reviewed, project))

        assert isinstance(transition, Survey)
        assert transition.surveyed[0].todos == ["merge"]

    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_a_branch_with_nothing_left_is_guided(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        clean = pull.model_copy(update={"labels": ["pr::thermo"]})

        transition = trial.walk(survey, _planning(clean, project))

        assert isinstance(transition, Survey)
        assert transition.surveyed[0].todos == ["guide"]
        assert trial.deltas == ["#7 feature: guide"]

    @staticmethod
    def test_a_branch_the_forge_will_not_answer_about_is_a_row(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), exit_code=1, stderr="HTTP 502")

        transition = trial.walk(survey, _surveying(pull, project))

        assert isinstance(transition, Survey)
        assert isinstance(unread := transition.surveyed[0], Unsurveyed)
        assert "HTTP 502" in unread.note
        assert trial.deltas[0].startswith("#7 feature: could not survey:")

    @staticmethod
    def test_a_limit_outlasting_every_pause_ends_the_cast(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        stderr = "gh: API rate limit exceeded (HTTP 403)"
        trial.shell.replies(when=board(), always=True, exit_code=1, stderr=stderr)
        trial.shell.replies(when="sleep *", always=True)

        with pytest.raises(ForgeLimitedError, match="still rate limited"):
            trial.walk(survey, _surveying(pull, project))

    # Taken with what this cast works and nothing else.
    @staticmethod
    def test_a_branch_with_work_is_taken(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_OPEN)
        strangers(trial)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        run = _surveying(pull, project)

        transition = trial.walk(survey, run)

        assert isinstance(transition, CheckClean)
        assert transition.todos == ["merge", "ci", "review"]
        assert transition.red == [_CHECKS]
        assert transition.run.queue == []

    # Every item of a triage is the operator's to decide, so only a cast with
    # somebody at the terminal answers threads.
    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_an_attended_cast_takes_the_threads_too(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_OPEN)
        strangers(trial)
        run = Survey(project=project, attended=True, queue=[pull])

        transition = trial.walk(survey, run)

        assert isinstance(transition, CheckClean)
        assert transition.todos == ["review", "answer"]

    @staticmethod
    def test_a_task_ritual_takes_only_its_task(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        run = Survey(attended=True, project=project, tasks=["review"], queue=[pull])

        transition = trial.walk(survey, run)

        assert isinstance(transition, CheckClean)
        assert transition.todos == ["review"]

    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_a_branch_with_nothing_this_cast_works_is_not_taken(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        run = Survey(attended=True, project=project, tasks=["merge"], queue=[pull])

        transition = trial.walk(survey, run)

        assert isinstance(transition, Survey)
        assert transition.surveyed[0].todos == ["review"]


class TestSummon:
    @staticmethod
    def test_an_empty_queue_goes_to_the_report(trial: Trial, project: Project) -> None:
        run = Summon(attended=True, project=project)

        assert trial.walk(summon, run) == run.to(Handoff)

    # Nothing is spoken for: the branch's steps are its own cast's to spend.
    # The queued cast works the tasks this one may work.
    @staticmethod
    def test_a_branch_with_work_is_queued_as_a_cast_of_its_own(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        run = Summon(
            attended=True,
            project=project,
            bound=2,
            batch=4,
            tasks=["merge", "ci"],
            queue=[pull],
        )

        assert trial.walk(summon, run) == run.took(_QUEUED).summoned(_cast(pull))
        [queued] = trial.queue.enqueued
        assert queued.ritual == "heal.pr"
        assert queued.components == HealPr(
            number=7, bound=2, batch=4, tasks=["merge", "ci"]
        )

    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_a_branch_with_nothing_this_cast_works_is_not_queued(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        run = Summon(attended=True, project=project, tasks=["merge"], queue=[pull])

        transition = trial.walk(summon, run)

        assert isinstance(transition, Summon)
        assert transition.surveyed[0].todos == ["review"]
        assert trial.queue.enqueued == []

    @staticmethod
    def test_with_no_daemon_the_cast_fails_after_its_report(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        run = Summon(attended=True, project=project, queue=[pull])

        with CAST_QUEUE.scope(_Daemonless()):
            transition = trial.walk(summon, run)

        assert transition == run.took(_QUEUED).but(stopped=_NO_DAEMON).to(Handoff)

    # What was queued before the daemon went still runs, so the report names it.
    @staticmethod
    def test_with_no_daemon_after_a_queued_cast_the_cast_is_kept(
        trial: Trial, pull: PullRequest, project: Project
    ) -> None:
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        run = Summon(attended=True, project=project, queue=[pull]).summoned(_cast(pull))

        with CAST_QUEUE.scope(_Daemonless()):
            transition = trial.walk(summon, run)

        assert transition == (run.took(_QUEUED).but(stopped=_NO_DAEMON).to(Handoff))


class TestWholeCast:
    # Each branch with work goes to a cast of its own; the one with nothing
    # to do is said and left.
    @staticmethod
    @pytest.mark.usefixtures("here")
    def test_mine_queues_a_cast_per_branch_with_work(trial: Trial) -> None:
        _preflight(trial)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        trial.shell.replies(when=f"{_BEHIND}-8")
        trial.shell.replies(
            when=LIST,
            stdout=listing(
                row(), row(8, labels=_labelled("pr::thermo", "v:guide:done"))
            ),
        )
        for name in ("feature", "feature-8"):
            trial.shell.replies(when=board(name), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        trial.shell.replies(when="slug=*gh api graphql*-F number=8", stdout=_NONE)

        result = trial.cast(heal_mine, Sweep(bound=2))

        [queued] = result.queued
        assert [one.components for one in trial.queue.enqueued] == [
            HealPr(number=7, bound=2, tasks=list(TASKS))
        ]
        assert trial.steps == ["muster_mine", "summon", "summon", "summon", "handoff"]
        assert trial.shell.commands.count(_FETCH) == 1
        assert trial.deltas[-1] == (
            f"heal — 1 queued\n\n  #7 feature: cast {queued.cast}\n"
        )

    @staticmethod
    @pytest.mark.usefixtures("here")
    def test_a_plan_surveys_and_writes_nothing(trial: Trial) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(labels=[])))
        trial.shell.replies(when=_BEHIND, exit_code=1)
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)

        result = trial.cast(heal_mine, Sweep(plan_only=True))

        assert result == Handed(
            surveyed=[
                Surveyed(
                    number=7,
                    branch="feature",
                    url=_URL,
                    todos=["merge", "review"],
                    red=[],
                    threads=0,
                )
            ]
        )
        assert trial.steps == ["muster_mine", "summon", "summon", "handoff"]
        # Every other command, a write among them, would have found nothing
        # scripted to answer it.
        assert len(trial.shell.commands) == _READS
        assert trial.queue.enqueued == []

    @staticmethod
    @pytest.mark.usefixtures("here", "holds_base")
    def test_this_plans_the_branch_at_the_cwd(trial: Trial) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(8), row()))
        trial.shell.replies(when=HERE, stdout="feature\n")
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)

        result = trial.cast(heal_this, Sweep(plan_only=True))

        assert [one.number for one in result.surveyed] == [7]
        assert trial.steps == ["muster_this", "survey", "survey", "chart"]
        assert trial.deltas == ["#7 feature: review"]

    # `--tasks` reaches the cast: a branch whose todos are none of the named
    # tasks is surveyed and left alone.
    @staticmethod
    @pytest.mark.usefixtures("here", "holds_base")
    def test_this_works_only_the_tasks_it_is_given(trial: Trial) -> None:
        _preflight(trial)
        trial.shell.replies(when=LIST, stdout=listing(row(8), row()))
        trial.shell.replies(when=HERE, stdout="feature\n")
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)

        result = trial.cast(heal_this, Sweep(tasks=["ci"]))

        assert result.checked == []
        assert trial.steps == ["muster_this", "survey", "survey", "chart"]

    @staticmethod
    @pytest.mark.usefixtures("here")
    def test_mine_queues_casts_that_work_the_tasks_it_is_given(trial: Trial) -> None:
        _preflight(trial)
        trial.shell.replies(when=_BEHIND, exit_code=1)
        trial.shell.replies(when=LIST, stdout=listing(row()))
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)

        trial.cast(heal_mine, Sweep(tasks=["merge", "ci"]))

        assert [one.components for one in trial.queue.enqueued] == [
            HealPr(number=7, tasks=["merge", "ci"])
        ]


# A branch an attended cast handed the review and nothing else.
def _reviewed(work: Work) -> Work:
    run = work.run.model_copy(update={"attended": True})
    return work.but(run=run).model_copy(update={"taken": ["review"]})


class TestResurvey:
    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_the_threads_a_review_left_are_answered_in_the_same_cast(
        trial: Trial, work: Work
    ) -> None:
        trial.shell.replies(when=VIEW, stdout=viewed("pr::thermo"))
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_OPEN)
        strangers(trial)
        reviewed = _reviewed(work)

        assert trial.walk(resurvey, reviewed.to(Resurvey)) == reviewed.handed(
            ["answer"], []
        ).to(Tend)
        assert trial.deltas == ["#7 feature: answer (1 thread)"]

    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_a_check_gone_red_comes_with_its_job(trial: Trial, work: Work) -> None:
        trial.shell.replies(when=VIEW, stdout=viewed("pr::thermo"))
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        reviewed = _reviewed(work)

        assert trial.walk(resurvey, reviewed.to(Resurvey)) == reviewed.handed(
            ["ci"], [_CHECKS]
        ).to(Tend)

    # `ci` stood the branch down on this check: it is not `ci`'s again, and a
    # later repair must not count it among the reds that escalate the model.
    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_a_check_still_red_after_ci_is_not_carried_forward(
        trial: Trial, work: Work
    ) -> None:
        trial.shell.replies(when=VIEW, stdout=viewed("pr::thermo"))
        trial.shell.replies(when=board(), stdout=_RED)
        trial.shell.replies(when=THREADS, stdout=_OPEN)
        strangers(trial)
        reviewed = _reviewed(work).model_copy(update={"taken": ["review", "ci"]})

        assert trial.walk(resurvey, reviewed.to(Resurvey)) == reviewed.handed(
            ["answer"], []
        ).to(Tend)

    # The check `ci` could not make green is still red, and the cast ends
    # there rather than work it for ever.
    @staticmethod
    @pytest.mark.usefixtures("holds_base")
    def test_a_task_already_handed_is_not_handed_again(
        trial: Trial, work: Work
    ) -> None:
        trial.shell.replies(when=VIEW, stdout=viewed())
        trial.shell.replies(when=board(), stdout=_GREEN)
        trial.shell.replies(when=THREADS, stdout=_NONE)
        reviewed = _reviewed(work)

        assert trial.walk(resurvey, reviewed.to(Resurvey)) == reviewed.to(FinishPr)
        assert trial.deltas == []

    @staticmethod
    def test_a_pull_request_no_longer_open_is_finished(
        trial: Trial, work: Work
    ) -> None:
        trial.shell.replies(when=VIEW, stdout=viewed(state="MERGED"))

        transition = trial.walk(resurvey, work.to(Resurvey))

        assert transition == work.noting("pull request #7 is not open: merged").to(
            FinishPr
        )
        assert LIST not in trial.shell.commands

    @staticmethod
    def test_a_read_the_forge_refuses_finishes_the_branch(
        trial: Trial, work: Work
    ) -> None:
        trial.shell.replies(when=VIEW, exit_code=1, stderr="502")

        transition = trial.walk(resurvey, work.to(Resurvey))

        assert isinstance(transition, FinishPr)
        assert "502" in transition.note

    @staticmethod
    def test_facts_the_forge_refuses_finish_the_branch(
        trial: Trial, work: Work
    ) -> None:
        trial.shell.replies(when=VIEW, stdout=viewed())
        trial.shell.replies(when=board(), exit_code=1, stderr="502")

        transition = trial.walk(resurvey, work.to(Resurvey))

        assert isinstance(transition, FinishPr)
        assert "502" in transition.note
