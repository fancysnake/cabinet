# Public API

Another tome can build its own rituals on cabinet's forge and git adapters.
It imports them from one module, `cabinet.api`:

```python
from cabinet.api import ForgeError, Project, PullRequest, services
```

Every name below keeps its import path and its meaning across minor releases.
A change that breaks one is a major release. Every other module under
`cabinet` is internal and can move in any release.

| name          | what it is                                                        |
| ------------- | ----------------------------------------------------------------- |
| `services`    | returns the bound services: `.project(needs)`, `.forge(project)`, `.scm(project)` |
| `Project`     | the `[cabinet]` table of the repository at the current directory  |
| `PullRequest` | one open pull request: number, title, url, branch, base, labels   |
| `Thread`      | one review thread and its comments                                |
| `Finding`     | one review item, anchored to a path and a line                    |
| `Posted`      | what came of posting a review: how many items, and what stopped it |
| `ForgeError`  | the forge would not answer, or answered something unreadable      |
| `ScmError`    | git said no                                                       |

## Wiring

Importing `cabinet.api` binds the services. It registers no ritual and no
step, so the importing tome does not take cabinet's rituals. A tome that also
loads `cabinet.rituals` shares the one binding.

## Reading a pull request

`services().project(needs)` checks only the `[cabinet]` keys named in
`needs`. A ritual that only talks to the forge needs `forge`:

```python
from pydantic import BaseModel
from vekna.lexicon import Done, step

from cabinet.api import services


class Asked(BaseModel):
    number: int


@step
async def read(asked: Asked) -> Done[str]:
    project = services().project(frozenset({"forge"}))
    pull = await services().forge(project).pull(asked.number)
    return Done(pull.branch)
```

`pull(number)` returns the open pull request with that number, whoever opened
it. It raises `ForgeError` for one that is missing, closed or merged. The
forge and git calls run through vekna's shell, so they belong inside a step.
