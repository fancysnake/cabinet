"""The public door: what another tome imports from cabinet.

    from cabinet.api import Project, PullRequest, services

    project = services().project(frozenset({"forge"}))
    pull = await services().forge(project).pull(12)

Every name in ``__all__`` keeps its import path and its meaning across minor
releases; a change that breaks one is a major release. Every other module
under ``cabinet`` is internal and moves without notice.

Importing this module binds the services and registers no ritual and no step,
so a tome reaches the forge and git without taking cabinet's rituals. The
calls on a forge or on git run through vekna's shell, inside a step.
"""

from cabinet.inits.wiring import services
from cabinet.pacts.forge import ForgeError
from cabinet.pacts.project import Project
from cabinet.pacts.pulls import PullRequest
from cabinet.pacts.scm import ScmError
from cabinet.pacts.threads import Finding, Posted, Thread

__all__ = [
    "Finding",
    "ForgeError",
    "Posted",
    "Project",
    "PullRequest",
    "ScmError",
    "Thread",
    "services",
]
