"""What every ritual test starts from: the services wired, a project in hand."""

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TypeVar

import pytest
from pydantic import BaseModel
from vekna.lexicon import Done, step
from vekna.trial import Trial

from cabinet.inits.services import Services
from cabinet.pacts.healing import TASKS, Pulled, Run, Task
from cabinet.pacts.project import Agent, Models, Project
from cabinet.pacts.pulls import PULL_LIMIT, Board, Check, PullRequest, Watched
from cabinet.pacts.services import bind

_ResultT = TypeVar("_ResultT")
_RunT = TypeVar("_RunT", bound=Run)

# The same rows the real forge would list, in gh's own spelling.
LIST = (
    f"gh pr list --author @me --state open --limit {PULL_LIMIT} "
    "--json number,title,headRefName,baseRefName,url,updatedAt,labels"
)
# One pull request by number: what a branch surveyed again is read with.
VIEW = (
    "gh pr view 7 "
    "--json number,title,headRefName,baseRefName,url,updatedAt,labels,state"
)
STATUS = "git status --porcelain"
HERE = "git rev-parse --abbrev-ref HEAD"
CHECKOUT = "git -c checkout.defaultRemote=origin checkout feature"
# The remote fetch, the look for a local base, and its fast-forward.
FETCH = (
    "git fetch --prune origin",
    "git rev-parse --verify --quiet refs/heads/main",
    "git fetch --show-forced-updates . refs/remotes/origin/main:refs/heads/main",
)
GPG_TTY = 'GPG_TTY="${GPG_TTY:-$(tty </dev/tty 2>/dev/null)}"'
LABELS = "gh pr view 7 --json labels"
# The graphql call's jq holds brackets a glob would read as a character class,
# so the pattern names the two ends of the command and nothing in between.
THREADS = "slug=*gh api graphql*-F number=7"

# The one pull request most tests are about.
_NUMBER = 7

# A model per job, so a test reads off the model which job a call ran as.
AGENT = Agent(
    models=Models(
        plan="plan-model",
        build="build-model",
        review="review-model",
        fix="fix-model",
        doc="doc-model",
        escalated="escalated-model",
    )
)

_LAST = {"hasNextPage": False}


def board(name: str = "feature") -> str:
    path = f"repos/{{owner}}/{{repo}}/commits/{name}/check-runs?per_page=100"
    return f"gh api '{path}' --paginate --slurp"


def commit(message: str) -> str:
    return (
        "git add -A && (git diff --cached --quiet || ("
        f"{GPG_TTY} git commit -m '{message}' && echo committed))"
    )


def row(number: int = _NUMBER, **extra: object) -> dict[str, object]:
    return {
        "number": number,
        "title": f"pr {number}",
        "headRefName": "feature" if number == _NUMBER else f"feature-{number}",
        "baseRefName": "main",
        "url": f"https://github.com/o/r/pull/{number}",
        "updatedAt": "2026-08-01T22:00:00Z",
        "labels": [],
        **extra,
    }


# The checks as a survey reads them off the board, each with its configured
# job: the project's own, or the defaults.
def watched(*checks: Check, of: Project | None = None) -> list[Watched]:
    return Board(checks=list(checks)).watched(of or Project())


# One CI job more than a branch fits at the highest bound, and what a cast
# says of it.
_CROWD = 65
_CROWD_BOUND = 5
OVERRUN = (
    f"{_CROWD} CI jobs at --bound {_CROWD_BOUND} can take more steps than a cast"
    " has: configure fewer CI jobs or cast with a smaller --bound"
)


def crowded(kind: type[_RunT], *, tasks: tuple[Task, ...] = TASKS) -> _RunT:
    jobs: dict[str, dict[str, str]] = {
        "checks": {},
        **{f"job{index}": {} for index in range(_CROWD - 1)},
    }
    crowd = Project.model_validate({"ci": {"jobs": jobs}})
    return kind(attended=True, project=crowd, bound=_CROWD_BOUND, tasks=list(tasks))


def fetches(trial: Trial) -> None:
    for command in FETCH:
        trial.shell.replies(when=command)


def listing(*rows: dict[str, object]) -> str:
    return json.dumps(list(rows))


# What `VIEW` answers: the one pull request, wearing `labels`.
def viewed(*labels: str, state: str = "OPEN") -> str:
    worn = [{"name": label} for label in labels]
    return json.dumps(row(labels=worn, state=state))


# The listing and the single read of pull request 7, both wearing `labels`.
def surveyed(trial: Trial, *labels: str) -> None:
    worn = [{"name": label} for label in labels]
    trial.shell.replies(when=LIST, stdout=listing(row(labels=worn)), always=True)
    trial.shell.replies(when=VIEW, stdout=viewed(*labels), always=True)


# One page of a GraphQL connection, with a cursor to the next where there is one.
def page(nodes: list[dict[str, object]], cursor: str = "") -> dict[str, object]:
    info = {"hasNextPage": True, "endCursor": cursor} if cursor else _LAST
    return {"pageInfo": info, "nodes": nodes}


def comment(
    number: int, author: str = "reviewer", body: str = "hm", *, mine: bool = False
) -> dict[str, object]:
    return {
        "databaseId": number,
        "author": {"login": author},
        "body": body,
        "viewerDidAuthor": mine,
    }


# A review thread, its `comments` one page of them.
def node(
    node_id: str,
    comments: dict[str, object],
    *,
    resolved: bool = False,
    path: str | None = None,
    line: int | None = None,
) -> dict[str, object]:
    return {
        "id": node_id,
        "isResolved": resolved,
        "path": path,
        "line": line,
        "comments": comments,
    }


# What `gh api` answers to who can write, for any login.
PERMISSION = "gh api repos/{owner}/{repo}/collaborators/*/permission*"


# What `gh api graphql` answers for one page of a pull request's threads.
def threads_page(connection: dict[str, object]) -> str:
    return json.dumps(
        {"data": {"repository": {"pullRequest": {"reviewThreads": connection}}}}
    )


def _pull() -> PullRequest:
    return PullRequest(
        number=_NUMBER,
        title="pr 7",
        url="https://github.com/o/r/pull/7",
        branch="feature",
        base="main",
        updated_at="2026-08-01T22:00:00Z",
    )


@pytest.fixture(autouse=True)
def _wired() -> None:
    bind(Services())


# The user config vekna reads, in place of the operator's own.
@pytest.fixture(autouse=True)
def user_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    named = home / "vekna" / "config.toml"
    named.parent.mkdir(parents=True)
    return named


@pytest.fixture
def project() -> Project:
    return Project(agent=AGENT)


@pytest.fixture
def pull() -> PullRequest:
    return _pull()


@pytest.fixture
def work() -> Pulled:
    return Pulled(run=Run(project=Project(agent=AGENT), attended=False), pr=_pull())


# A whole cast reads its project from the cwd, the way a real one does.
@pytest.fixture
def here(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / ".vekna.toml").write_text('[rituals]\nmodules = ["cabinet.rituals"]\n')
    monkeypatch.chdir(tmp_path)
    return tmp_path


# A medium answers only inside a step, so an adapter call is run as one. The
# payload class is declared afresh each time: the trial forgets the step at
# its end, and vekna routes by class, so nothing collides. `Done` carries only
# a model, so what the call returned comes back past it.
def drive(trial: Trial, call: Callable[[], Awaitable[_ResultT]]) -> _ResultT:
    class _Driven(BaseModel):
        pass

    came: list[_ResultT] = []

    @step
    async def driven(_: _Driven) -> Done[None]:
        came.append(await call())
        return Done(None)

    trial.walk(driven, _Driven())
    return came[0]


# Everybody who commented is asked about once, and nobody can write.
def strangers(trial: Trial) -> None:
    trial.shell.replies(when=PERMISSION, stdout="none\n", always=True)
