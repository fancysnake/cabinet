"""fabricate: an issue planned, approved, built and opened as a pull request."""

import json

import pytest
from vekna.trial import Trial

from cabinet.gates.ritual.vekna.heal.cast import muster_issue
from cabinet.gates.ritual.vekna.heal.fabricate import (
    build_gate,
    build_issue,
    land_build,
    plan_issue,
)
from cabinet.pacts.heal import (
    BuildGate,
    BuildIssue,
    Chart,
    LandBuild,
    MusterIssue,
    PlanIssue,
    SetAside,
    StandDown,
    Tend,
)
from cabinet.pacts.healing import Checked, Fabricate, Run, Work
from cabinet.pacts.issues import Issue
from cabinet.pacts.project import Project
from cabinet.pacts.pulls import Unopened
from cabinet.rituals.fabricate import fabricate
from tests.conftest import FETCH, LIST, STATUS, commit, fetches, listing, row
from tests.integration.rituals.falling import falling
from tests.integration.rituals.keyed import keyed

_FIELDS = "--state open --limit 200 --json number,title,url,body,labels"
_AUTHORED = f"gh issue list --author @me {_FIELDS}"
_ASSIGNED = f"gh issue list --assignee @me {_FIELDS}"
_BRANCH = "feature/12-add-a-thing"
_BASE = "git -c checkout.defaultRemote=origin checkout origin/main"
_VERIFY = f"git rev-parse --verify --quiet refs/heads/{_BRANCH}"
_CUT = f"git checkout --no-track -b {_BRANCH} origin/main"
_GATE = "CI=1 mise run pr-fix"
_COMMIT = commit("feature: Add a thing")
_URL = "https://github.com/o/r/pull/9"
_ISSUE = Issue(
    number=12,
    title="Add a thing",
    url="https://github.com/o/r/issues/12",
    body="Things are missing.",
    labels=["feature", "M"],
    mine=True,
)
_PULL = Unopened(
    title="feature: Add a thing", branch=_BRANCH, base="main", body="Closes #12."
)


def _issue(*labels: str, number: int = 12) -> dict[str, object]:
    return {
        "number": number,
        "title": "Add a thing",
        "url": f"https://github.com/o/r/issues/{number}",
        "body": "Things are missing.",
        "labels": [{"name": label} for label in labels],
    }


def _pulls(trial: Trial, *pulls: dict[str, object]) -> None:
    trial.shell.replies(
        when="git remote get-url origin", stdout="https://github.com/o/r.git\n"
    )
    trial.shell.replies(when="git config --get-urlmatch*", stdout="!gh auth\n")
    trial.shell.replies(when=LIST, stdout=listing(*pulls))


def _listed(trial: Trial, issue: dict[str, object], *pulls: dict[str, object]) -> None:
    _pulls(trial, *pulls)
    trial.shell.replies(when=_AUTHORED, stdout=json.dumps([issue]))
    trial.shell.replies(when=_ASSIGNED, stdout="[]")


def _run(project: Project) -> Run:
    return Run(project=project, attended=True)


def _mustering(project: Project, number: int = 12) -> MusterIssue:
    return MusterIssue(run=_run(project), number=number)


@pytest.fixture(name="building")
def _building(project: Project) -> Work:
    return Work(run=_run(project), pr=_PULL)


class TestMusterIssue:
    @staticmethod
    def test_the_issue_is_handed_to_the_plan_on_the_base(
        trial: Trial, project: Project
    ) -> None:
        _listed(trial, _issue("feature", "M"), row(7))
        trial.shell.replies(when=STATUS)
        fetches(trial)
        trial.shell.replies(when=_BASE)

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == PlanIssue(
            work=Work(run=_run(project), pr=_PULL), issue=_ISSUE
        )
        assert trial.shell.commands[-5:] == [STATUS, *FETCH, _BASE]

    @staticmethod
    def test_a_pull_request_already_open_ends_the_cast(
        trial: Trial, project: Project
    ) -> None:
        _listed(trial, _issue("feature"), row(8, headRefName="bug/12-another-name"))

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == _run(project).to(Chart)
        assert trial.deltas == [
            "#12 already has a pull request open: #8 bug/12-another-name"
        ]

    @staticmethod
    def test_an_issue_that_is_not_yours_stops_the_cast(
        trial: Trial, project: Project
    ) -> None:
        _listed(trial, _issue("feature"))

        transition = trial.walk(muster_issue, _mustering(project, 13))

        assert transition == _run(project).but(
            stopped="no open issue of yours is #13"
        ).to(Chart)

    # Nobody is there to approve the plan, so no agent is paid to write one.
    @staticmethod
    def test_an_unattended_cast_stops_before_the_plan(
        trial: Trial, project: Project
    ) -> None:
        _listed(trial, _issue("feature"))
        unattended = Run(project=project, attended=False)

        transition = trial.walk(muster_issue, MusterIssue(run=unattended, number=12))

        assert transition == unattended.but(
            stopped="fabricate puts its plan to you: cast it without --unattended"
        ).to(Chart)

    @staticmethod
    def test_an_epic_stops_the_cast(trial: Trial, project: Project) -> None:
        _listed(trial, _issue("feature", "epic"))

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == _run(project).but(
            stopped="#12 is an epic: fabricate builds one plain issue"
        ).to(Chart)

    @staticmethod
    def test_an_issue_with_no_type_has_no_branch_name(
        trial: Trial, project: Project
    ) -> None:
        _listed(trial, _issue("M"))

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == _run(project).but(
            stopped="#12 wears no type label, and issue_branch names {type}:"
            " cast identify first"
        ).to(Chart)

    @staticmethod
    def test_a_branch_named_without_the_type_needs_none(trial: Trial) -> None:
        untyped = Project(issue_branch="issue/{issue}")
        _listed(trial, _issue("M"))
        trial.shell.replies(when=STATUS)
        fetches(trial)
        trial.shell.replies(when=_BASE)

        transition = trial.walk(muster_issue, _mustering(untyped))

        assert isinstance(transition, PlanIssue)
        assert transition.work.pr == Unopened(
            title="Add a thing", branch="issue/12", base="main", body="Closes #12."
        )

    @staticmethod
    def test_a_dirty_worktree_stops_the_cast(trial: Trial, project: Project) -> None:
        _listed(trial, _issue("feature"))
        trial.shell.replies(when=STATUS, stdout=" M src/thing.py\n")

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == _run(project).but(
            stopped="the worktree is not clean:\nM src/thing.py"
        ).to(Chart)

    @staticmethod
    def test_a_forge_that_will_not_list_stops_the_cast(
        trial: Trial, project: Project
    ) -> None:
        _pulls(trial)
        trial.shell.replies(when=_AUTHORED, exit_code=1, stderr="not logged in")

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == _run(project).but(
            stopped="gh could not list your issues: not logged in"
        ).to(Chart)

    @staticmethod
    def test_a_base_that_will_not_fetch_stops_the_cast(
        trial: Trial, project: Project
    ) -> None:
        _listed(trial, _issue("feature"))
        trial.shell.replies(when=STATUS)
        trial.shell.replies(when=FETCH[0], exit_code=1, stderr="no route")

        transition = trial.walk(muster_issue, _mustering(project))

        assert transition == _run(project).but(
            stopped="could not fetch origin: no route"
        ).to(Chart)


class TestPlanIssue:
    @staticmethod
    def test_an_approved_plan_cuts_the_branch(trial: Trial, building: Work) -> None:
        trial.coding.replies("the plan")
        trial.decide.answers(answer="approve")
        trial.shell.replies(when=_VERIFY, exit_code=1)
        trial.shell.replies(when=_CUT)

        transition = trial.walk(plan_issue, PlanIssue(work=building, issue=_ISSUE))

        assert transition == building.to(BuildIssue)
        assert trial.decide.prompts == ["the plan"]
        assert trial.coding.calls[0].model == "plan-model"
        assert trial.coding.prompts[0].startswith("Plan issue #12.")
        assert trial.shell.commands == [_VERIFY, _CUT]

    # What you say that is neither word goes back to the agent, and its next
    # plan is the one put to you.
    @staticmethod
    def test_your_words_go_back_to_the_agent(trial: Trial, building: Work) -> None:
        trial.coding.replies("the plan")
        trial.coding.replies("the plan, without the third step")
        trial.decide.answers(answer="drop the third step")
        trial.decide.answers(answer="approve")
        trial.shell.replies(when=_VERIFY, exit_code=1)
        trial.shell.replies(when=_CUT)

        trial.walk(plan_issue, PlanIssue(work=building, issue=_ISSUE))

        assert trial.coding.prompts[1] == "drop the third step"
        assert trial.coding.calls[1].resume == "s1"
        assert trial.decide.prompts == ["the plan", "the plan, without the third step"]

    @staticmethod
    def test_a_rejected_plan_ends_the_cast_with_no_branch(
        trial: Trial, building: Work
    ) -> None:
        trial.coding.replies("the plan")
        trial.decide.answers(answer="reject")

        transition = trial.walk(plan_issue, PlanIssue(work=building, issue=_ISSUE))

        assert transition == building.run.to(Chart)
        assert trial.deltas[-1] == "the plan for #12 was rejected: no branch was cut"
        assert trial.shell.commands == []

    @staticmethod
    def test_an_agent_that_dies_ends_the_cast(trial: Trial, building: Work) -> None:
        falling()

        transition = trial.walk(plan_issue, PlanIssue(work=building, issue=_ISSUE))

        assert transition == building.abandoned(
            "the agent stopped mid-flight: boom"
        ).to(Chart)

    @staticmethod
    def test_a_branch_that_will_not_be_cut_ends_the_cast(
        trial: Trial, building: Work
    ) -> None:
        trial.coding.replies("the plan")
        trial.decide.answers(answer="approve")
        trial.shell.replies(when=_VERIFY, exit_code=1)
        trial.shell.replies(when=_CUT, exit_code=1, stderr="locked")

        transition = trial.walk(plan_issue, PlanIssue(work=building, issue=_ISSUE))

        assert isinstance(transition, Chart)
        assert transition.stopped == f"could not take {_BRANCH}: locked"


class TestBuildIssue:
    @staticmethod
    def test_the_build_goes_to_the_gate(trial: Trial, building: Work) -> None:
        trial.coding.replies("built")

        transition = trial.walk(build_issue, building.to(BuildIssue))

        assert transition == building.to(BuildGate)
        assert trial.coding.calls[0].model == "build-model"
        assert trial.coding.prompts[0].startswith("Build the plan.")

    @staticmethod
    def test_an_agent_that_dies_ends_the_cast(trial: Trial, building: Work) -> None:
        falling()

        transition = trial.walk(build_issue, building.to(BuildIssue))

        assert transition == building.abandoned(
            "the agent stopped mid-flight: boom"
        ).to(Chart)


class TestBuildGate:
    @staticmethod
    def test_a_green_gate_lands(trial: Trial, building: Work) -> None:
        trial.shell.replies(when=_GATE)

        assert trial.walk(build_gate, building.to(BuildGate)) == building.to(LandBuild)

    @staticmethod
    def test_a_red_gate_is_repaired_on_the_branchs_budget(
        trial: Trial, building: Work
    ) -> None:
        trial.shell.replies(when=_GATE, exit_code=1, stdout="1 failed")
        trial.coding.replies("fixed")

        transition = trial.walk(build_gate, building.to(BuildGate))

        assert transition == building.charged("fabricate").to(BuildGate)

    @staticmethod
    def test_a_gate_that_stays_red_stands_the_branch_down(
        trial: Trial, building: Work
    ) -> None:
        trial.shell.replies(when=_GATE, exit_code=1, stdout="1 failed")
        spent = building.but(budgets={"fabricate": building.run.bound})

        transition = trial.walk(build_gate, spent.to(BuildGate))

        assert isinstance(transition, StandDown)
        assert transition.blocked

    # The agent that repairs the gate is the one that wrote the plan and built
    # it.
    @staticmethod
    def test_the_plan_the_build_and_the_repairs_are_one_session(
        trial: Trial, building: Work
    ) -> None:
        keys = keyed()
        trial.shell.replies(when=_VERIFY)
        trial.shell.replies(when=f"git checkout {_BRANCH}")
        trial.shell.replies(when=_GATE, exit_code=1, stdout="1 failed")

        trial.walk(plan_issue, PlanIssue(work=building, issue=_ISSUE))
        trial.walk(build_issue, building.to(BuildIssue))
        trial.walk(build_gate, building.to(BuildGate))

        assert keys == [f"fabricate-{_BRANCH}"] * 3


class TestLandBuild:
    @staticmethod
    def test_the_build_is_one_commit_under_the_issues_title(
        trial: Trial, building: Work
    ) -> None:
        trial.shell.replies(when=_COMMIT, stdout="committed\n")

        assert trial.walk(land_build, building.to(LandBuild)) == building.to(Tend)

    @staticmethod
    def test_a_commit_git_refuses_sets_the_branch_aside(
        trial: Trial, building: Work
    ) -> None:
        trial.shell.replies(when=_COMMIT, exit_code=1, stderr="hook failed")

        transition = trial.walk(land_build, building.to(LandBuild))

        assert isinstance(transition, SetAside)
        assert transition.note.startswith("could not commit the build:")


class TestFabricate:
    @staticmethod
    @pytest.mark.usefixtures("here")
    def test_an_approved_issue_becomes_a_pull_request(trial: Trial) -> None:
        _listed(trial, _issue("feature", "M"))
        trial.shell.replies(when=STATUS)
        fetches(trial)
        trial.shell.replies(when=_BASE)
        trial.coding.replies("the plan")
        trial.decide.answers(answer="approve")
        trial.shell.replies(when=_VERIFY, exit_code=1)
        trial.shell.replies(when=_CUT)
        trial.coding.replies("built")
        trial.shell.replies(when=_GATE)
        trial.shell.replies(when=_COMMIT, stdout="committed\n")
        trial.shell.replies(when="git rev-list --count origin/main..HEAD", stdout="1\n")
        trial.shell.replies(when=f"git push origin {_BRANCH}")
        trial.shell.replies(
            when="gh api repos*pulls -X POST*",
            stdout=json.dumps({"number": 9, "html_url": _URL}),
        )
        trial.shell.replies(when=f"test {_BRANCH} = *", stdout="0\n")

        result = trial.cast(fabricate, Fabricate(number=12))

        assert result.checked == [
            Checked(
                number=9,
                branch=_BRANCH,
                url=_URL,
                outcome="worked",
                unpushed=0,
                note=_URL,
            )
        ]
        assert trial.steps == [
            "muster_issue",
            "plan_issue",
            "build_issue",
            "build_gate",
            "land_build",
            "tend",
            "open_pull",
            "finish_pr",
            "survey",
            "chart",
        ]
        assert "-f body='Closes #12.'" in trial.shell.commands[-2]

    @staticmethod
    @pytest.mark.usefixtures("here")
    def test_a_rejected_plan_is_a_cast_that_ends_clean(trial: Trial) -> None:
        _listed(trial, _issue("feature", "M"))
        trial.shell.replies(when=STATUS)
        fetches(trial)
        trial.shell.replies(when=_BASE)
        trial.coding.replies("the plan")
        trial.decide.answers(answer="reject")

        result = trial.cast(fabricate, Fabricate(number=12))

        assert result.checked == []
        assert trial.steps == ["muster_issue", "plan_issue", "chart"]
