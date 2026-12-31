"""The worktree and the remote: what git is asked to do."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from vekna.lexicon import RitualError

if TYPE_CHECKING:
    from cabinet.pacts.tasks import Ran


# Git said no. The message names what was asked and what git said.
class ScmError(RitualError):
    pass


class ScmProtocol(Protocol):
    # The remote is https and the forge CLI is its credential helper. Asked
    # before the first fetch, because an ssh remote would ask for a passphrase
    # on a terminal no command under a cast has.
    async def preflight(self) -> None: ...

    # Porcelain status: empty is a clean worktree.
    async def status(self) -> str: ...

    # Where the worktree stands, which is not always the branch a step is
    # working on.
    async def here(self) -> str: ...

    # With `detach` the worktree stands on the commit, on no branch.
    async def checkout(self, branch: str, *, detach: bool = False) -> None: ...

    # The short name of the commit `ref` stands on.
    async def head(self, ref: str) -> str: ...

    # Whether there is a local branch of that name.
    async def exists(self, branch: str) -> bool: ...

    # Stand on `branch`, made at `ref` where it does not exist yet. One that
    # does is taken as it is: what an earlier cast committed there and could
    # not push is still to push.
    async def branch(self, branch: str, ref: str) -> None: ...

    # Whether HEAD has a commit `ref` has not.
    async def beyond(self, ref: str) -> bool: ...

    # Fetch the remote and check nothing out: the base is read as the remote
    # has it, since a pooled worktree cannot stand on a base the tree it was
    # made from is standing on. With `forward` the local base is fast-forwarded
    # where no worktree stands on it.
    async def fetch(self, *, forward: bool = False) -> None: ...

    # Fast-forward the branch to the remote — never reset: a branch a ritual
    # worked on last night carries commits the remote has not seen.
    async def catch_up(self, branch: str) -> None: ...

    # Whether `ref` is already contained in HEAD, asked before a merge
    # rather than read off git's prose afterwards.
    async def contains(self, ref: str) -> bool: ...

    # Whether `base` has a commit `branch` has not, as the remote has both,
    # without touching the worktree.
    async def behind(self, base: str, branch: str) -> bool: ...

    # A merge that failed is not always a conflict, so what git said rides
    # along for the step that reads the index.
    async def merge(self, ref: str) -> Ran: ...

    async def unmerged(self) -> list[str]: ...

    # Finish a merge an agent left staged, where one is still open.
    async def continue_merge(self) -> None: ...

    # Stage everything and commit it, a no-op when there is nothing to commit.
    # Whether anything was committed is the answer.
    async def commit(self, message: str) -> bool: ...

    async def push(self, branch: str) -> None: ...

    # Abort any open merge and stash whatever is dirty. The stash's name where
    # one was made, empty otherwise: a note naming a stash that is not there
    # is a lie.
    async def release(self, branch: str) -> str: ...

    # Commits the remote has not got, or None where git could not say.
    async def ahead(self, branch: str) -> int | None: ...
