"""Binding the services, once, for whoever imports this module.

`cabinet.rituals` imports it before any facade's body runs, and `cabinet.api`
takes `services` from it, so another tome that imports only the api reads a
bound slot too. Python runs a module once however many import it, so the slot
is bound exactly once.

Once is the point. Each `wire()` binds a fresh `Services()` and throws away
the caches of the one before it, so a second call makes which binding a step
reads an accident of import order.
"""

from cabinet.inits.services import wire
from cabinet.pacts.services import services

wire()

__all__ = ["services"]
