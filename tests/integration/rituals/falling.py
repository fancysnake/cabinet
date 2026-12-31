"""An agent that dies on every call, bound in place of the real one.

The trial's coding double answers from a script and raises on a call nobody
scripted, which is the test's mistake and not the agent's death — so a dead
agent is a service double at the protocol boundary instead.
"""

from typing import TypeVar

from pydantic import BaseModel
from typing_extensions import override

from cabinet.inits.services import Services
from cabinet.pacts.agent import AgentProtocol, Fallen, Job, Misread, Prompt, Rejected
from cabinet.pacts.project import Project
from cabinet.pacts.services import bind

_OutputT = TypeVar("_OutputT", bound=BaseModel)


class FallingAgent(AgentProtocol):
    # `answered` is what a call asking for its shape gets back, so the death
    # is the next call's.
    def __init__(self, answered: BaseModel | None = None) -> None:
        self._answered = answered

    @override
    async def ask(
        self,
        prompt: Prompt,
        *,
        job: Job,
        key: str | None = None,
        escalated: bool = False,
    ) -> Fallen | None:
        return Fallen(reason="the agent stopped mid-flight: boom")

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
        if isinstance(self._answered, output):
            return self._answered
        return Fallen(reason="the agent stopped mid-flight: boom")

    @override
    async def approved(
        self, prompt: Prompt, *, job: Job, key: str
    ) -> Fallen | Rejected | None:
        return Fallen(reason="the agent stopped mid-flight: boom")


class _Falling(Services):
    def __init__(self, answered: BaseModel | None) -> None:
        super().__init__()
        self._answered = answered

    @override
    def agent(self, project: Project, *, attended: bool) -> AgentProtocol:
        return FallingAgent(self._answered)


def falling(answered: BaseModel | None = None) -> None:
    bind(_Falling(answered))
