"""Which tools an agent gets, and what a failed call comes back as."""

from unittest.mock import AsyncMock

import pytest
from vekna.folio.coding import CodingOutputError
from vekna.folio.coding_claude import ClaudeOptions
from vekna.trial import Trial

from cabinet.links.agent.claude import ClaudeAgent, allowed_tools
from cabinet.pacts.agent import Fallen, Job, Misread, Prompt, Rejected
from cabinet.pacts.project import Project
from cabinet.pacts.threads import TriageNotes
from tests.conftest import drive

_PROJECT = Project.model_validate({"agent": {"max_turns": 30}})
_READER = ["Read", "Grep", "Glob", "Bash"]
_WRITER = [*_READER, "Edit", "Write", "MultiEdit"]
_AGENT = ClaudeAgent(_PROJECT, attended=False)
_ASK = Prompt(text="do it", skills=())
_READ = Prompt(text="read it", skills=())


class TestAllowedTools:
    @staticmethod
    @pytest.mark.parametrize("job", ["plan", "review", "doc"])
    def test_a_reading_job_has_a_shell_and_no_edit_tools(job: Job) -> None:
        assert allowed_tools(job) == _READER

    @staticmethod
    @pytest.mark.parametrize("job", ["build", "fix"])
    def test_a_writing_job_also_edits(job: Job) -> None:
        assert allowed_tools(job) == _WRITER


class TestAsk:
    @staticmethod
    def test_every_call_is_bound_by_its_job(trial: Trial) -> None:
        trial.coding.replies("did it")

        assert drive(trial, lambda: _AGENT.ask(_ASK, job="fix")) is None
        assert trial.coding.calls[0].model == "sonnet"
        assert trial.coding.calls[0].focus_options == ClaudeOptions(
            permission_mode="dontAsk",
            allowed_tools=_WRITER,
            effort="high",
            max_turns=30,
        )
        assert trial.coding.calls[0].resume is None

    @staticmethod
    def test_the_skills_a_call_names_reach_the_agent(trial: Trial) -> None:
        trial.coding.replies("did it")

        skilled = Prompt(text="do it", skills=("heal:fix-gate",))

        drive(trial, lambda: _AGENT.ask(skilled, job="fix"))

        assert trial.coding.calls[0].focus_options == ClaudeOptions(
            permission_mode="dontAsk",
            allowed_tools=_WRITER,
            effort="high",
            max_turns=30,
            skills=["heal:fix-gate"],
        )

    @staticmethod
    def test_the_job_picks_the_model(trial: Trial) -> None:
        trial.coding.replies("did it")
        agent = ClaudeAgent(
            Project.model_validate({"agent": {"models": {"fix": "claude-opus-5-5"}}}),
            attended=False,
        )

        drive(trial, lambda: agent.ask(_ASK, job="fix"))

        assert trial.coding.calls[0].model == "claude-opus-5-5"

    @staticmethod
    def test_an_escalated_fix_continues_its_session_on_the_stronger_model(
        trial: Trial,
    ) -> None:
        trial.coding.replies("did it")
        trial.coding.replies("did it again")

        async def twice() -> None:
            await _AGENT.ask(_ASK, job="fix", key="repair")
            await _AGENT.ask(_ASK, job="fix", key="repair", escalated=True)

        drive(trial, twice)

        assert [call.model for call in trial.coding.calls] == ["sonnet", "opus"]
        assert trial.coding.calls[1].resume is not None

    @staticmethod
    def test_an_attended_call_runs_in_auto_mode(trial: Trial) -> None:
        trial.coding.replies("did it")

        attended = ClaudeAgent(_PROJECT, attended=True)

        drive(trial, lambda: attended.ask(_ASK, job="fix"))

        assert trial.coding.calls[0].focus_options == ClaudeOptions(
            permission_mode="auto", allowed_tools=_WRITER, effort="high", max_turns=30
        )

    @staticmethod
    def test_a_keyed_call_continues_its_thread(trial: Trial) -> None:
        trial.coding.replies("first")
        trial.coding.replies("second")

        async def twice() -> None:
            await _AGENT.ask(_ASK, job="fix", key="repair")
            await _AGENT.ask(_ASK, job="fix", key="repair")

        drive(trial, twice)

        assert trial.coding.calls[0].resume is None
        assert trial.coding.calls[1].resume == "s1"

    # An empty key is refused by the medium itself, which is the one failure
    # this test can make happen from the outside.
    @staticmethod
    def test_a_medium_that_raises_comes_back_as_fallen(trial: Trial) -> None:
        came = drive(trial, lambda: _AGENT.ask(_ASK, job="fix", key=""))

        assert isinstance(came, Fallen)
        assert "stopped mid-flight" in came.reason
        assert not trial.coding.calls


class TestAskFor:
    @staticmethod
    def test_the_answer_is_validated(trial: Trial) -> None:
        trial.coding.replies(TriageNotes(items=[]))

        came = drive(
            trial, lambda: _AGENT.ask_for(_READ, output=TriageNotes, job="plan")
        )

        assert came == TriageNotes(items=[])
        assert trial.coding.calls[0].model == "opus"
        assert trial.coding.calls[0].focus_options == ClaudeOptions(
            permission_mode="dontAsk",
            allowed_tools=_READER,
            effort="high",
            max_turns=30,
        )

    @staticmethod
    def test_an_answer_in_the_wrong_shape_is_a_misread(trial: Trial) -> None:
        trial.coding.replies("no idea, sorry")

        came = drive(
            trial, lambda: _AGENT.ask_for(_READ, output=TriageNotes, job="plan")
        )

        assert isinstance(came, Misread)
        assert "did not answer in the shape asked" in came.reason

    @staticmethod
    def test_a_medium_that_raises_comes_back_as_fallen(trial: Trial) -> None:
        came = drive(
            trial, lambda: _AGENT.ask_for(_READ, output=TriageNotes, job="plan", key="")
        )

        assert isinstance(came, Fallen)


class TestApproved:
    _ATTENDED = ClaudeAgent(_PROJECT, attended=True)

    def test_what_you_approve_comes_back_as_nothing(self, trial: Trial) -> None:
        trial.coding.replies("the plan")
        trial.decide.answers(answer="approve")

        came = drive(
            trial, lambda: self._ATTENDED.approved(_READ, job="plan", key="plan")
        )

        assert came is None
        assert trial.coding.calls[0].model == "opus"
        assert trial.coding.calls[0].focus_options == ClaudeOptions(
            permission_mode="auto", allowed_tools=_READER, effort="high", max_turns=30
        )

    # Your say, and not a dead agent: the cast it ends has not failed.
    def test_what_you_reject_comes_back_as_rejected(self, trial: Trial) -> None:
        trial.coding.replies("the plan")
        trial.decide.answers(answer="reject")

        came = drive(
            trial, lambda: self._ATTENDED.approved(_READ, job="plan", key="plan")
        )

        assert isinstance(came, Rejected)

    @staticmethod
    def test_a_medium_that_raises_comes_back_as_fallen(trial: Trial) -> None:
        came = drive(trial, lambda: _AGENT.approved(_READ, job="plan", key=""))

        assert isinstance(came, Fallen)
        assert "stopped mid-flight" in came.reason

    # `None` is an approval, so an answer nobody could read must not come back
    # as one. The trial's double cannot garble an answer no shape was asked of.
    @staticmethod
    def test_a_misread_comes_back_as_fallen(
        trial: Trial, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        garbled = AsyncMock(side_effect=CodingOutputError("garbled"))
        monkeypatch.setattr("cabinet.links.agent.claude.approved", garbled)

        came = drive(trial, lambda: _AGENT.approved(_READ, job="plan", key="plan"))

        assert isinstance(came, Fallen)
        assert "garbled" in came.reason
