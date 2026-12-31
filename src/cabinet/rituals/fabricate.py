"""Transmutation: ``fabricate`` turns an issue into a pull request.

    vekna cast fabricate --number N [--bound N]

An agent plans the open issue numbered ``--number`` and the plan is put to
you until you approve or reject it. Once approved it is built on a branch
named by ``issue_branch``, the gate is made green, and the branch is pushed
and opened as a pull request that closes the issue, for ``heal.mine`` to tend.
Nothing is written before you approve and nothing is merged. The steps live in
``cabinet.gates.ritual.vekna.heal``; this module is the ritual itself and the
surface vekna sweeps.
"""

from vekna.lexicon import attended, ritual

from cabinet.pacts.heal import MusterIssue
from cabinet.pacts.healing import Fabricate, Run
from cabinet.pacts.project import HEAL_NEEDS
from cabinet.pacts.services import services
from cabinet.specs import HEAL_STEPS


# A tree of its own: the cast cuts a branch and commits on it. Twenty steps at
# the highest bound of five: the muster, the plan, the build, eleven rounds of
# the gate's loop, the commit, and the five that open the pull request and end
# the cast.
@ritual("fabricate", max_steps=HEAL_STEPS, worktree=True)
def fabricate(components: Fabricate) -> MusterIssue:
    run = Run(
        project=services().project(HEAL_NEEDS),
        bound=components.bound,
        attended=attended(),
        # It builds an issue and works none of the heal tasks.
        tasks=[],
    )
    return MusterIssue(run=run, number=components.number)


__all__ = ["fabricate"]
