"""How much of a cast's step budget each part of it spends."""

from typing_extensions import override

from cabinet.pacts.budgets import ROUNDS
from cabinet.pacts.healing import TASKS, Run
from cabinet.pacts.services import StepsProtocol
from cabinet.specs import HEAL_STEPS

# The steps every branch walks at most once: `check_clean`, `sync_branch`,
# `merge_base`, `finish_merge` or `stand_down`, `rerun_jobs`, `quality_review`
# and `finish_pr`, two pushes (one after the merge, one after `ci`), and
# `tend` once before each of the six that follow it.
_ONCE = 15

# The branch surveyed again each time its tasks run out. A survey that hands
# it nothing new ends it, and no task is handed twice, so with `n` tasks at
# most `n - 1` surveys find one and one more finds none: `n` surveys. Each of
# the `n - 1` is followed by one more `tend` that finds the tasks run out.
# `post_guide` and the `tend` before it are here too: a guide can follow the
# other tasks.
_AGAIN = len(TASKS) + (len(TASKS) - 1) + 2


# A gate's loop: a whole run and a narrowed one for every repair the bound
# allows, then the last whole run.
def _gates(bound: int) -> int:
    return 2 * bound + 1


# `resolve_conflicts`: one per attempt, and the one that reads the index clean.
def _attempts(bound: int) -> int:
    return bound + 1


# `ci` per red job: `pick_job`, `mend_job`, a gate's loop, and `land_job` or
# `stand_down`. A covering job adds `judge_tests` once and again for every
# rewrite the bound allows; a rewrite is a repair of the gate's loop, so that
# loop grows by none. Then the `pick_job` that finds none left.
def _jobs(bound: int, jobs: int, covering: int) -> int:
    return jobs * (3 + _gates(bound)) + covering * (bound + 1) + 1


# `answer`: `settle_left` and the `tend` before it, then four steps a round and
# `approve_replies` once and again for every redraft the bound allows, for
# every round it may take, the `read_threads` that finds nothing more to do, a
# gate's loop, `land_answers` or `stand_down`, and the push with the `tend`
# before it.
def _answer(bound: int) -> int:
    return 2 + (5 + bound) * ROUNDS + 1 + _gates(bound) + 1 + 2


class Steps(StepsProtocol):
    # Every step that works no branch: the muster, a `survey` per branch and
    # the one that finds the queue empty, and the ending (`chart`, or `handoff`
    # for `heal.mine`).
    @staticmethod
    def opening(queue: int) -> int:
        return queue + 3

    # The worst one branch can spend: the steps walked once, the surveys
    # again, `resolve_conflicts`, the loop of `gate_check`, every configured
    # job red, and every round of `answer`.
    @staticmethod
    def heal_share(run: Run) -> int:
        jobs = run.project.ci.jobs.values()
        return (
            _ONCE
            + _AGAIN
            + _attempts(run.bound)
            + _gates(run.bound)
            + _jobs(run.bound, len(jobs), sum(job.covering for job in jobs))
            + _answer(run.bound)
        )

    # `heal.main` works one branch that walks only some of these steps, so
    # one branch's worst covers it.
    @override
    def overrun(self, run: Run, branches: int) -> str:
        worst = self.opening(branches) + branches * self.heal_share(run)
        if worst <= HEAL_STEPS:
            return ""
        jobs = len(run.project.ci.jobs)
        counted = f" on {branches} pull requests" if branches > 1 else ""
        return (
            f"{jobs} CI jobs at --bound {run.bound}{counted} can take more steps"
            " than a cast has: configure fewer CI jobs or cast with a smaller --bound"
        )
