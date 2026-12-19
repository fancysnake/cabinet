# Public API

Another tome can build its own rituals on cabinet's forge and git adapters.
It imports them from one module, `cabinet.api`:

```python
from cabinet.api import FORGE_NEEDS, ForgeError, Project, PullRequest, services
```

Every name below keeps its import path and its meaning across minor releases.
A change that breaks one is a major release. Every other module under
`cabinet` is internal and can move in any release.

| name              | what it is                                                        |
| ----------------- | ----------------------------------------------------------------- |
| `services`        | returns the bound services as a `SurfaceProtocol`                 |
| `SurfaceProtocol` | what `services` returns: `.project(needs)`, `.forge(project)`, `.scm(project)` |
| `ForgeProtocol`   | what `.forge(project)` returns: the calls on a forge              |
| `ScmProtocol`     | what `.scm(project)` returns: the calls on git                    |
| `FORGE_NEEDS`     | the `[cabinet]` keys a ritual that only talks to the forge needs  |
| `Project`         | the `[cabinet]` table of the repository at the current directory  |
| `PullRequest`     | one open pull request: number, title, url, branch, base, labels   |
| `Thread`          | one review thread and its comments                                |
| `Finding`         | one review item, anchored to a path and a line                    |
| `Posted`          | what came of posting a review: how many items, and what stopped it |
| `ForgeError`      | the forge would not answer, or answered something unreadable      |
| `ScmError`        | git said no                                                       |

## Wiring

Importing `cabinet.api` binds the services. It registers no ritual and no
step, so the importing tome does not take cabinet's rituals. A tome that also
loads `cabinet.rituals` shares the one binding.

## Reading a pull request

`services().project(needs)` checks only the `[cabinet]` keys named in
`needs`. A key it does not know is dropped without a message, so a misspelled
key leaves the setting at its default. `FORGE_NEEDS` is the set for a ritual
that only talks to the forge:

```python
from pydantic import BaseModel
from vekna.lexicon import Done, step

from cabinet.api import FORGE_NEEDS, services


class Asked(BaseModel):
    number: int


class Read(BaseModel):
    branch: str


@step
async def read(asked: Asked) -> Done[Read]:
    project = services().project(FORGE_NEEDS)
    pull = await services().forge(project).pull(asked.number)
    return Done(Read(branch=pull.branch))
```

`pull(number)` returns the open pull request with that number, whoever opened
it. It raises `ForgeError` for one that is missing, closed or merged. The
forge and git calls run through vekna's shell, so they belong inside a step.
