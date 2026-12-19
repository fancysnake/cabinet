"""Evocation: ``heal.pr`` heals one pull request, in a worktree of its own.

    vekna cast heal.pr --number N [--plan-only true] [--bound N]
        [--batch N] [--tasks merge,ci]

The open pull request of yours numbered ``--number``, whatever the cwd stands
on. ``heal.mine`` queues one for each branch it surveys work on, and the daemon
runs each in a pooled worktree, so your own checkout never moves. Typed by
hand it runs where it was typed, as ``heal.this`` does. The steps live in
``cabinet.gates.ritual.vekna.heal``; this module is the ritual itself and
the surface vekna sweeps.
"""

from vekna.lexicon import ritual

from cabinet.gates.ritual.vekna.heal.cast import mustered
from cabinet.pacts.heal import MusterPr
from cabinet.pacts.healing import HealPr, Run
from cabinet.specs import HEAL_STEPS


# A tree of its own: the cast checks the branch out and commits on it.
@ritual("heal.pr", max_steps=HEAL_STEPS, worktree=True)
def heal_pr(components: HealPr) -> MusterPr:
    run = mustered(Run, components, *(components.tasks or ()))
    return MusterPr(run=run, number=components.number)


__all__ = ["heal_pr"]
