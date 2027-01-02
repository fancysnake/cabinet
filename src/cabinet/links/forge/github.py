"""GitHub through `gh`."""

import json
from collections.abc import Iterable, Sequence
from typing import TypeAlias
from urllib.parse import quote

from pydantic import (
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)
from typing_extensions import override

from cabinet.links.forge.asking import asked, quoted, tried
from cabinet.pacts.forge import ForgeError, ForgeLimitedError, ForgeProtocol
from cabinet.pacts.issues import Issue, Issues, Opened
from cabinet.pacts.project import LabelSpec
from cabinet.pacts.pulls import PULL_LIMIT, Board, Check, PullListing, PullRequest
from cabinet.pacts.threads import Comment, Finding, Posted, Remark, Thread, remarked

# `labels` rides along so the wait label can be read without a call per pull
# request: the listing is the only place every open branch is in hand at once.
# `--limit` because gh's own default is thirty, and a pull request that falls
# off the end of the listing is one no ritual ever sees. gh pages behind it,
# but `--author` sends it through search, which stops at a thousand: a listing
# that comes back this long is reported as truncated.
_FIELDS = "number,title,headRefName,baseRefName,url,updatedAt,labels"
_LIST = f"gh pr list --author @me --state open --limit {PULL_LIMIT} --json {_FIELDS}"

# One pull request by number, whoever opened it. The listing asks for open ones
# only; this answers for a closed one too, so the state is read.
_VIEW = f"gh pr view {{number}} --json {_FIELDS},state"
_OPEN = "OPEN"

# Every page is read; the page size only sets how many calls a board costs.
# The branch as the ref rather than a sha, so each call asks about the head the
# branch has at that moment. `filter=latest` is the endpoint's own default,
# so a re-run's earlier attempt is never the answer.
_BOARD = "repos/{{owner}}/{{repo}}/commits/{branch}/check-runs?per_page=100"

# Every run of one check on the head, earlier attempts included: the count is
# the answer, so a page of one carries it.
_RUNS = (
    "repos/{{owner}}/{{repo}}/commits/{branch}/check-runs"
    "?check_name={name}&filter=all&per_page=1"
)

# GraphQL rather than `pulls/<number>/comments`, because the REST endpoint
# carries no resolution state: it answers a settled thread and a live one
# identically, and a cast that cannot tell them apart works twice. Both ids
# ride along: the reply endpoint takes `databaseId`, the mutation takes `id`.
# Both connections are paged by cursor, the comments nested in each thread by
# a query of their own: a page is never taken for the whole answer.
_THREADS = """\
query($owner: String!, $repo: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved path line
          comments(first: 100) {
            pageInfo { hasNextPage endCursor }
            nodes {
              databaseId author { login __typename } body viewerDidAuthor
              isMinimized
            } } } } } } }"""

_COMMENTS = """\
query($id: ID!, $after: String) {
  node(id: $id) { ... on PullRequestReviewThread {
    comments(first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        databaseId author { login __typename } body viewerDidAuthor isMinimized
      } } } } }"""

_RESOLVE = """\
mutation($id: ID!) {
  resolveReviewThread(input: {threadId: $id}) { thread { isResolved } } }"""

_PASSED = "success"

_BOT = "Bot"

# What an author is to the repository is asked for by login: the word GitHub
# puts on a comment says only that they belong, at any permission. `maintain`
# answers as `write` here, `triage` as `read`.
_PERMISSION = (
    "gh api repos/{{owner}}/{{repo}}/collaborators/{login}/permission --jq .permission"
)
_WRITES = ("admin", "write")

# The login gh gives an author it has no account for.
_GONE = "app/"

# Where a listing of issues stops. gh takes a limit rather than a page size
# and pages the endpoint behind it itself, so the limit is set past the
# backlog a project grows to: `answer` ends its task on a listing cut short.
# A cap is still a cap, so a listing that comes back this long is reported as
# truncated rather than taken for the whole backlog.
_ISSUE_PAGE = 1000

# Asked twice, once per way an issue can be yours: gh takes one of `--author`
# and `--assignee` per listing and ANDs them when given both.
_ISSUES = (
    f"gh issue list {{who}} @me --state open --limit {_ISSUE_PAGE} "
    "--json number,title,url,body,labels,author"
)

# A relationship endpoint takes the issue's database id, which is not the
# number anything else here names an issue by.
_ID = "repos/{{owner}}/{{repo}}/issues/{number} --jq .id"
_SUB_ISSUES = "repos/{{owner}}/{{repo}}/issues/{epic}/sub_issues"
_BLOCKED_BY = "repos/{{owner}}/{{repo}}/issues/{number}/dependencies/blocked_by"


class _Label(BaseModel):
    name: str


class _Labels(BaseModel):
    labels: list[_Label]


# Aliased rather than renamed downstream: `gh --json` picks the spelling, and
# one mapping here beats camelCase running through every step.
# `populate_by_name` is not for any caller: without it mypy's pydantic plugin
# cannot name the aliased field in the generated `__init__` and falls back to
# `**kwargs: Any`, which this project refuses.
class _Pull(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    number: int
    title: str
    url: str
    branch: str = Field(alias="headRefName")
    base: str = Field(alias="baseRefName")
    updated_at: str = Field(alias="updatedAt")
    labels: list[_Label] = []


class _Viewed(_Pull):
    state: str


class _Check(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    name: str
    # Null while a run is still going.
    conclusion: str | None = None
    title: str | None = Field(
        default=None, validation_alias=AliasPath("output", "title")
    )


# The endpoint wraps the board in one key, and it stays wrapped until it is
# parsed: unwrapping with `--jq` would move the reading into the command.
class _Board(BaseModel):
    total_count: int
    check_runs: list[_Check] = []


# `__typename` says what kind of account wrote it: an app is a `Bot`.
class _Author(BaseModel):
    login: str = ""
    kind: str = Field(default="", alias="__typename")


class _Comment(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int = Field(alias="databaseId")
    author: _Author | None = None
    body: str = ""
    mine: bool = Field(default=False, alias="viewerDidAuthor")
    hidden: bool = Field(default=False, alias="isMinimized")


# Required wherever a connection is read: without it a full page and the
# whole answer look the same.
class _Page(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    more: bool = Field(alias="hasNextPage")
    cursor: str | None = Field(default=None, alias="endCursor")


class _Comments(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    page: _Page = Field(alias="pageInfo")
    nodes: list[_Comment] = []


class _Thread(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    resolved: bool = Field(alias="isResolved")
    path: str | None = None
    line: int | None = None
    comments: _Comments


class _ThreadNodes(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    page: _Page = Field(alias="pageInfo")
    nodes: list[_Thread] = []


# Required, with no default standing in for a path that is not there: gh
# exits 0 on a `pullRequest: null` answer, which carries no GraphQL error, and
# a default would read that as a pull request with nothing raised on it — so
# the review would post as though the threads had never been written. An
# answer this cannot find the threads in is an answer this cannot read.
class _Threads(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    threads: _ThreadNodes = Field(
        validation_alias=AliasPath("data", "repository", "pullRequest", "reviewThreads")
    )


# Required for the reason `_Threads` is: a `node: null` answer is not a thread
# with nothing more said on it.
class _MoreComments(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    comments: _Comments = Field(validation_alias=AliasPath("data", "node", "comments"))


# Who opened an issue, as `gh issue list` spells it.
class _Opener(BaseModel):
    login: str = ""
    is_bot: bool = False

    # gh spells an author with no id as an app named nothing, so an account
    # that is gone reads as an app: its login is `app/` and no more.
    @property
    def gone(self) -> bool:
        return self.login == _GONE


class _Issue(BaseModel):
    number: int
    title: str
    url: str
    body: str = ""
    labels: list[_Label] = []
    # Null where the account is gone.
    author: _Opener | None = None


# The REST answer to opening one, which spells its URL the API's way.
class _Opened(BaseModel):
    number: int
    html_url: str


_PULLS: TypeAdapter[list[_Pull]] = TypeAdapter(list[_Pull])
_ISSUE_LIST: TypeAdapter[list[_Issue]] = TypeAdapter(list[_Issue])
_BOARDS: TypeAdapter[list[_Board]] = TypeAdapter(list[_Board])


# `gh` knows which repository this is, but graphql variables are not a REST
# path and nothing fills an `{owner}` in for them — so the slug is asked for
# once and split by the shell rather than by a second call.
def _graphql(query: str, *variables: str) -> str:
    extra = "".join(f" {part}" for part in variables)
    return (
        'slug="$(gh repo view --json nameWithOwner -q .nameWithOwner)" && '
        f"gh api graphql -f query={quoted(query)}"
        f' -f owner="${{slug%/*}}" -f repo="${{slug#*/}}"{extra}'
    )


def _pull(found: _Pull) -> PullRequest:
    return PullRequest(
        number=found.number,
        title=found.title,
        url=found.url,
        branch=found.branch,
        base=found.base,
        updated_at=found.updated_at,
        labels=[label.name for label in found.labels],
    )


def _issue(found: _Issue, writers: set[str], bots: Sequence[str]) -> Issue:
    author = found.author or _Opener()
    login = "" if author.gone else author.login
    return Issue(
        number=found.number,
        title=found.title,
        url=found.url,
        body=found.body,
        labels=[label.name for label in found.labels],
        author=login,
        bot=(author.is_bot and not author.gone) or login in bots,
        collaborator=login in writers,
    )


# Whether `login` can write to the repository. A refusal is a no: what the
# forge will not vouch for is not read by an agent nobody attends.
async def _writes(login: str) -> bool:
    said = await tried(_PERMISSION.format(login=quote(login, safe="")))
    return said.exit_code == 0 and said.stdout.strip() in _WRITES


# Which of `logins` can write to the repository, one call each.
async def _writers(logins: Iterable[str]) -> set[str]:
    return {login for login in sorted(set(logins)) if login and await _writes(login)}


# Which of the people who opened `assigned` can write to the repository. An
# issue you opened is yours whatever this says, and an app's is an app's, so
# neither costs a call.
async def _issue_writers(
    authored: list[_Issue], assigned: list[_Issue], bots: Sequence[str]
) -> set[str]:
    yours = {row.number for row in authored}
    others = {
        row.author.login
        for row in assigned
        if row.number not in yours
        and row.author
        and not row.author.is_bot
        and row.author.login not in bots
    }
    return await _writers(others)


def _check(found: _Check) -> Check:
    passed = None if found.conclusion is None else found.conclusion == _PASSED
    return Check(name=found.name, passed=passed, title=found.title or "", id=found.id)


# Asked once for a whole review rather than once per item: every anchored
# comment on one pull request is anchored to the same head. Empty where no
# item wants an anchor, and where gh would not say — an item then goes up
# plainly, which is the same bargain a refused anchor makes.
async def _head(number: int, findings: Sequence[Finding]) -> str:
    if all(finding.line is None for finding in findings):
        return ""
    try:
        head = await asked(
            f"gh pr view {number} --json headRefOid -q .headRefOid",
            "gh could not read the head commit",
        )
    except ForgeError:
        return ""
    return head.strip()


# The line has to be one this pull request's diff touches, or the API answers
# 422. When it does, and for an item about the change as a whole, the item
# goes on as a plain comment: losing the anchor is fine, losing the item is
# not. What comes back is what stopped it, or nothing.
async def _one(number: int, finding: Finding, *, head: str) -> str:
    if finding.line is not None and head:
        anchored = await tried(
            f"gh api repos/{{owner}}/{{repo}}/pulls/{number}/comments"
            f" -f commit_id={quoted(head)}"
            f" -f path={quoted(finding.path)} -F line={finding.line}"
            f" -f side=RIGHT -f body={quoted(finding.body)}"
        )
        if anchored.exit_code == 0:
            return ""
    try:
        await asked(
            f"gh pr comment {number} --body {quoted(finding.body)}",
            f"could not comment on #{number}",
        )
    except ForgeError as error:
        return str(error)
    return ""


# One extra call per relationship, and there is no avoiding it: the listing
# carries numbers, the endpoints take ids, and nothing maps one to the other
# but asking.
async def _id(number: int) -> str:
    said = await asked(
        f"gh api {_ID.format(number=number)}", f"could not read the id of #{number}"
    )
    return said.strip()


# Your open issues by one `gh issue list` filter, `--author` or `--assignee`.
async def _issue_rows(who: str) -> list[_Issue]:
    listed = await asked(_ISSUES.format(who=who), "gh could not list your issues")
    try:
        return _ISSUE_LIST.validate_json(listed)
    except ValidationError as error:
        msg = f"gh returned issues this could not read: {error}"
        raise ForgeError(msg) from error


# The numbers already on one end of a relationship.
async def _linked(path: str, complaint: str) -> set[int]:
    said = await asked(f"gh api {path} --paginate --jq '.[].number'", complaint)
    return {int(number) for number in said.split()}


# Both relationships are the other issue's id posted to an endpoint of this
# one. The API answers a link already there with a 422, so a refusal is
# checked against what is linked: a cast run again is not refused on every
# link it made the first time, and the listing is paid only on a refusal.
async def _link(path: str, field: str, other: int, complaint: str) -> None:
    held = await _id(other)
    try:
        await asked(f"gh api {path} -X POST -F {field}={held}", complaint)
    except ForgeError:
        if other in await _linked(path, complaint):
            return
        raise


# Where the next page starts; nothing on the first.
def _after(cursor: str | None) -> tuple[str, ...]:
    return () if cursor is None else (f"-f after={quoted(cursor)}",)


async def _thread_page(number: int, cursor: str | None) -> _ThreadNodes:
    answered = await asked(
        _graphql(_THREADS, *_after(cursor), f"-F number={number}"),
        "gh could not read the threads",
    )
    try:
        return _Threads.model_validate_json(answered).threads
    except ValidationError as error:
        msg = f"gh returned threads this could not read: {error}"
        raise ForgeError(msg) from error


async def _comment_page(thread: str, cursor: str | None) -> _Comments:
    answered = await asked(
        _graphql(_COMMENTS, f"-f id={quoted(thread)}", *_after(cursor)),
        f"gh could not read the comments on thread {thread}",
    )
    try:
        return _MoreComments.model_validate_json(answered).comments
    except ValidationError as error:
        msg = f"gh returned comments this could not read: {error}"
        raise ForgeError(msg) from error


# Every comment from the page in hand on, asking for the rest.
async def _comment_nodes(thread: str, held: _Comments) -> list[_Comment]:
    if not held.page.more:
        return held.nodes
    rest = await _comment_page(thread, held.page.cursor)
    return held.nodes + await _comment_nodes(thread, rest)


# A thread with every one of its comments, however many pages they came on.
_Whole: TypeAlias = tuple[_Thread, list[_Comment]]


# Every thread from the page `cursor` starts on.
async def _threads_from(number: int, cursor: str | None) -> list[_Whole]:
    page = await _thread_page(number, cursor)
    found = [
        (node, await _comment_nodes(node.id, node.comments)) for node in page.nodes
    ]
    if not page.page.more:
        return found
    return found + await _threads_from(number, page.page.cursor)


# Who wrote `comments` and is not already known: you, an app or a login `bots`
# names cost no call, since none of them is read for what they can write.
def _unknown(comments: Iterable[_Comment], bots: Sequence[str]) -> set[str]:
    return {
        one.author.login
        for one in comments
        if one.author
        and not one.mine
        and one.author.kind != _BOT
        and one.author.login not in bots
    }


async def _login() -> str:
    login = await asked("gh api user --jq .login", "gh could not say who you are")
    return login.strip()


# Every plain comment on the pull request, which is an issue comment to
# GitHub, paged by gh. jq writes one object a line, so the answer stays what
# `Remark` reads whole however many pages there were.
async def _remarks(number: int) -> list[Remark]:
    mine = f".user.login == {json.dumps(await _login())}"
    shaped = (
        '.[] | {ref: .html_url, author: (.user.login // ""),'
        f' body: (.body // ""), mine: ({mine}),'
        " hidden: (.minimized != null)}"
    )
    found = await asked(
        f"gh api repos/{{owner}}/{{repo}}/issues/{number}/comments --paginate"
        f" --jq {quoted(shaped)}",
        f"could not read the comments on #{number}",
    )
    try:
        return [Remark.model_validate_json(line) for line in found.splitlines()]
    except ValidationError as error:
        msg = f"gh returned comments this could not read: {error}"
        raise ForgeError(msg) from error


def _thread(
    found: _Thread, nodes: list[_Comment], bots: Sequence[str], writers: set[str]
) -> Thread:
    return Thread(
        id=found.id,
        resolved=found.resolved,
        path=found.path or "",
        line=found.line,
        comments=[
            Comment(
                id=str(comment.id),
                author=comment.author.login if comment.author else "",
                body=comment.body,
                mine=comment.mine,
                bot=comment.author is not None
                and (comment.author.kind == _BOT or comment.author.login in bots),
                collaborator=comment.author is not None
                and comment.author.login in writers,
                hidden=comment.hidden,
            )
            for comment in nodes
        ],
    )


class GithubForge(ForgeProtocol):
    @override
    async def pulls(self) -> PullListing:
        listed = await asked(_LIST, "gh could not list your pull requests")
        try:
            found = [_pull(row) for row in _PULLS.validate_json(listed)]
        except ValidationError as error:
            msg = f"gh returned something unreadable: {error}"
            raise ForgeError(msg) from error
        return PullListing(pulls=found, truncated=len(found) >= PULL_LIMIT)

    @override
    async def pull(self, number: int) -> PullRequest:
        seen = await asked(
            _VIEW.format(number=number), f"gh could not read pull request #{number}"
        )
        try:
            found = _Viewed.model_validate_json(seen)
        except ValidationError as error:
            msg = f"gh returned a pull request this could not read: {error}"
            raise ForgeError(msg) from error
        if found.state != _OPEN:
            msg = f"pull request #{number} is not open: {found.state.lower()}"
            raise ForgeError(msg)
        return _pull(found)

    @override
    async def open_pull(
        self, branch: str, base: str, *, title: str, body: str
    ) -> Opened:
        made = await asked(
            "gh api repos/{owner}/{repo}/pulls -X POST"
            f" -f head={quoted(branch)} -f base={quoted(base)}"
            f" -f title={quoted(title)} -f body={quoted(body)}",
            "could not open the pull request",
        )
        try:
            opened = _Opened.model_validate_json(made)
        except ValidationError as error:
            msg = f"gh returned a pull request this could not read: {error}"
            raise ForgeError(msg) from error
        return Opened(number=opened.number, url=opened.html_url)

    @override
    async def labels(self, number: int) -> list[str]:
        seen = await asked(
            f"gh pr view {number} --json labels", "gh could not read the labels"
        )
        try:
            return [label.name for label in _Labels.model_validate_json(seen).labels]
        except ValidationError as error:
            msg = f"gh returned labels this could not read: {error}"
            raise ForgeError(msg) from error

    # Idempotent on gh's side, so a branch that already carries a label costs
    # one call and no complaint.
    @override
    async def label(
        self, number: int, *, add: Sequence[str] = (), remove: Sequence[str] = ()
    ) -> None:
        flags = [f"--add-label {quoted(one)}" for one in add]
        flags += [f"--remove-label {quoted(one)}" for one in remove]
        if not flags:
            return
        await asked(
            f"gh pr edit {number} {' '.join(flags)}", f"could not label #{number}"
        )

    # The review threads, then the review items posted as plain comments.
    @override
    async def threads(self, number: int, bots: Sequence[str]) -> list[Thread]:
        whole = await _threads_from(number, None)
        writers = await _writers(
            _unknown([one for _, row in whole for one in row], bots)
        )
        found = [_thread(node, row, bots, writers) for node, row in whole]
        return found + remarked(await _remarks(number))

    # The path without the number answers 404, and the reply goes under the
    # thread's first comment: that is the one the REST id names a thread by.
    @override
    async def reply(self, number: int, thread: Thread, body: str) -> None:
        if not thread.comments:
            msg = f"thread {thread.id} has no comment to reply under"
            raise ForgeError(msg)
        first = thread.comments[0].id
        await asked(
            f"gh api repos/{{owner}}/{{repo}}/pulls/{number}/comments/{first}/replies"
            f" -f body={quoted(body)}",
            f"could not reply on thread {thread.id}",
        )

    @override
    async def resolve(self, number: int, thread: Thread) -> None:
        await asked(
            _graphql(_RESOLVE, f"-f id={quoted(thread.id)}"),
            f"could not resolve thread {thread.id}",
        )

    # `--slurp` wraps the pages in one array: each is an object of its own.
    @override
    async def board(self, branch: str) -> Board:
        path = _BOARD.format(branch=branch)
        answered = await asked(
            f"gh api {quoted(path)} --paginate --slurp",
            "gh could not read the check board",
        )
        try:
            pages = _BOARDS.validate_json(answered)
        except ValidationError as error:
            msg = f"gh returned a board this could not read: {error}"
            raise ForgeError(msg) from error
        return Board(
            checks=[_check(run) for found in pages for run in found.check_runs]
        )

    @override
    async def runs(self, branch: str, check: Check) -> int:
        path = _RUNS.format(branch=branch, name=quote(check.name, safe=""))
        answered = await asked(
            f"gh api {quoted(path)}", f"gh could not count the runs of {check.name}"
        )
        try:
            runs = _Board.model_validate_json(answered)
        except ValidationError as error:
            msg = f"gh returned runs this could not read: {error}"
            raise ForgeError(msg) from error
        return runs.total_count

    # A check run GitHub Actions made shares its id with the job, which is
    # what `gh run` takes. A check some other app posted has no job, and gh
    # says so.
    @override
    async def rerun(self, check: Check) -> None:
        await asked(
            f"gh run rerun --job {check.id}", f"gh could not rerun {check.name}"
        )

    # The failed steps only: the rest of a job is setup that went fine.
    @override
    async def log(self, check: Check) -> str:
        return await asked(
            f"gh run view --job {check.id} --log-failed",
            f"gh could not read the log of {check.name}",
        )

    # One head commit for the whole review, and one pass down the items.
    @override
    async def comment(self, number: int, findings: Sequence[Finding]) -> Posted:
        head = await _head(number, findings)
        posted = 0
        for finding in findings:
            try:
                stopped = await _one(number, finding, head=head)
            except ForgeLimitedError as error:
                return Posted(count=posted, stopped=str(error))
            if stopped:
                return Posted(count=posted, stopped=stopped)
            posted += 1
        return Posted(count=posted)

    # A pull request's plain comments are its issue's comments on GitHub, so
    # no review thread is ever among them. jq picks the marked ones out of
    # every page, of those whoever gh is logged in as wrote: anyone can type
    # the marker.
    @override
    async def note(self, number: int, body: str, *, marker: str) -> None:
        mine = f".user.login == {json.dumps(await _login())}"
        marked = (
            f".[] | select({mine} and (.body | contains({json.dumps(marker)}))) | .id"
        )
        text = f"{marker}\n\n{body}"
        found = await asked(
            f"gh api repos/{{owner}}/{{repo}}/issues/{number}/comments --paginate"
            f" --jq {quoted(marked)}",
            f"could not read the comments on #{number}",
        )
        if ids := found.split():
            await asked(
                f"gh api repos/{{owner}}/{{repo}}/issues/comments/{ids[0]} -X PATCH"
                f" -f body={quoted(text)}",
                f"could not edit the comment on #{number}",
            )
            return
        await asked(
            f"gh pr comment {number} --body {quoted(text)}",
            f"could not comment on #{number}",
        )

    # The API rather than `gh issue create`, which prints a URL and nothing
    # else: the number is what attaches the issue under its epic and names it
    # in the report, and reading it back out of the URL would be guessing.
    @override
    async def issue(self, title: str, body: str) -> Opened:
        made = await asked(
            "gh api repos/{owner}/{repo}/issues -X POST"
            f" -f title={quoted(title)} -f body={quoted(body)}",
            "could not open the issue",
        )
        try:
            opened = _Opened.model_validate_json(made)
        except ValidationError as error:
            msg = f"gh returned an issue this could not read: {error}"
            raise ForgeError(msg) from error
        return Opened(number=opened.number, url=opened.html_url)

    @override
    async def issues(self, bots: Sequence[str]) -> Issues:
        authored = await _issue_rows("--author")
        assigned = await _issue_rows("--assignee")
        writers = await _issue_writers(authored, assigned, bots)
        return Issues(
            authored=[_issue(row, writers, bots) for row in authored],
            assigned=[_issue(row, writers, bots) for row in assigned],
            # A full listing may be a full backlog, and there is no total to
            # compare against: either way the rest of it is unaccounted for.
            truncated=max(len(authored), len(assigned)) >= _ISSUE_PAGE,
        )

    @override
    async def label_issue(
        self, number: int, *, add: Sequence[str] = (), remove: Sequence[str] = ()
    ) -> None:
        flags = [f"--add-label {quoted(one)}" for one in add]
        flags += [f"--remove-label {quoted(one)}" for one in remove]
        if not flags:
            return
        await asked(
            f"gh issue edit {number} {' '.join(flags)}", f"could not label #{number}"
        )

    @override
    async def attach(self, epic: int, child: int) -> None:
        await _link(
            _SUB_ISSUES.format(epic=epic),
            "sub_issue_id",
            child,
            f"could not attach #{child} under #{epic}",
        )

    @override
    async def blocks(self, number: int, blocker: int) -> None:
        await _link(
            _BLOCKED_BY.format(number=number),
            "issue_id",
            blocker,
            f"could not say #{number} is blocked by #{blocker}",
        )

    # `--force` updates a label that is already there instead of refusing it,
    # which is what makes the ritual safe to cast again.
    @override
    async def ensure_label(self, spec: LabelSpec) -> None:
        await asked(
            f"gh label create {quoted(spec.name)} --color {quoted(spec.color)}"
            f" --description {quoted(spec.description)} --force",
            f"could not create the label {spec.name}",
        )
