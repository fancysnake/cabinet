"""What is said to glab, and what is made of the answer."""

import json
from collections.abc import Iterable

import pytest
from vekna.trial import Trial

from cabinet.links.forge.gitlab import GitlabForge
from cabinet.pacts.forge import ForgeError
from cabinet.pacts.issues import Issue, Issues, Opened
from cabinet.pacts.pulls import PULL_LIMIT, Board, Check, PullRequest
from cabinet.pacts.threads import ITEM, Comment, Finding, Posted, Thread, settles
from tests.conftest import drive

_FORGE = GitlabForge()

# The merge requests the listing stops at, at a hundred a page.
_PULL_PAGES = PULL_LIMIT // 100

_LIST = (
    "glab api 'projects/:id/merge_requests"
    "?scope=created_by_me&state=opened&per_page=100&page=1'"
)
_DISCUSSIONS = (
    "glab api 'projects/:id/merge_requests/7/discussions?per_page=100&page=1'"
)
_SECOND = "glab api 'projects/:id/merge_requests/7/discussions?per_page=100&page=2'"
_USER = "glab api user"
_MEMBERS = "glab api 'projects/:id/members/all?per_page=100&page=1'"
_STATUSES = (
    "glab api 'projects/:id/repository/commits/feature/statuses?per_page=100&page=1'"
)
_STATUSES_SECOND = (
    "glab api 'projects/:id/repository/commits/feature/statuses?per_page=100&page=2'"
)
_MR = "glab api projects/:id/merge_requests/7"
_THREAD = Thread(
    id="d1",
    resolved=False,
    path="src/thing.py",
    line=12,
    comments=[Comment(id="101", author="reviewer", body="guard this")],
)
_ANCHORED = [Finding(path="src/thing.py", line=12, body="hm")]
# One line GitLab would run as a quick action, and one it would not.
_COMMANDING = "fine\n/close\nsee /usr"
_ESCAPED = "'fine\n\\/close\nsee /usr'"
# Two anchored items in one review, which is what the diff refs are read once
# for.
_SEVERAL = [
    Finding(path="src/thing.py", line=12, body="one"),
    Finding(path="src/other.py", line=3, body="two"),
]


def _mr(iid: int, **extra: object) -> dict[str, object]:
    return {
        "iid": iid,
        "title": f"mr {iid}",
        "web_url": f"https://gitlab.example/o/r/-/merge_requests/{iid}",
        "source_branch": f"feature-{iid}",
        "target_branch": "main",
        "updated_at": "2026-08-01T22:00:00Z",
        "labels": [],
        **extra,
    }


# Open discussions, one note each, numbered by `numbers`.
def _discussions(numbers: Iterable[int]) -> str:
    return json.dumps(
        [
            {"id": f"d{one}", "notes": [{"id": one, "resolvable": True}]}
            for one in numbers
        ]
    )


def _opened(numbers: Iterable[int]) -> list[Thread]:
    return [
        Thread(
            id=f"d{one}",
            resolved=False,
            comments=[Comment(id=str(one), author="", body="")],
        )
        for one in numbers
    ]


_WEB = "https://gitlab.example/o/r/-/merge_requests/7"
_NOTE = f"{_WEB}#note_12"
_ITEM = f"## Review\n\nthe docs are stale\n\n{ITEM}"
_PLAIN = Thread(
    id=_NOTE,
    resolved=False,
    plain=True,
    comments=[Comment(id=_NOTE, author="me", body=_ITEM, mine=True)],
)


# A plain note of yours: `_logged_in` answers that you are user 1.
def _note(number: int, body: str) -> dict[str, object]:
    return {"id": number, "body": body, "author": {"id": 1, "username": "me"}}


# Each note alone in a discussion of its own, as GitLab lists a plain one.
def _notes(*notes: dict[str, object]) -> str:
    return json.dumps(
        [{"id": f"d{index}", "notes": [one]} for index, one in enumerate(notes)]
    )


# Whoever glab is logged in as, asked before the discussions are read.
def _logged_in(trial: Trial) -> None:
    trial.shell.replies(when=_USER, stdout=json.dumps({"id": 1}))


# Where the merge request lives, which a plain note is linked by.
def _located(trial: Trial) -> None:
    trial.shell.replies(when=_MR, stdout=json.dumps({"web_url": _WEB}))


class TestPulls:
    @staticmethod
    def test_merge_requests_become_pull_requests(trial: Trial) -> None:
        trial.shell.replies(
            when=_LIST, stdout=json.dumps([_mr(7, labels=["pr::wait"])])
        )

        assert drive(trial, _FORGE.pulls).pulls == [
            PullRequest(
                number=7,
                title="mr 7",
                url="https://gitlab.example/o/r/-/merge_requests/7",
                branch="feature-7",
                base="main",
                updated_at="2026-08-01T22:00:00Z",
                labels=["pr::wait"],
            )
        ]
        assert trial.shell.commands == [_LIST]

    # A full page is not the whole listing: the merge request past it is as
    # much yours as the first.
    @staticmethod
    def test_a_full_page_is_followed_by_the_next(trial: Trial) -> None:
        trial.shell.replies(
            when=_LIST, stdout=json.dumps([_mr(iid) for iid in range(1, 101)])
        )
        trial.shell.replies(
            when=_LIST.replace("&page=1", "&page=2"),
            stdout=json.dumps([_mr(iid) for iid in range(101, 151)]),
        )

        listed = drive(trial, _FORGE.pulls)

        assert [pull.number for pull in listed.pulls] == list(range(1, 151))
        assert not listed.truncated

    # The heal step budget is sized for the listing limit: past it the cast would
    # run out of steps and lose its report, so the listing stops there as GitHub's does.
    @staticmethod
    def test_a_listing_stops_at_the_limit_and_says_it_was_cut_short(
        trial: Trial,
    ) -> None:
        for page in range(1, _PULL_PAGES + 2):
            first = (page - 1) * 100 + 1
            trial.shell.replies(
                when=_LIST.replace("&page=1", f"&page={page}"),
                stdout=json.dumps([_mr(iid) for iid in range(first, first + 100)]),
            )

        listed = drive(trial, _FORGE.pulls)

        assert [pull.number for pull in listed.pulls] == list(range(1, PULL_LIMIT + 1))
        assert listed.truncated
        assert len(trial.shell.commands) == _PULL_PAGES

    @staticmethod
    def test_a_glab_that_will_not_answer(trial: Trial) -> None:
        trial.shell.replies(when=_LIST, exit_code=1, stderr="401")

        with pytest.raises(ForgeError, match=r"could not list.*401"):
            drive(trial, _FORGE.pulls)

    @staticmethod
    def test_a_listing_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=_LIST, stdout="[{}]")

        with pytest.raises(ForgeError, match="merge requests this could not read"):
            drive(trial, _FORGE.pulls)


class TestPull:
    @staticmethod
    def test_an_open_merge_request_is_read_whoever_opened_it(trial: Trial) -> None:
        trial.shell.replies(when=_MR, stdout=json.dumps(_mr(7, state="opened")))

        assert drive(trial, lambda: _FORGE.pull(7)) == PullRequest(
            number=7,
            title="mr 7",
            url="https://gitlab.example/o/r/-/merge_requests/7",
            branch="feature-7",
            base="main",
            updated_at="2026-08-01T22:00:00Z",
        )

    @staticmethod
    @pytest.mark.parametrize("state", ["closed", "merged", "locked"])
    def test_one_that_is_not_open_is_refused(trial: Trial, state: str) -> None:
        trial.shell.replies(when=_MR, stdout=json.dumps(_mr(7, state=state)))

        with pytest.raises(ForgeError, match=f"!7 is not open: {state}"):
            drive(trial, lambda: _FORGE.pull(7))

    @staticmethod
    def test_one_the_forge_does_not_have(trial: Trial) -> None:
        trial.shell.replies(when=_MR, exit_code=1, stderr="404 Not Found")

        with pytest.raises(ForgeError, match=r"could not read merge request !7.*404"):
            drive(trial, lambda: _FORGE.pull(7))

    @staticmethod
    def test_an_answer_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=_MR, stdout="{}")

        with pytest.raises(ForgeError, match="a merge request this could not read"):
            drive(trial, lambda: _FORGE.pull(7))


class TestLabels:
    @staticmethod
    def test_read_off_the_merge_request(trial: Trial) -> None:
        trial.shell.replies(when=_MR, stdout=json.dumps(_mr(7, labels=["bug"])))

        assert drive(trial, lambda: _FORGE.labels(7)) == ["bug"]

    @staticmethod
    def test_labels_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=_MR, stdout="{}")

        with pytest.raises(ForgeError, match="labels this could not read"):
            drive(trial, lambda: _FORGE.labels(7))

    @staticmethod
    def test_both_halves_go_in_one_call(trial: Trial) -> None:
        trial.shell.replies(when="glab mr update 7*")

        drive(
            trial,
            lambda: _FORGE.label(
                7, add=["v:refresh:started"], remove=["v:refresh:done"]
            ),
        )

        assert trial.shell.commands == [
            "glab mr update 7 --label v:refresh:started --unlabel v:refresh:done"
        ]

    @staticmethod
    def test_nothing_to_change_is_no_call(trial: Trial) -> None:
        drive(trial, lambda: _FORGE.label(7))

        assert not trial.shell.commands


class TestThreads:
    @staticmethod
    def test_resolvable_discussions_become_threads(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        answer = [
            {
                "id": "d1",
                "notes": [
                    {
                        "id": 101,
                        "body": "guard this",
                        "author": {"username": "reviewer"},
                        "resolvable": True,
                        "resolved": False,
                        "position": {"new_path": "src/thing.py", "new_line": 12},
                    }
                ],
            },
            {"id": "d2", "notes": [{"id": 102, "body": "changed the title"}]},
        ]
        trial.shell.replies(when=_DISCUSSIONS, stdout=json.dumps(answer))

        assert drive(trial, lambda: _FORGE.threads(7, [])) == [_THREAD]

    @staticmethod
    def test_a_note_a_named_login_wrote_is_a_bots(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        notes = [
            {"id": 101, "author": {"username": "alice"}, "resolvable": True},
            {"id": 102, "author": {"username": "reviewer"}},
        ]
        trial.shell.replies(
            when=_DISCUSSIONS, stdout=json.dumps([{"id": "d1", "notes": notes}])
        )

        [thread] = drive(trial, lambda: _FORGE.threads(7, ["alice"]))

        assert [one.bot for one in thread.comments] == [True, False]

    @staticmethod
    def test_discussions_past_a_full_page_are_asked_for(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        trial.shell.replies(when=_DISCUSSIONS, stdout=_discussions(range(100)))
        trial.shell.replies(when=_SECOND, stdout=_discussions([100]))

        assert drive(trial, lambda: _FORGE.threads(7, [])) == _opened(range(101))
        assert trial.shell.commands == [_USER, _DISCUSSIONS, _SECOND, _MR]

    # The next-page headers go unread, so a full last page costs one
    # more ask, which comes back empty.
    @staticmethod
    def test_an_exactly_full_last_page(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        trial.shell.replies(when=_DISCUSSIONS, stdout=_discussions(range(100)))
        trial.shell.replies(when=_SECOND, stdout="[]")

        assert drive(trial, lambda: _FORGE.threads(7, [])) == _opened(range(100))
        assert trial.shell.commands == [_USER, _DISCUSSIONS, _SECOND, _MR]

    @staticmethod
    def test_a_short_page_is_the_last(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        trial.shell.replies(when=_DISCUSSIONS, stdout=_discussions(range(3)))

        assert drive(trial, lambda: _FORGE.threads(7, [])) == _opened(range(3))
        assert trial.shell.commands == [_USER, _DISCUSSIONS, _MR]

    @staticmethod
    def test_discussions_that_will_not_parse(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        trial.shell.replies(when=_DISCUSSIONS, stdout='[{"notes": []}]')

        with pytest.raises(ForgeError, match="discussions this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    # By id rather than username: an author with no id is nobody's.
    @staticmethod
    def test_a_note_by_whoever_glab_is_logged_in_as_is_yours(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        notes = [
            {"id": 101, "author": {"id": 1}, "resolvable": True},
            {"id": 102, "author": {"id": 2}},
            {"id": 103},
        ]
        trial.shell.replies(
            when=_DISCUSSIONS, stdout=json.dumps([{"id": "d1", "notes": notes}])
        )
        trial.shell.replies(when=_MEMBERS, stdout="[]")

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert [comment.mine for comment in thread.comments] == [True, False, False]

    # GitLab says of nobody on a note that they can push, so the members are
    # listed: Developer and above can.
    @staticmethod
    def test_a_note_by_a_developer_is_a_collaborator_s(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        notes = [
            {"id": 101, "author": {"id": 2, "username": "dev"}, "resolvable": True},
            {"id": 102, "author": {"id": 3, "username": "reporter"}},
            {"id": 103, "author": {"id": 4, "username": "stranger"}},
        ]
        trial.shell.replies(
            when=_DISCUSSIONS, stdout=json.dumps([{"id": "d1", "notes": notes}])
        )
        members = [{"id": 2, "access_level": 30}, {"id": 3, "access_level": 20}]
        trial.shell.replies(when=_MEMBERS, stdout=json.dumps(members))

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert [one.collaborator for one in thread.comments] == [True, False, False]

    # What glab will not vouch for is not vouched for here.
    @staticmethod
    def test_members_glab_will_not_list_vouch_for_nobody(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        notes = [{"id": 101, "author": {"id": 2}, "resolvable": True}]
        trial.shell.replies(
            when=_DISCUSSIONS, stdout=json.dumps([{"id": "d1", "notes": notes}])
        )
        trial.shell.replies(when=_MEMBERS, exit_code=1, stderr="403")

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert not thread.comments[0].collaborator

    @staticmethod
    def test_threads_only_you_and_a_bot_wrote_on_cost_no_listing(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        notes = [
            {"id": 101, "author": {"id": 1, "username": "me"}, "resolvable": True},
            {"id": 102, "author": {"id": 5, "username": "alice"}},
        ]
        trial.shell.replies(
            when=_DISCUSSIONS, stdout=json.dumps([{"id": "d1", "notes": notes}])
        )

        drive(trial, lambda: _FORGE.threads(7, ["alice"]))

        assert _MEMBERS not in trial.shell.commands

    @staticmethod
    def test_a_user_with_no_id_stops_the_link(trial: Trial) -> None:
        trial.shell.replies(when=_USER, stdout="{}")

        with pytest.raises(ForgeError, match="a user this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    @staticmethod
    def test_a_reply_is_a_note_on_the_discussion(trial: Trial) -> None:
        trial.shell.replies(when="glab api *")

        drive(trial, lambda: _FORGE.reply(7, _THREAD, "done"))

        assert trial.shell.commands == [
            (
                "glab api projects/:id/merge_requests/7/discussions/d1/notes"
                " -X POST -f body=done"
            )
        ]

    @staticmethod
    def test_a_reply_escapes_quick_actions(trial: Trial) -> None:
        trial.shell.replies(when="glab api *")

        drive(trial, lambda: _FORGE.reply(7, _THREAD, _COMMANDING))

        assert trial.shell.commands[-1].endswith(f"-f body={_ESCAPED}")

    # An item the review could not anchor went up as a plain note, which no
    # discussion can resolve. GitLab links a note by the merge request's URL.
    @staticmethod
    def test_a_plain_review_note_of_yours_is_an_open_thread(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        trial.shell.replies(when=_DISCUSSIONS, stdout=_notes(_note(12, _ITEM)))

        assert drive(trial, lambda: _FORGE.threads(7, [])) == [_PLAIN]

    @staticmethod
    def test_a_plain_review_note_your_note_settles_is_settled(trial: Trial) -> None:
        _logged_in(trial)
        _located(trial)
        reply = _note(13, f"fixed\n\n{settles(_NOTE)}")
        trial.shell.replies(when=_DISCUSSIONS, stdout=_notes(_note(12, _ITEM), reply))

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert thread.resolved

    @staticmethod
    def test_resolving_is_a_put(trial: Trial) -> None:
        trial.shell.replies(when="glab api *")

        drive(trial, lambda: _FORGE.resolve(7, _THREAD))

        assert trial.shell.commands == [
            (
                "glab api projects/:id/merge_requests/7/discussions/d1 -X PUT"
                " -F resolved=true"
            )
        ]


class TestBoard:
    @staticmethod
    def test_statuses_become_checks(trial: Trial) -> None:
        answer = [
            {"id": 5, "name": "test", "status": "success"},
            {"id": 6, "name": "checks", "status": "failed"},
            {"id": 7, "name": "lint", "status": "canceled"},
            {
                "id": 8,
                "name": "codecov/patch",
                "status": "running",
                "description": "96% hit",
            },
        ]
        trial.shell.replies(when=_STATUSES, stdout=json.dumps(answer))

        assert drive(trial, lambda: _FORGE.board("feature")) == Board(
            checks=[
                Check(name="test", passed=True, id=5),
                Check(name="checks", passed=False, id=6),
                Check(name="lint", passed=False, id=7),
                Check(name="codecov/patch", title="96% hit", id=8),
            ]
        )

    @staticmethod
    def test_a_full_page_asks_for_the_next(trial: Trial) -> None:
        full = [
            {"id": index, "name": f"job{index}", "status": "success"}
            for index in range(100)
        ]
        trial.shell.replies(when=_STATUSES, stdout=json.dumps(full))
        trial.shell.replies(
            when=_STATUSES_SECOND,
            stdout='[{"id": 100, "name": "lint", "status": "failed"}]',
        )

        assert drive(trial, lambda: _FORGE.board("feature")) == Board(
            checks=[
                *(
                    Check(name=f"job{index}", passed=True, id=index)
                    for index in range(100)
                ),
                Check(name="lint", passed=False, id=100),
            ]
        )

    @staticmethod
    def test_statuses_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=_STATUSES, stdout='[{"name": 1}]')

        with pytest.raises(ForgeError, match="statuses this could not read"):
            drive(trial, lambda: _FORGE.board("feature"))


_JOB = Check(name="test 1/2", passed=False, id=42)
_RUNS = (
    "glab api 'projects/:id/repository/commits/feature/statuses"
    "?name=test%201%2F2&all=true&per_page=100'"
)
_RETRY = "glab api projects/:id/jobs/42/retry -X POST"

_TWICE = 2


def _runs(count: int) -> str:
    return json.dumps([{"id": 42, "name": "test 1/2", "status": "failed"}] * count)


class TestRuns:
    @staticmethod
    def test_every_status_of_the_job_is_counted(trial: Trial) -> None:
        trial.shell.replies(when=_RUNS, stdout=_runs(_TWICE))

        assert drive(trial, lambda: _FORGE.runs("feature", _JOB)) == _TWICE


class TestRerun:
    @staticmethod
    def test_the_job_is_retried(trial: Trial) -> None:
        trial.shell.replies(when=_RETRY)

        drive(trial, lambda: _FORGE.rerun(_JOB))

        assert trial.shell.commands == [_RETRY]

    @staticmethod
    def test_a_retry_glab_refuses(trial: Trial) -> None:
        trial.shell.replies(when=_RETRY, exit_code=1, stderr="403")

        with pytest.raises(ForgeError, match=r"could not retry test 1/2: 403"):
            drive(trial, lambda: _FORGE.rerun(_JOB))


class TestLog:
    @staticmethod
    def test_the_trace_is_read(trial: Trial) -> None:
        trial.shell.replies(when="glab api projects/:id/jobs/42/trace", stdout="E501")

        assert drive(trial, lambda: _FORGE.log(_JOB)) == "E501"

    @staticmethod
    def test_a_trace_glab_would_not_give(trial: Trial) -> None:
        trial.shell.replies(
            when="glab api projects/:id/jobs/42/trace", exit_code=1, stderr="gone"
        )

        with pytest.raises(ForgeError, match=r"could not read the log.*gone"):
            drive(trial, lambda: _FORGE.log(_JOB))


class TestComment:
    @staticmethod
    def test_an_anchored_item_is_a_positioned_discussion(trial: Trial) -> None:
        refs = {"diff_refs": {"base_sha": "b", "head_sha": "h", "start_sha": "s"}}
        trial.shell.replies(when=_MR, stdout=json.dumps(refs))
        trial.shell.replies(when="glab api projects/:id/merge_requests/7/discussions*")

        assert drive(trial, lambda: _FORGE.comment(7, _ANCHORED)) == Posted(count=1)
        assert trial.shell.commands[-1] == (
            "glab api projects/:id/merge_requests/7/discussions -X POST -f body=hm"
            " -f 'position[position_type]=text' -f 'position[base_sha]=b'"
            " -f 'position[head_sha]=h' -f 'position[start_sha]=s'"
            " -f position[new_path]=src/thing.py -f position[old_path]=src/thing.py"
            " -F 'position[new_line]=12'"
        )

    @staticmethod
    def test_a_refused_position_falls_back_to_a_note(trial: Trial) -> None:
        refs = {"diff_refs": {"base_sha": "b", "head_sha": "h", "start_sha": "s"}}
        trial.shell.replies(when=_MR, stdout=json.dumps(refs))
        trial.shell.replies(
            when="glab api projects/:id/merge_requests/7/discussions*",
            exit_code=1,
            stderr="400",
        )
        trial.shell.replies(when="glab mr note 7*")

        drive(trial, lambda: _FORGE.comment(7, _ANCHORED))

        assert trial.shell.commands[-1] == "glab mr note 7 -m hm"

    @staticmethod
    def test_a_general_item_is_a_note(trial: Trial) -> None:
        trial.shell.replies(when="glab mr note 7*")
        general = [Finding(path="", body="hm")]

        assert drive(trial, lambda: _FORGE.comment(7, general)) == Posted(count=1)
        assert trial.shell.commands == ["glab mr note 7 -m hm"]

    @staticmethod
    def test_an_item_escapes_quick_actions_on_a_line_or_off_one(trial: Trial) -> None:
        refs = {"diff_refs": {"base_sha": "b", "head_sha": "h", "start_sha": "s"}}
        trial.shell.replies(when=_MR, stdout=json.dumps(refs))
        trial.shell.replies(when="glab api projects/:id/merge_requests/7/discussions*")
        trial.shell.replies(when="glab mr note 7*")
        items = [
            Finding(path="src/thing.py", line=12, body=_COMMANDING),
            Finding(path="", body=_COMMANDING),
        ]

        drive(trial, lambda: _FORGE.comment(7, items))

        _, anchored, general = trial.shell.commands
        assert f"-f body={_ESCAPED} " in anchored
        assert general == f"glab mr note 7 -m {_ESCAPED}"

    # The refs are the same for every item, so they are read once.
    @staticmethod
    def test_a_whole_review_costs_one_refs_read(trial: Trial) -> None:
        refs = {"diff_refs": {"base_sha": "b", "head_sha": "h", "start_sha": "s"}}
        trial.shell.replies(when=_MR, stdout=json.dumps(refs))
        trial.shell.replies(
            when="glab api projects/:id/merge_requests/7/discussions*", always=True
        )

        assert drive(trial, lambda: _FORGE.comment(7, _SEVERAL)) == Posted(count=2)
        refs_read, first, second = trial.shell.commands
        assert refs_read == _MR
        assert first.endswith("-F 'position[new_line]=12'")
        assert second.endswith("-F 'position[new_line]=3'")

    # Nothing raises: what is already up cannot be taken down, so how far it
    # got is the answer and the caller decides about the rest.
    @staticmethod
    def test_an_item_glab_refuses_stops_the_posting_and_says_how_far(
        trial: Trial,
    ) -> None:
        refs = {"diff_refs": {"base_sha": "b", "head_sha": "h", "start_sha": "s"}}
        trial.shell.replies(when=_MR, stdout=json.dumps(refs))
        trial.shell.replies(
            when="glab api projects/:id/merge_requests/7/discussions*",
            exit_code=1,
            stderr="400",
            always=True,
        )
        trial.shell.replies(when="glab mr note 7 -m one")
        trial.shell.replies(when="glab mr note 7 -m two", exit_code=1, stderr="403")

        assert drive(trial, lambda: _FORGE.comment(7, _SEVERAL)) == Posted(
            count=1, stopped="could not comment on !7: 403"
        )

    # The anchor is what the refs buy, and losing it is not losing the item.
    @staticmethod
    def test_a_merge_request_that_will_not_parse_costs_the_anchor_only(
        trial: Trial,
    ) -> None:
        trial.shell.replies(when=_MR, stdout="{}")
        trial.shell.replies(when="glab mr note 7*")

        assert drive(trial, lambda: _FORGE.comment(7, _ANCHORED)) == Posted(count=1)
        assert trial.shell.commands[-1] == "glab mr note 7 -m hm"


_PROJECT = "glab api projects/:id"
_LINKS = "glab api projects/:id/issues/7/links"
_LISTED = "glab api 'projects/:id/issues/7/links?per_page=100'"


_NOTES = "glab api 'projects/:id/merge_requests/7/notes?per_page=100&page=1'"
_POSTED = "glab mr note 7 -m '<!-- m -->\n\nhi'"


def _noted(trial: Trial, *notes: dict[str, object]) -> None:
    _logged_in(trial)
    trial.shell.replies(when=_NOTES, stdout=json.dumps(notes))


class TestNote:
    @staticmethod
    def test_with_none_marked_the_body_is_posted_under_the_marker(trial: Trial) -> None:
        _noted(trial, {"id": 5, "body": "lgtm", "author": {"id": 1}})
        trial.shell.replies(when="glab mr note 7*")

        drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

        assert trial.shell.commands == [_USER, _NOTES, _POSTED]

    # GitLab runs a line opening on `/close` as a quick action; an escaped
    # slash renders the same and runs nothing.
    @staticmethod
    def test_a_line_that_would_be_a_quick_action_is_escaped(trial: Trial) -> None:
        _noted(trial)
        trial.shell.replies(when="glab mr note 7*")

        drive(trial, lambda: _FORGE.note(7, _COMMANDING, marker="<!-- m -->"))

        assert trial.shell.commands == [
            _USER,
            _NOTES,
            "glab mr note 7 -m '<!-- m -->\n\nfine\n\\/close\nsee /usr'",
        ]

    @staticmethod
    def test_an_edit_escapes_quick_actions_too(trial: Trial) -> None:
        _noted(trial, {"id": 6, "body": "<!-- m -->\n\nold", "author": {"id": 1}})
        trial.shell.replies(when="glab api projects/:id/merge_requests/7/notes/6*")

        drive(trial, lambda: _FORGE.note(7, _COMMANDING, marker="<!-- m -->"))

        assert trial.shell.commands[-1].endswith(
            "-f body='<!-- m -->\n\nfine\n\\/close\nsee /usr'"
        )

    @staticmethod
    def test_the_first_marked_note_of_yours_is_edited_in_place(trial: Trial) -> None:
        _noted(
            trial,
            {"id": 5, "body": "lgtm", "author": {"id": 1}},
            {"id": 6, "body": "<!-- m -->\n\nold", "author": {"id": 1}},
            {"id": 7, "body": "<!-- m -->\n\nolder", "author": {"id": 1}},
        )
        trial.shell.replies(when="glab api projects/:id/merge_requests/7/notes/6*")

        drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

        assert trial.shell.commands[-1] == (
            "glab api projects/:id/merge_requests/7/notes/6 -X PUT"
            " -f body='<!-- m -->\n\nhi'"
        )

    # Anyone can type the marker; editing their note would overwrite it.
    @staticmethod
    def test_a_marked_note_someone_else_wrote_is_left_alone(trial: Trial) -> None:
        _noted(
            trial,
            {"id": 6, "body": "<!-- m -->\n\nplanted", "author": {"id": 2}},
            {"id": 7, "body": "<!-- m -->\n\nnobody's"},
        )
        trial.shell.replies(when="glab mr note 7*")

        drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

        assert trial.shell.commands == [_USER, _NOTES, _POSTED]

    # A note on a line, or in a thread, is a review thread, not the comment.
    @staticmethod
    def test_a_marked_note_in_a_review_thread_is_left_alone(trial: Trial) -> None:
        _noted(
            trial,
            {
                "id": 6,
                "body": "<!-- m -->\n\non a line",
                "author": {"id": 1},
                "position": {"new_path": "a.py", "new_line": 3},
            },
            {
                "id": 7,
                "body": "<!-- m -->\n\nin a thread",
                "author": {"id": 1},
                "resolvable": True,
            },
        )
        trial.shell.replies(when="glab mr note 7*")

        drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

        assert trial.shell.commands == [_USER, _NOTES, _POSTED]

    @staticmethod
    def test_notes_that_will_not_parse(trial: Trial) -> None:
        _logged_in(trial)
        trial.shell.replies(when=_NOTES, stdout="nope")

        with pytest.raises(ForgeError, match="glab returned notes"):
            drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))


class TestIssue:
    @staticmethod
    def test_the_number_and_the_url_are_read_off_the_answer(trial: Trial) -> None:
        trial.shell.replies(
            when="glab api projects/:id/issues -X POST*",
            stdout='{"iid": 9, "web_url": "https://gitlab.example/o/r/-/issues/9"}',
        )

        assert drive(trial, lambda: _FORGE.issue("a title", "a body")) == Opened(
            number=9, url="https://gitlab.example/o/r/-/issues/9"
        )
        assert trial.shell.commands == [
            (
                "glab api projects/:id/issues -X POST -f title='a title'"
                " -f description='a body'"
            )
        ]

    # A description runs quick actions on creation, as a note does.
    @staticmethod
    def test_a_description_escapes_quick_actions(trial: Trial) -> None:
        trial.shell.replies(
            when="glab api projects/:id/issues -X POST*",
            stdout='{"iid": 9, "web_url": "https://gitlab.example/o/r/-/issues/9"}',
        )

        drive(trial, lambda: _FORGE.issue("a title", _COMMANDING))

        assert trial.shell.commands[-1].endswith(f"-f description={_ESCAPED}")

    @staticmethod
    def test_an_answer_without_a_url(trial: Trial) -> None:
        trial.shell.replies(when="glab api projects/:id/issues -X POST*", stdout="{}")

        with pytest.raises(ForgeError, match="issue this could not read"):
            drive(trial, lambda: _FORGE.issue("a title", "a body"))


class TestOpenPull:
    # The description is escaped as an issue's is: it runs quick actions too.
    @staticmethod
    def test_the_number_and_the_url_are_read_off_the_answer(trial: Trial) -> None:
        url = "https://gitlab.example/o/r/-/merge_requests/9"
        trial.shell.replies(
            when="glab api projects/:id/merge_requests -X POST*",
            stdout=json.dumps({"iid": 9, "web_url": url}),
        )

        assert drive(
            trial,
            lambda: _FORGE.open_pull(
                "fix/it", "main", title="a title", body=_COMMANDING
            ),
        ) == Opened(number=9, url=url)
        assert trial.shell.commands == [
            (
                "glab api projects/:id/merge_requests -X POST -f source_branch=fix/it"
                f" -f target_branch=main -f title='a title' -f description={_ESCAPED}"
            )
        ]


class TestLabelIssue:
    @staticmethod
    def test_what_goes_on_and_what_comes_off_in_one_call(trial: Trial) -> None:
        trial.shell.replies(when="glab issue update*")

        drive(trial, lambda: _FORGE.label_issue(7, add=["bug"], remove=["epic"]))

        assert trial.shell.commands == [
            "glab issue update 7 --label bug --unlabel epic"
        ]

    @staticmethod
    def test_nothing_to_change_is_no_call(trial: Trial) -> None:
        drive(trial, lambda: _FORGE.label_issue(7))

        assert not trial.shell.commands


class TestLinks:
    @staticmethod
    def test_a_sub_issue_is_a_relation_with_the_project_spelled_out(
        trial: Trial,
    ) -> None:
        trial.shell.replies(when=_PROJECT, stdout='{"id": 42}')
        trial.shell.replies(when=f"{_LINKS} -X POST*")

        drive(trial, lambda: _FORGE.attach(7, 9))

        assert trial.shell.commands == [
            _PROJECT,
            (
                f"{_LINKS} -X POST -F target_project_id=42 -F target_issue_iid=9"
                " -f link_type=relates_to"
            ),
        ]

    @staticmethod
    def test_blocked_by_is_the_same_endpoint_with_its_own_link_type(
        trial: Trial,
    ) -> None:
        trial.shell.replies(when=_PROJECT, stdout='{"id": 42}')
        trial.shell.replies(when=f"{_LINKS} -X POST*")

        drive(trial, lambda: _FORGE.blocks(7, 9))

        assert trial.shell.commands[-1] == (
            f"{_LINKS} -X POST -F target_project_id=42 -F target_issue_iid=9"
            " -f link_type=is_blocked_by"
        )

    # The API refuses a link it already holds, so one that is there is left
    # alone, and a cast run again is not refused on it.
    @staticmethod
    def test_a_link_already_there_is_left_alone(trial: Trial) -> None:
        trial.shell.replies(when=_PROJECT, stdout='{"id": 42}')
        trial.shell.replies(when=f"{_LINKS} -X POST*", exit_code=1, stderr="409")
        trial.shell.replies(
            when=_LISTED,
            stdout='[{"project_id": 42, "iid": 9, "link_type": "is_blocked_by"}]',
        )

        drive(trial, lambda: _FORGE.blocks(7, 9))

        assert trial.shell.commands[-1] == _LISTED

    # Related to #9 already, or blocked by a #9 of another project: neither is
    # the link asked for, so the refusal stands.
    @staticmethod
    @pytest.mark.parametrize(
        "held",
        [
            '[{"project_id": 42, "iid": 9, "link_type": "relates_to"}]',
            '[{"project_id": 41, "iid": 9, "link_type": "is_blocked_by"}]',
        ],
    )
    def test_a_refused_link_that_is_not_there_stops_the_link(
        trial: Trial, held: str
    ) -> None:
        trial.shell.replies(when=_PROJECT, stdout='{"id": 42}')
        trial.shell.replies(when=f"{_LINKS} -X POST*", exit_code=1, stderr="Forbidden")
        trial.shell.replies(when=_LISTED, stdout=held)

        with pytest.raises(ForgeError, match="blocked by #9: Forbidden"):
            drive(trial, lambda: _FORGE.blocks(7, 9))

    @staticmethod
    def test_links_it_cannot_read_stop_the_link(trial: Trial) -> None:
        trial.shell.replies(when=_PROJECT, stdout='{"id": 42}')
        trial.shell.replies(when=f"{_LINKS} -X POST*", exit_code=1, stderr="409")
        trial.shell.replies(when=_LISTED, stdout="{}")

        with pytest.raises(ForgeError, match="links this could not read"):
            drive(trial, lambda: _FORGE.attach(7, 9))

    @staticmethod
    def test_a_project_that_will_not_say_its_id_stops_the_link(trial: Trial) -> None:
        trial.shell.replies(when=_PROJECT, stdout="{}")

        with pytest.raises(ForgeError, match="project this could not read"):
            drive(trial, lambda: _FORGE.attach(7, 9))


_AUTHORED = (
    "glab api 'projects/:id/issues?state=opened&scope=created_by_me&per_page=100'"
)
_ASSIGNED = (
    "glab api 'projects/:id/issues?state=opened&scope=assigned_to_me&per_page=100'"
)


def _listed(iid: int, **extra: object) -> dict[str, object]:
    return {
        "iid": iid,
        "title": f"issue {iid}",
        "web_url": f"https://gitlab.example/o/r/-/issues/{iid}",
        "description": None,
        "labels": [],
        **extra,
    }


class TestIssues:
    @staticmethod
    def test_created_and_assigned_apart(trial: Trial) -> None:
        nine = _listed(9, description="why", labels=["S"])
        trial.shell.replies(when=_AUTHORED, stdout=json.dumps([nine]))
        trial.shell.replies(when=_ASSIGNED, stdout=json.dumps([nine, _listed(2)]))
        read = Issue(
            number=9,
            title="issue 9",
            url="https://gitlab.example/o/r/-/issues/9",
            body="why",
            labels=["S"],
        )

        assert drive(trial, lambda: _FORGE.issues([])) == Issues(
            authored=[read],
            assigned=[
                read,
                Issue(
                    number=2,
                    title="issue 2",
                    url="https://gitlab.example/o/r/-/issues/2",
                ),
            ],
        )
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED]

    @staticmethod
    def test_an_issue_a_developer_opened_is_a_collaborator_s(trial: Trial) -> None:
        theirs = _listed(2, author={"id": 2, "username": "dev"})
        other = _listed(3, author={"id": 4, "username": "stranger"})
        trial.shell.replies(when=_AUTHORED, stdout="[]")
        trial.shell.replies(when=_ASSIGNED, stdout=json.dumps([theirs, other]))
        trial.shell.replies(
            when=_MEMBERS, stdout=json.dumps([{"id": 2, "access_level": 40}])
        )

        assigned = drive(trial, lambda: _FORGE.issues([])).assigned

        assert [one.author for one in assigned] == ["dev", "stranger"]
        assert [one.collaborator for one in assigned] == [True, False]

    # A login the project names is an app's, and the members are not listed
    # for it.
    @staticmethod
    def test_a_login_the_project_names_is_an_app(trial: Trial) -> None:
        trial.shell.replies(when=_AUTHORED, stdout="[]")
        trial.shell.replies(
            when=_ASSIGNED,
            stdout=json.dumps([_listed(2, author={"id": 2, "username": "dev"})]),
        )

        [issue] = drive(trial, lambda: _FORGE.issues(["dev"])).assigned

        assert issue.bot
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED]

    # A full page may be a short page, as it is for the board.
    @staticmethod
    @pytest.mark.parametrize(
        ("full", "empty"), [(_AUTHORED, _ASSIGNED), (_ASSIGNED, _AUTHORED)]
    )
    def test_a_full_page_says_the_listing_was_cut_short(
        trial: Trial, full: str, empty: str
    ) -> None:
        trial.shell.replies(
            when=full, stdout=json.dumps([_listed(iid) for iid in range(1, 101)])
        )
        trial.shell.replies(when=empty, stdout="[]")

        assert drive(trial, lambda: _FORGE.issues([])).truncated

    @staticmethod
    def test_a_listing_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=_AUTHORED, stdout="[{}]")

        with pytest.raises(ForgeError, match="issues this could not read"):
            drive(trial, lambda: _FORGE.issues([]))
