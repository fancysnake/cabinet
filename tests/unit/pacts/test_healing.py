"""The components a heal cast takes from the command line."""

import pytest
from pydantic import ValidationError

from cabinet.pacts.healing import TASKS, Heal, HealPr, Sweep
from cabinet.pacts.issues import Identify


class TestHeal:
    @staticmethod
    def test_an_unknown_key_is_refused() -> None:
        with pytest.raises(ValidationError):
            Heal.model_validate({"attended": False})

    @staticmethod
    def test_an_unknown_key_is_refused_for_one_pull_request() -> None:
        with pytest.raises(ValidationError):
            HealPr.model_validate({"number": 7, "attended": False})


class TestIdentify:
    @staticmethod
    def test_an_unknown_key_is_refused() -> None:
        with pytest.raises(ValidationError):
            Identify.model_validate({"bacth": 5})


class TestSweep:
    @staticmethod
    def test_no_tasks_named_works_every_task() -> None:
        assert Sweep().working() == list(TASKS)

    # A flag typed at a terminal is one string.
    @staticmethod
    def test_a_comma_separated_flag_names_the_tasks() -> None:
        assert Sweep.model_validate({"tasks": "merge, ci"}).working() == ["merge", "ci"]

    @staticmethod
    def test_the_tasks_are_worked_in_a_casts_order_once_each() -> None:
        assert Sweep(tasks=["ci", "merge", "ci"]).working() == ["merge", "ci"]

    @staticmethod
    def test_a_plan_works_none_of_the_named_tasks() -> None:
        assert Sweep(plan_only=True, tasks=["merge"]).working() == []

    @staticmethod
    @pytest.mark.parametrize("tasks", [[], "", "merg", 7])
    def test_no_task_or_an_unknown_one_is_refused(tasks: list[str] | str | int) -> None:
        with pytest.raises(ValidationError):
            Sweep.model_validate({"tasks": tasks})

    # What refuses `--tasks` on a task ritual: its components have no such key.
    @staticmethod
    def test_a_task_ritual_takes_no_tasks() -> None:
        with pytest.raises(ValidationError):
            Heal.model_validate({"tasks": ["ci"]})
