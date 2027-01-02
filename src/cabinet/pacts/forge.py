"""The forge: where the pull requests, their threads and their labels live."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from vekna.lexicon import RitualError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cabinet.pacts.issues import Issues, Opened
    from cabinet.pacts.project import LabelSpec
    from cabinet.pacts.pulls import Board, Check, PullListing, PullRequest
    from cabinet.pacts.threads import Finding, Posted, Thread


# The forge would not answer, or answered something unreadable. The message
# says which, in the CLI's own words.
class ForgeError(RitualError):
    pass


# Still rate limited after every pause. Apart from ForgeError because steps
# catch that one and carry on: the next call would wait the whole budget again.
class ForgeLimitedError(RitualError):
    pass


class ForgeProtocol(Protocol):
    # Every open pull request of yours, as the forge lists them.
    async def pulls(self) -> PullListing: ...

    # The open pull request numbered `number`, whoever opened it. Raises for
    # one that is missing, closed or merged.
    async def pull(self, number: int) -> PullRequest: ...

    # Open a pull request for `branch` against `base`, both as the forge has
    # them.
    async def open_pull(
        self, branch: str, base: str, *, title: str, body: str
    ) -> Opened: ...

    async def labels(self, number: int) -> list[str]: ...

    # Several go on or off in one call rather than one apiece: two labels put
    # on for the same reason should not be able to half-happen.
    async def label(
        self, number: int, *, add: Sequence[str] = (), remove: Sequence[str] = ()
    ) -> None: ...

    # Every review thread, settled or not: the reader skips the settled ones,
    # and a count of the open ones is what says a branch has work.
    # `bots` names the logins whose comments count as an app's, where the
    # forge does not say so itself.
    async def threads(self, number: int, bots: Sequence[str]) -> list[Thread]: ...

    async def reply(self, number: int, thread: Thread, body: str) -> None: ...

    async def resolve(self, number: int, thread: Thread) -> None: ...

    # What CI made of the branch as it stands now, not as the listing saw it.
    async def board(self, branch: str) -> Board: ...

    # Every run of the check on `branch`, earlier attempts included.
    async def runs(self, branch: str, check: Check) -> int: ...

    async def rerun(self, check: Check) -> None: ...

    # What the check's job printed, whole: trimming it is the reader's call.
    async def log(self, check: Check) -> str: ...

    # A whole review in one call, so an adapter resolves what it needs to
    # anchor the items once instead of once per item. Each goes up anchored to
    # its line, or plainly where the forge refuses the anchor: losing the
    # anchor is fine, losing the item is not.
    # The one call here that does not raise: it stops at the first item that
    # will not go up at all and answers how far it got, because what is
    # already posted cannot be taken down again and the caller has to decide
    # about it rather than retry it.
    async def comment(self, number: int, findings: Sequence[Finding]) -> Posted: ...

    # One plain comment of yours on the pull request, never a review thread:
    # the first one carrying `marker` is edited to `body`, and with none `body`
    # is posted. The adapter writes `marker` above `body`, so the next call
    # finds it.
    async def note(self, number: int, body: str, *, marker: str) -> None: ...

    # The new issue, by the number the forge gave it.
    async def issue(self, title: str, body: str) -> Opened: ...

    # Every open issue you opened and every one you are assigned, as the forge
    # listed them, and whether it would list them all. An issue a login in
    # `bots` opened is an app's.
    async def issues(self, bots: Sequence[str]) -> Issues: ...

    # The same bargain as `label`, on an issue: an issue and a pull request are
    # different things to both forges' clients, and only one command edits each.
    async def label_issue(
        self, number: int, *, add: Sequence[str] = (), remove: Sequence[str] = ()
    ) -> None: ...

    # `child` is a part of `epic` afterwards. By number on both forges, though
    # neither relationship endpoint takes one: resolving a number to whatever
    # the API wants is the adapter's business.
    async def attach(self, epic: int, child: int) -> None: ...

    # `number` cannot start until `blocker` lands.
    async def blocks(self, number: int, blocker: int) -> None: ...

    # The label exists with this colour and description afterwards, whether or
    # not it did before.
    async def ensure_label(self, spec: LabelSpec) -> None: ...
