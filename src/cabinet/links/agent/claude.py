"""Asking Claude, with a shell.

Every job has plain `Bash`, and nothing here denies a command: a prefix list
cannot, when `mise exec` or `sh -c` runs anything. The sandbox the cast runs
in is the boundary. Unattended, every call runs under `dontAsk`, so a cast
never hangs on a prompt. Attended, the mode is `auto`, with somebody there to
be asked.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar, assert_never

from claude_agent_sdk import ClaudeSDKError
from pydantic import BaseModel
from typing_extensions import override
from vekna.folio.coding import (
    ApprovalRejectedError,
    CodingOpts,
    CodingOutputError,
    Session,
    approved,
    coding,
)
from vekna.folio.coding_claude import ClaudeOptions
from vekna.lexicon import RitualError

from cabinet.pacts.agent import AgentProtocol, Fallen, Job, Misread, Prompt, Rejected
from cabinet.pacts.project import Project

_LOG = logging.getLogger(__name__)
AnsweredT = TypeVar("AnsweredT")
_OutputT = TypeVar("_OutputT", bound=BaseModel)

_READER = ["Read", "Grep", "Glob", "Bash"]
_WRITER = ["Edit", "Write", "MultiEdit"]


# A job without the edit tools is not read-only: its shell writes.
def allowed_tools(job: Job) -> list[str]:
    match job:
        case "plan" | "review" | "doc":
            return [*_READER]
        case "build" | "fix":
            return [*_READER, *_WRITER]
        case _:
            assert_never(job)


# A key is what makes a call a continuation: the same key twice is an agent
# that remembers writing the first answer.
def _session(key: str | None) -> Session:
    return Session.CONTINUE if key is not None else Session.NEW


# Both failure policies, in one place: the two calls below it are the same
# call with and without a shape, and answering one death differently
# depending on which a step reached for is how a night ends two ways.
# Caught here and nowhere else, because an agent dying mid-flight has to end
# the run but the report is owed first, and an exception leaving a step takes
# the report with it — so the failure comes back as a value.
# `CodingOutputError` is a `RitualError`, so it is caught ahead of the rest or
# not at all, and it is answered differently: an agent whose JSON does not fit
# the schema is a bad answer, not a dead CLI, and ending the whole night over
# one would cost every pull request behind this one.
async def _guarded(
    call: Callable[[], Awaitable[AnsweredT]],
) -> AnsweredT | Fallen | Misread:
    try:
        return await call()
    except CodingOutputError as error:
        return Misread(reason=f"the agent did not answer in the shape asked: {error}")
    except (ClaudeSDKError, RitualError, OSError) as error:
        _LOG.exception("the agent stopped mid-flight")
        return Fallen(reason=f"the agent stopped mid-flight: {error}")


class ClaudeAgent(AgentProtocol):
    def __init__(self, project: Project, *, attended: bool) -> None:
        self._project = project
        self._attended = attended

    def _opts(self, prompt: Prompt, job: Job, *, escalated: bool) -> CodingOpts:
        agent = self._project.agent
        return CodingOpts(
            model=agent.models.of(job, escalated=escalated),
            focus_options=ClaudeOptions(
                permission_mode="auto" if self._attended else "dontAsk",
                allowed_tools=allowed_tools(job),
                effort=agent.effort,
                max_turns=agent.max_turns or None,
                skills=[*prompt.skills],
            ),
        )

    @override
    async def ask(
        self,
        prompt: Prompt,
        *,
        job: Job,
        key: str | None = None,
        escalated: bool = False,
    ) -> Fallen | None:
        answered = await _guarded(
            lambda: coding(
                prompt.text,
                opts=self._opts(prompt, job, escalated=escalated),
                session=_session(key),
                key=key,
            )
        )
        # Nothing was asked for in a shape, so there is no shape to misread:
        # what a caller of this one wants to know is whether the agent died.
        return answered if isinstance(answered, Fallen) else None

    @override
    async def ask_for(
        self,
        prompt: Prompt,
        *,
        output: type[_OutputT],
        job: Job,
        key: str | None = None,
        escalated: bool = False,
    ) -> _OutputT | Fallen | Misread:
        return await _guarded(
            lambda: coding(
                prompt.text,
                output=output,
                opts=self._opts(prompt, job, escalated=escalated),
                session=_session(key),
                key=key,
            )
        )

    # A rejection is a `RitualError` too, so it is read before `_guarded`
    # takes every one of those for a dead agent.
    @override
    async def approved(
        self, prompt: Prompt, *, job: Job, key: str
    ) -> str | Fallen | Rejected:
        async def discussed() -> str | Rejected:
            try:
                proposal = await approved(
                    prompt.text,
                    key=key,
                    opts=self._opts(prompt, job, escalated=False),
                    session=_session(key),
                )
            except ApprovalRejectedError as error:
                return Rejected(reason=str(error))
            return proposal.text

        answered = await _guarded(discussed)
        # Nothing was asked for in a shape, as in `ask`: anything but an
        # answer or your rejection is the agent not getting that far.
        if isinstance(answered, str | Rejected):
            return answered
        return Fallen(reason=answered.reason)
