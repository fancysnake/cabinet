"""GitLab through `glab`, hosted or self-hosted alike.

Every call is `glab api` against the REST API with `:id` standing for the
project the worktree's remote names — so a self-hosted instance needs nothing
here, only `glab auth login --hostname`.
"""

import re
import sys
from collections.abc import Sequence
from typing import TypeVar
from urllib.parse import quote

from pydantic import BaseModel, TypeAdapter, ValidationError
from typing_extensions import override

from cabinet.links.forge.asking import asked, quoted, tried
from cabinet.pacts.forge import ForgeError, ForgeLimitedError, ForgeProtocol
from cabinet.pacts.issues import Issue, Issues, Opened
from cabinet.pacts.project import LabelSpec
from cabinet.pacts.pulls import PULL_LIMIT, Board, Check, PullListing, PullRequest
from cabinet.pacts.threads import Comment, Finding, Posted, Remark, Thread, remarked

_PAGE = 100

_LIST = f"projects/:id/merge_requests?scope=created_by_me&state=opened&per_page={_PAGE}"

# The pages that hold `PULL_LIMIT` merge requests.
_PULL_PAGES = PULL_LIMIT // _PAGE

# The state of a merge request that is neither closed, merged nor locked.
_OPENED = "opened"

_PASSED = "success"
# Still on its way, as opposed to finished badly.
_PENDING = ("pending", "running", "created", "waiting_for_resource", "preparing")


class _Author(BaseModel):
    id: int | None = None
    username: str = ""


# Whoever glab is logged in as. Required: a note whose author has no id is
# nobody's, and would be yours if you had none either.
class _User(BaseModel):
    id: int


class _MergeRequest(BaseModel):
    iid: int
    title: str
    web_url: str
    source_branch: str
    target_branch: str
    updated_at: str
    labels: list[str] = []


class _Viewed(_MergeRequest):
    state: str


class _DiffRefs(BaseModel):
    base_sha: str
    head_sha: str
    start_sha: str


class _Anchored(BaseModel):
    diff_refs: _DiffRefs


class _Located(BaseModel):
    web_url: str


class _Position(BaseModel):
    new_path: str = ""
    new_line: int | None = None


class _Note(BaseModel):
    id: int
    body: str = ""
    author: _Author = _Author()
    resolvable: bool = False
    resolved: bool = False
    position: _Position | None = None


class _Discussion(BaseModel):
    id: str
    notes: list[_Note] = []


class _Status(BaseModel):
    id: int
    name: str
    status: str
    description: str | None = None


class _Issue(BaseModel):
    iid: int
    web_url: str


# `:id` stands for this project everywhere in a path, but a link's target
# project is a field rather than a path, and a field is not substituted.
class _Project(BaseModel):
    id: int


# One issue linked to another, and how, as seen from the issue asked about.
# The project too: an iid is only unique within one.
class _Linked(BaseModel):
    project_id: int
    iid: int
    link_type: str


_MERGE_REQUESTS: TypeAdapter[list[_MergeRequest]] = TypeAdapter(list[_MergeRequest])
_DISCUSSIONS: TypeAdapter[list[_Discussion]] = TypeAdapter(list[_Discussion])
_NOTES: TypeAdapter[list[_Note]] = TypeAdapter(list[_Note])
_STATUSES: TypeAdapter[list[_Status]] = TypeAdapter(list[_Status])


class _Listed(BaseModel):
    iid: int
    title: str
    web_url: str
    # Null on an issue opened without one.
    description: str | None = None
    labels: list[str] = []
    author: _Author = _Author()


# One project member and their access level: 30 is Developer, the lowest that
# pushes.
class _Member(BaseModel):
    id: int
    access_level: int = 0


_DEVELOPER = 30

_LISTED: TypeAdapter[list[_Listed]] = TypeAdapter(list[_Listed])
_MEMBERS: TypeAdapter[list[_Member]] = TypeAdapter(list[_Member])
_LINKED: TypeAdapter[list[_Linked]] = TypeAdapter(list[_Linked])
_MERGE_REQUEST: TypeAdapter[_MergeRequest] = TypeAdapter(_MergeRequest)
_VIEWED: TypeAdapter[_Viewed] = TypeAdapter(_Viewed)
_ANCHORED: TypeAdapter[_Anchored] = TypeAdapter(_Anchored)
_LOCATED: TypeAdapter[_Located] = TypeAdapter(_Located)
_ISSUE: TypeAdapter[_Issue] = TypeAdapter(_Issue)
_PROJECT: TypeAdapter[_Project] = TypeAdapter(_Project)
_USER: TypeAdapter[_User] = TypeAdapter(_User)

_T = TypeVar("_T")


def _api(path: str, *flags: str) -> str:
    extra = "".join(f" {flag}" for flag in flags)
    return f"glab api {quoted(path)}{extra}"


# GitLab runs a line opening on a slash command as a quick action, in a note
# or a new description alike. An escaped slash renders the same and runs
# nothing.
def _inert(text: str) -> str:
    return re.sub(r"^/", r"\\/", text, flags=re.MULTILINE)


# What glab answered to `command`, read by `adapter`; `what` names it in the
# error when it cannot be read.
async def _read(
    adapter: TypeAdapter[_T], command: str, complaint: str, what: str
) -> _T:
    answered = await asked(command, complaint)
    try:
        return adapter.validate_json(answered)
    except ValidationError as error:
        msg = f"glab returned {what} this could not read: {error}"
        raise ForgeError(msg) from error


# The listing at `path`, which carries `per_page` already, through page `last`.
# The `x-next-page` and `Link` headers go unread so the answer stays a bare JSON
# body: a short page is the last one, and a full last page costs one more ask
# that comes back empty.
async def _pages(
    adapter: TypeAdapter[list[_T]],
    path: str,
    complaint: str,
    what: str,
    last: int = sys.maxsize,
) -> list[_T]:
    listed: list[_T] = []
    for page in range(1, last + 1):
        rows = await _read(adapter, _api(f"{path}&page={page}"), complaint, what)
        listed += rows
        if len(rows) < _PAGE:
            break
    return listed


def _pull(found: _MergeRequest) -> PullRequest:
    return PullRequest(
        number=found.iid,
        title=found.title,
        url=found.web_url,
        branch=found.source_branch,
        base=found.target_branch,
        updated_at=found.updated_at,
        labels=found.labels,
    )


def _issue(found: _Listed, writers: set[int], bots: Sequence[str]) -> Issue:
    return Issue(
        number=found.iid,
        title=found.title,
        url=found.web_url,
        body=found.description or "",
        labels=found.labels,
        author=found.author.username,
        bot=found.author.username in bots,
        collaborator=found.author.id in writers,
    )


# Which of `authors` can write to the project: members at Developer or
# above, inherited ones included. GitLab says so about nobody on a note or an
# issue, so the members are listed, and only when somebody with an id is
# asked about. A refusal is nobody.
async def _writers(authors: Sequence[_Author]) -> set[int]:
    if not (asked_about := {one.id for one in authors if one.id is not None}):
        return set()
    try:
        members = await _pages(
            _MEMBERS,
            f"projects/:id/members/all?per_page={_PAGE}",
            "glab could not list the members",
            "members",
        )
    except ForgeError:
        return set()
    return {
        one.id
        for one in members
        if one.access_level >= _DEVELOPER and one.id in asked_about
    }


def _check(found: _Status) -> Check:
    if found.status == _PASSED:
        passed = True
    elif found.status in _PENDING:
        passed = None
    else:
        passed = False
    return Check(
        name=found.name, passed=passed, title=found.description or "", id=found.id
    )


def _thread(
    found: _Discussion, me: int, bots: Sequence[str], writers: set[int]
) -> Thread:
    first = found.notes[0]
    position = first.position or _Position()
    return Thread(
        id=found.id,
        resolved=first.resolved,
        path=position.new_path,
        line=position.new_line,
        comments=[
            Comment(
                id=str(note.id),
                author=note.author.username,
                body=note.body,
                mine=note.author.id == me,
                bot=note.author.username in bots,
                collaborator=note.author.id in writers,
            )
            for note in found.notes
        ],
    )


# Neither on a line nor in a thread.
def _plain(note: _Note) -> bool:
    return note.position is None and not note.resolvable


# A plain note of yours carrying `marker`.
def _marked(note: _Note, marker: str, *, me: int) -> bool:
    return _plain(note) and note.author.id == me and marker in note.body


def _remark(note: _Note, me: int, *, at: str) -> Remark:
    return Remark(
        ref=f"{at}#note_{note.id}",
        author=note.author.username,
        body=note.body,
        mine=note.author.id == me,
    )


async def _project_id() -> int:
    project = await _read(
        _PROJECT, _api("projects/:id"), "glab could not read the project", "a project"
    )
    return project.id


# Your open issues by one `scope`, `created_by_me` or `assigned_to_me`.
async def _issue_rows(scope: str) -> list[_Listed]:
    return await _read(
        _LISTED,
        _api(f"projects/:id/issues?state=opened&scope={scope}&per_page={_PAGE}"),
        "glab could not list your issues",
        "issues",
    )


# Both relationships are the one endpoint with a different `link_type`, and
# both want the target project spelled out even when it is this one. The API
# refuses a duplicate, so a refusal is checked against what is linked, and
# the listing is paid only on a refusal.
async def _link(number: int, other: int, kind: str, complaint: str) -> None:
    path = f"projects/:id/issues/{number}/links"
    project = await _project_id()
    try:
        await asked(
            _api(
                path,
                "-X POST",
                f"-F target_project_id={project}",
                f"-F target_issue_iid={other}",
                f"-f link_type={kind}",
            ),
            complaint,
        )
    except ForgeError:
        if await _linked(path, project, other, kind, complaint):
            return
        raise


# Whether issue `other` of `project` is linked as `kind` already.
async def _linked(
    path: str, project: int, other: int, kind: str, complaint: str
) -> bool:
    linked = await _read(_LINKED, _api(f"{path}?per_page={_PAGE}"), complaint, "links")
    return any(
        one.project_id == project and one.iid == other and one.link_type == kind
        for one in linked
    )


async def _refs(number: int) -> _DiffRefs:
    anchored = await _read(
        _ANCHORED,
        _api(f"projects/:id/merge_requests/{number}"),
        "glab could not read the merge request",
        "a merge request",
    )
    return anchored.diff_refs


# Read once for a whole review rather than once per item: every anchored
# discussion on one merge request carries the same refs. None where no item
# wants an anchor, and where glab would not say — an item then goes up as a
# plain note, which is the same bargain a refused anchor makes.
async def _anchor(number: int, findings: Sequence[Finding]) -> _DiffRefs | None:
    if all(finding.line is None for finding in findings):
        return None
    try:
        return await _refs(number)
    except ForgeError:
        return None


# A line outside the diff is refused — then the item goes on as a plain note,
# as it does for an item about the change as a whole. What comes back is what
# stopped it, or nothing.
async def _one(number: int, finding: Finding, *, refs: _DiffRefs | None) -> str:
    body = quoted(_inert(finding.body))
    if finding.line is not None and refs is not None:
        anchored = await tried(
            _api(
                f"projects/:id/merge_requests/{number}/discussions",
                "-X POST",
                f"-f body={body}",
                "-f 'position[position_type]=text'",
                f"-f 'position[base_sha]={refs.base_sha}'",
                f"-f 'position[head_sha]={refs.head_sha}'",
                f"-f 'position[start_sha]={refs.start_sha}'",
                f"-f position[new_path]={quoted(finding.path)}",
                f"-f position[old_path]={quoted(finding.path)}",
                f"-F 'position[new_line]={finding.line}'",
            )
        )
        if anchored.exit_code == 0:
            return ""
    try:
        await asked(
            f"glab mr note {number} -m {body}", f"could not comment on !{number}"
        )
    except ForgeError as error:
        return str(error)
    return ""


class GitlabForge(ForgeProtocol):
    @override
    async def pulls(self) -> PullListing:
        listed = await _pages(
            _MERGE_REQUESTS,
            _LIST,
            "glab could not list your merge requests",
            "merge requests",
            last=_PULL_PAGES,
        )
        return PullListing(
            pulls=[_pull(found) for found in listed],
            truncated=len(listed) >= PULL_LIMIT,
        )

    @override
    async def pull(self, number: int) -> PullRequest:
        found = await _read(
            _VIEWED,
            _api(f"projects/:id/merge_requests/{number}"),
            f"glab could not read merge request !{number}",
            "a merge request",
        )
        if found.state != _OPENED:
            msg = f"merge request !{number} is not open: {found.state}"
            raise ForgeError(msg)
        return _pull(found)

    @override
    async def open_pull(
        self, branch: str, base: str, *, title: str, body: str
    ) -> Opened:
        opened = await _read(
            _ISSUE,
            _api(
                "projects/:id/merge_requests",
                "-X POST",
                f"-f source_branch={quoted(branch)}",
                f"-f target_branch={quoted(base)}",
                f"-f title={quoted(title)}",
                f"-f description={quoted(_inert(body))}",
            ),
            "could not open the merge request",
            "a merge request",
        )
        return Opened(number=opened.iid, url=opened.web_url)

    @override
    async def labels(self, number: int) -> list[str]:
        seen = await _read(
            _MERGE_REQUEST,
            _api(f"projects/:id/merge_requests/{number}"),
            "glab could not read the labels",
            "labels",
        )
        return seen.labels

    @override
    async def label(
        self, number: int, *, add: Sequence[str] = (), remove: Sequence[str] = ()
    ) -> None:
        flags = [f"--label {quoted(one)}" for one in add]
        flags += [f"--unlabel {quoted(one)}" for one in remove]
        if not flags:
            return
        await asked(
            f"glab mr update {number} {' '.join(flags)}", f"could not label !{number}"
        )

    @override
    async def threads(self, number: int, bots: Sequence[str]) -> list[Thread]:
        me = await _read(
            _USER, _api("user"), "glab could not say who you are", "a user"
        )
        found = await _pages(
            _DISCUSSIONS,
            f"projects/:id/merge_requests/{number}/discussions?per_page={_PAGE}",
            "glab could not read the discussions",
            "discussions",
        )
        # A discussion is a review thread when its first note can be resolved;
        # the rest are system notes and plain remarks, which nobody triages.
        reviews = [one for one in found if one.notes and one.notes[0].resolvable]
        others = [
            note.author
            for one in reviews
            for note in one.notes
            if note.author.id != me.id and note.author.username not in bots
        ]
        writers = await _writers(others)
        held = [_thread(one, me.id, bots, writers) for one in reviews]
        at = await _read(
            _LOCATED,
            _api(f"projects/:id/merge_requests/{number}"),
            "glab could not read the merge request",
            "a merge request",
        )
        notes = [note for one in found for note in one.notes if _plain(note)]
        return held + remarked([_remark(note, me.id, at=at.web_url) for note in notes])

    @override
    async def reply(self, number: int, thread: Thread, body: str) -> None:
        await asked(
            _api(
                f"projects/:id/merge_requests/{number}/discussions/{thread.id}/notes",
                "-X POST",
                f"-f body={quoted(_inert(body))}",
            ),
            f"could not reply on discussion {thread.id}",
        )

    @override
    async def resolve(self, number: int, thread: Thread) -> None:
        await asked(
            _api(
                f"projects/:id/merge_requests/{number}/discussions/{thread.id}",
                "-X PUT",
                "-F resolved=true",
            ),
            f"could not resolve discussion {thread.id}",
        )

    # Commit statuses rather than pipelines, because that is where an external
    # coverage service posts its patch summary — the same "N% of diff hit"
    # line the GitHub board carries.
    @override
    async def board(self, branch: str) -> Board:
        found = await _pages(
            _STATUSES,
            f"projects/:id/repository/commits/{branch}/statuses?per_page={_PAGE}",
            "glab could not read the commit statuses",
            "statuses",
        )
        return Board(checks=[_check(status) for status in found])

    @override
    async def runs(self, branch: str, check: Check) -> int:
        name = quote(check.name, safe="")
        statuses = await _read(
            _STATUSES,
            _api(
                f"projects/:id/repository/commits/{branch}/statuses"
                f"?name={name}&all=true&per_page={_PAGE}"
            ),
            f"glab could not count the runs of {check.name}",
            "statuses",
        )
        return len(statuses)

    # A status CI posted for one of its own jobs shares its id with the job,
    # which is what a retry takes. One an external service posted has no job,
    # and glab says so.
    @override
    async def rerun(self, check: Check) -> None:
        await asked(
            _api(f"projects/:id/jobs/{check.id}/retry", "-X POST"),
            f"glab could not retry {check.name}",
        )

    @override
    async def log(self, check: Check) -> str:
        return await asked(
            _api(f"projects/:id/jobs/{check.id}/trace"),
            f"glab could not read the log of {check.name}",
        )

    # One read of the diff refs for the whole review, and one pass down the
    # items.
    @override
    async def comment(self, number: int, findings: Sequence[Finding]) -> Posted:
        refs = await _anchor(number, findings)
        posted = 0
        for finding in findings:
            try:
                stopped = await _one(number, finding, refs=refs)
            except ForgeLimitedError as error:
                return Posted(count=posted, stopped=str(error))
            if stopped:
                return Posted(count=posted, stopped=stopped)
            posted += 1
        return Posted(count=posted)

    # Notes rather than discussions: every note on the merge request, each page
    # of them. Only a plain one of yours is taken: one on a line or in a thread
    # is a review thread, and anyone can type the marker.
    @override
    async def note(self, number: int, body: str, *, marker: str) -> None:
        me = await _read(
            _USER, _api("user"), "glab could not say who you are", "a user"
        )
        text = f"{marker}\n\n{_inert(body)}"
        found = await _pages(
            _NOTES,
            f"projects/:id/merge_requests/{number}/notes?per_page={_PAGE}",
            f"could not read the notes on !{number}",
            "notes",
        )
        if marked := [one for one in found if _marked(one, marker, me=me.id)]:
            await asked(
                _api(
                    f"projects/:id/merge_requests/{number}/notes/{marked[0].id}",
                    "-X PUT",
                    f"-f body={quoted(text)}",
                ),
                f"could not edit the note on !{number}",
            )
            return
        await asked(
            f"glab mr note {number} -m {quoted(text)}",
            f"could not comment on !{number}",
        )

    @override
    async def issue(self, title: str, body: str) -> Opened:
        opened = await _read(
            _ISSUE,
            _api(
                "projects/:id/issues",
                "-X POST",
                f"-f title={quoted(title)}",
                f"-f description={quoted(_inert(body))}",
            ),
            "could not open the issue",
            "an issue",
        )
        return Opened(number=opened.iid, url=opened.web_url)

    @override
    async def issues(self, bots: Sequence[str]) -> Issues:
        authored = await _issue_rows("created_by_me")
        assigned = await _issue_rows("assigned_to_me")
        yours = {row.iid for row in authored}
        writers = await _writers(
            [
                row.author
                for row in assigned
                if row.iid not in yours and row.author.username not in bots
            ]
        )
        return Issues(
            authored=[_issue(row, writers, bots) for row in authored],
            assigned=[_issue(row, writers, bots) for row in assigned],
            # A full page may be a short page, as it is for the board: what is
            # past it is not asked for, so the cast never sees it.
            truncated=max(len(authored), len(assigned)) >= _PAGE,
        )

    @override
    async def label_issue(
        self, number: int, *, add: Sequence[str] = (), remove: Sequence[str] = ()
    ) -> None:
        flags = [f"--label {quoted(one)}" for one in add]
        flags += [f"--unlabel {quoted(one)}" for one in remove]
        if not flags:
            return
        await asked(
            f"glab issue update {number} {' '.join(flags)}",
            f"could not label #{number}",
        )

    # `relates_to` and not a parent link: epics and child items are Premium,
    # and a relation is what every tier has.
    @override
    async def attach(self, epic: int, child: int) -> None:
        await _link(
            epic, child, "relates_to", f"could not attach #{child} under #{epic}"
        )

    @override
    async def blocks(self, number: int, blocker: int) -> None:
        await _link(
            number,
            blocker,
            "is_blocked_by",
            f"could not say #{number} is blocked by #{blocker}",
        )

    # Created, or updated where it is already there: the API refuses a
    # duplicate name, and a label that exists is not a failure of the ritual.
    @override
    async def ensure_label(self, spec: LabelSpec) -> None:
        colour = f"-f color={quoted(f'#{spec.color}')}"
        description = f"-f description={quoted(spec.description)}"
        made = await tried(
            _api(
                "projects/:id/labels",
                "-X POST",
                f"-f name={quoted(spec.name)}",
                colour,
                description,
            )
        )
        if made.exit_code == 0:
            return
        await asked(
            _api(
                f"projects/:id/labels/{quote(spec.name, safe='')}",
                "-X PUT",
                colour,
                description,
            ),
            f"could not create the label {spec.name}",
        )
