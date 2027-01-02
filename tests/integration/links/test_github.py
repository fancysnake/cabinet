"""What is said to gh, and what is made of the answer."""

import json
import shlex

import pytest
from vekna.trial import Trial

from cabinet.links.forge.github import GithubForge
from cabinet.pacts.forge import ForgeError
from cabinet.pacts.issues import Issue, Issues, Opened
from cabinet.pacts.pulls import Board, Check, PullRequest
from cabinet.pacts.threads import ITEM, Comment, Finding, Posted, Thread, settles
from tests.conftest import (
    LIST,
    PERMISSION,
    VIEW,
    comment,
    drive,
    node,
    page,
    strangers,
    threads_page,
)

_FORGE = GithubForge()

_BOARD = (
    "gh api 'repos/{owner}/{repo}/commits/feature/check-runs?per_page=100'"
    " --paginate --slurp"
)
_THREAD = Thread(
    id="PRRT_1",
    resolved=False,
    path="src/thing.py",
    line=12,
    comments=[Comment(id="101", author="reviewer", body="guard this")],
)
_GRAPHQL = "slug=*gh api graphql*"
_USER = "gh api user*"
_REMARKED = "gh api repos/{owner}/{repo}/issues/7/comments --paginate --jq *{ref:*"
_REPO = ' -f repo="${slug#*/}"'
_ANCHORED = [Finding(path="src/thing.py", line=12, body="hm")]
# Two anchored items in one review, which is what the head commit is read
# once for.
_SEVERAL = [
    Finding(path="src/thing.py", line=12, body="one"),
    Finding(path="src/other.py", line=3, body="two"),
]


_ITEM_URL = "https://github.com/o/r/pull/7#issuecomment-12"
_ITEM = f"## Review\n\nthe docs are stale\n\n{ITEM}"
_PLAIN = Thread(
    id=_ITEM_URL,
    resolved=False,
    plain=True,
    comments=[Comment(id=_ITEM_URL, author="me", body=_ITEM, mine=True)],
)


def _remark(url: str, body: str, *, mine: bool = True) -> dict[str, object]:
    return {"ref": url, "author": "me", "body": body, "mine": mine}


# What gh answers to the plain comments: one object a line.
def _remarks(trial: Trial, *rows: dict[str, object]) -> None:
    trial.shell.replies(when=_USER, stdout="me\n")
    said = "".join(f"{json.dumps(one)}\n" for one in rows)
    trial.shell.replies(when=_REMARKED, stdout=said)


def _comments_page(connection: dict[str, object]) -> str:
    return json.dumps({"data": {"node": {"comments": connection}}})


def _open(node_id: str, *numbers: int) -> Thread:
    comments = [Comment(id=str(one), author="reviewer", body="hm") for one in numbers]
    return Thread(id=node_id, resolved=False, comments=comments)


def _row(number: int, **extra: object) -> dict[str, object]:
    return {
        "number": number,
        "title": f"pr {number}",
        "headRefName": f"feature-{number}",
        "baseRefName": "main",
        "url": f"https://github.com/o/r/pull/{number}",
        "updatedAt": "2026-08-01T22:00:00Z",
        "labels": [],
        **extra,
    }


def _label(trial: Trial) -> None:
    drive(
        trial,
        lambda: _FORGE.label(7, add=["v:refresh:started"], remove=["v:refresh:done"]),
    )


class TestPulls:
    @staticmethod
    def test_the_listing_is_read_into_pull_requests(trial: Trial) -> None:
        trial.shell.replies(
            when=LIST, stdout=json.dumps([_row(7, labels=[{"name": "pr::wait"}])])
        )

        assert drive(trial, _FORGE.pulls).pulls == [
            PullRequest(
                number=7,
                title="pr 7",
                url="https://github.com/o/r/pull/7",
                branch="feature-7",
                base="main",
                updated_at="2026-08-01T22:00:00Z",
                labels=["pr::wait"],
            )
        ]
        assert trial.shell.commands == [LIST]

    @staticmethod
    def test_more_than_a_hundred_are_listed_whole(trial: Trial) -> None:
        trial.shell.replies(
            when=LIST, stdout=json.dumps([_row(number) for number in range(1, 151)])
        )

        listed = drive(trial, _FORGE.pulls)

        assert [pull.number for pull in listed.pulls] == list(range(1, 151))
        assert not listed.truncated

    # gh lists your pull requests through search, which stops at a thousand:
    # what is past it is never asked for.
    @staticmethod
    def test_a_listing_that_hit_the_limit_says_it_was_cut_short(trial: Trial) -> None:
        trial.shell.replies(
            when=LIST, stdout=json.dumps([_row(number) for number in range(1, 1001)])
        )

        assert drive(trial, _FORGE.pulls).truncated

    @staticmethod
    def test_a_gh_that_will_not_answer(trial: Trial) -> None:
        trial.shell.replies(when=LIST, exit_code=1, stderr="not logged in")

        with pytest.raises(ForgeError, match=r"could not list.*not logged in"):
            drive(trial, _FORGE.pulls)

    @staticmethod
    def test_a_listing_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=LIST, stdout="[{}]")

        with pytest.raises(ForgeError, match="unreadable"):
            drive(trial, _FORGE.pulls)


class TestPull:
    @staticmethod
    def test_an_open_pull_request_is_read_whoever_opened_it(trial: Trial) -> None:
        trial.shell.replies(when=VIEW, stdout=json.dumps(_row(7, state="OPEN")))

        assert drive(trial, lambda: _FORGE.pull(7)) == PullRequest(
            number=7,
            title="pr 7",
            url="https://github.com/o/r/pull/7",
            branch="feature-7",
            base="main",
            updated_at="2026-08-01T22:00:00Z",
        )
        assert trial.shell.commands == [VIEW]

    @staticmethod
    @pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
    def test_one_that_is_not_open_is_refused(trial: Trial, state: str) -> None:
        trial.shell.replies(when=VIEW, stdout=json.dumps(_row(7, state=state)))

        with pytest.raises(ForgeError, match=f"#7 is not open: {state.lower()}"):
            drive(trial, lambda: _FORGE.pull(7))

    @staticmethod
    def test_one_the_forge_does_not_have(trial: Trial) -> None:
        trial.shell.replies(when=VIEW, exit_code=1, stderr="no pull requests found")

        with pytest.raises(
            ForgeError, match=r"could not read pull request #7.*no pull"
        ):
            drive(trial, lambda: _FORGE.pull(7))

    @staticmethod
    def test_an_answer_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=VIEW, stdout="{}")

        with pytest.raises(ForgeError, match="a pull request this could not read"):
            drive(trial, lambda: _FORGE.pull(7))


class TestLabels:
    @staticmethod
    def test_names_only(trial: Trial) -> None:
        trial.shell.replies(
            when="gh pr view 7 --json labels",
            stdout='{"labels": [{"name": "bug"}, {"name": "pr::thermo"}]}',
        )

        assert drive(trial, lambda: _FORGE.labels(7)) == ["bug", "pr::thermo"]

    @staticmethod
    def test_labels_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when="gh pr view 7 --json labels", stdout='{"labels": 1}')

        with pytest.raises(ForgeError, match="labels this could not read"):
            drive(trial, lambda: _FORGE.labels(7))

    @staticmethod
    def test_both_halves_go_in_one_call(trial: Trial) -> None:
        trial.shell.replies(when="gh pr edit 7*")

        _label(trial)

        assert trial.shell.commands == [
            "gh pr edit 7 --add-label v:refresh:started --remove-label v:refresh:done"
        ]

    @staticmethod
    def test_nothing_to_change_is_no_call(trial: Trial) -> None:
        drive(trial, lambda: _FORGE.label(7))

        assert not trial.shell.commands

    @staticmethod
    def test_a_label_gh_refuses(trial: Trial) -> None:
        trial.shell.replies(when="gh pr edit 7*", exit_code=1, stderr="no such label")

        with pytest.raises(ForgeError, match="could not label #7"):
            _label(trial)


class TestThreads:
    @staticmethod
    def test_graphql_nodes_become_threads(trial: Trial) -> None:
        guarded = page([comment(101, body="guard this")])
        held = node("PRRT_1", guarded, path="src/thing.py", line=12)
        settled = node("PRRT_2", page([]), resolved=True)
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page([held, settled])))
        _remarks(trial)
        strangers(trial)

        assert drive(trial, lambda: _FORGE.threads(7, [])) == [
            _THREAD,
            Thread(id="PRRT_2", resolved=True),
        ]
        assert trial.shell.commands[0].endswith(' -f repo="${slug#*/}" -F number=7')

    # The server says whose a comment is, so no login is compared here.
    @staticmethod
    def test_a_comment_gh_says_you_wrote_is_yours(trial: Trial) -> None:
        mine = page([comment(101, body="done", mine=True)])
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", mine)]))
        )
        _remarks(trial)

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert thread.comments[0].mine

    @staticmethod
    def test_a_comment_an_app_wrote_is_a_bots(trial: Trial) -> None:
        app = {"login": "coderabbitai", "__typename": "Bot"}
        written = page([comment(101) | {"author": app}, comment(102)])
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", written)]))
        )
        _remarks(trial)
        strangers(trial)

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert [one.bot for one in thread.comments] == [True, False]

    @staticmethod
    def test_a_comment_a_named_login_wrote_is_a_bots(trial: Trial) -> None:
        written = page([comment(101, author="alice"), comment(102)])
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", written)]))
        )
        _remarks(trial)
        strangers(trial)

        [thread] = drive(trial, lambda: _FORGE.threads(7, ["alice"]))

        assert [one.bot for one in thread.comments] == [True, False]

    @staticmethod
    def test_a_comment_gh_says_is_minimized_is_hidden(trial: Trial) -> None:
        written = page([comment(101) | {"isMinimized": True}, comment(102)])
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", written)]))
        )
        _remarks(trial)
        strangers(trial)

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert [one.hidden for one in thread.comments] == [True, False]

    @staticmethod
    def test_threads_past_the_first_page_are_asked_for(trial: Trial) -> None:
        first = page([node("PRRT_1", page([comment(101)]))], cursor="c1")
        second = page([node("PRRT_2", page([comment(102)]))])
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(first))
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(second))
        _remarks(trial)
        strangers(trial)

        assert drive(trial, lambda: _FORGE.threads(7, [])) == [
            _open("PRRT_1", 101),
            _open("PRRT_2", 102),
        ]
        assert trial.shell.commands[0].endswith(f"{_REPO} -F number=7")
        assert trial.shell.commands[1].endswith(f"{_REPO} -f after=c1 -F number=7")

    @staticmethod
    def test_a_full_last_page_is_the_last(trial: Trial) -> None:
        nodes = [node(f"PRRT_{one}", page([])) for one in range(100)]
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page(nodes)))
        _remarks(trial)

        assert drive(trial, lambda: _FORGE.threads(7, [])) == [
            _open(f"PRRT_{one}") for one in range(100)
        ]
        assert len([c for c in trial.shell.commands if "graphql" in c]) == 1

    @staticmethod
    def test_comments_past_the_first_page_are_asked_for(trial: Trial) -> None:
        held = page([node("PRRT_1", page([comment(101)], cursor="k1"))])
        rest = page([comment(102)], cursor="k2")
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(held))
        trial.shell.replies(when=_GRAPHQL, stdout=_comments_page(rest))
        trial.shell.replies(when=_GRAPHQL, stdout=_comments_page(page([])))
        _remarks(trial)
        strangers(trial)

        found = drive(trial, lambda: _FORGE.threads(7, []))

        assert found == [_open("PRRT_1", 101, 102)]
        assert trial.shell.commands[1].endswith(f"{_REPO} -f id=PRRT_1 -f after=k1")
        assert trial.shell.commands[2].endswith(f"{_REPO} -f id=PRRT_1 -f after=k2")

    # Without it a full page reads as the whole answer, which is the cut this
    # is here to refuse.
    @staticmethod
    def test_an_answer_that_does_not_say_if_there_is_more(trial: Trial) -> None:
        answer = threads_page({"nodes": []})
        trial.shell.replies(when=_GRAPHQL, stdout=answer)

        with pytest.raises(ForgeError, match="threads this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    @staticmethod
    def test_more_comments_on_a_thread_that_is_gone(trial: Trial) -> None:
        held = page([node("PRRT_1", page([], cursor="k1"))])
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(held))
        trial.shell.replies(when=_GRAPHQL, stdout='{"data": {"node": null}}')

        with pytest.raises(ForgeError, match="comments this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    @staticmethod
    def test_an_answer_that_will_not_parse(trial: Trial) -> None:
        nodes = {"reviewThreads": {"nodes": [{"id": "PRRT_1"}]}}
        answer = {"data": {"repository": {"pullRequest": nodes}}}
        trial.shell.replies(when="slug=*gh api graphql*", stdout=json.dumps(answer))

        with pytest.raises(ForgeError, match="threads this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    # gh exits 0 on this and the answer carries no GraphQL error, so the only
    # thing standing between it and a review posted over everything already
    # raised is that the threads have no default to fall back on.
    @staticmethod
    def test_an_answer_with_no_pull_request_in_it_is_not_no_threads(
        trial: Trial,
    ) -> None:
        answer = {"data": {"repository": {"pullRequest": None}}}
        trial.shell.replies(when="slug=*gh api graphql*", stdout=json.dumps(answer))

        with pytest.raises(ForgeError, match="threads this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    @staticmethod
    def test_a_reply_goes_under_the_first_comment(trial: Trial) -> None:
        trial.shell.replies(when="gh api repos/*")

        drive(trial, lambda: _FORGE.reply(7, _THREAD, "done"))

        assert trial.shell.commands == [
            "gh api repos/{owner}/{repo}/pulls/7/comments/101/replies -f body=done"
        ]

    @staticmethod
    def test_a_thread_without_comments_cannot_be_answered(trial: Trial) -> None:
        bare = Thread(id="PRRT_9", resolved=False)

        with pytest.raises(ForgeError, match="no comment to reply under"):
            drive(trial, lambda: _FORGE.reply(7, bare, "done"))

    @staticmethod
    def test_resolving_takes_the_node_id(trial: Trial) -> None:
        trial.shell.replies(when="slug=*gh api graphql*")

        drive(trial, lambda: _FORGE.resolve(7, _THREAD))

        assert trial.shell.commands[0].endswith(' -f repo="${slug#*/}" -f id=PRRT_1')

    # An item the review could not anchor has no thread to resolve, so it is
    # read off the pull request's own comments.
    @staticmethod
    def test_a_plain_review_item_of_yours_is_an_open_thread(trial: Trial) -> None:
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page([])))
        _remarks(trial, _remark(_ITEM_URL, _ITEM))

        assert drive(trial, lambda: _FORGE.threads(7, [])) == [_PLAIN]

    # Every page of them, as `note` reads them: the graphql answer holds the
    # last hundred only.
    @staticmethod
    def test_plain_comments_are_read_through_every_page_of_the_rest_api(
        trial: Trial,
    ) -> None:
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page([])))
        _remarks(trial)

        drive(trial, lambda: _FORGE.threads(7, []))

        assert "--paginate" in trial.shell.commands[-1]
        assert '.user.login == "me"' in trial.shell.commands[-1]

    @staticmethod
    def test_a_plain_comment_gh_says_is_minimized_is_hidden(trial: Trial) -> None:
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page([])))
        _remarks(trial, _remark(_ITEM_URL, _ITEM) | {"hidden": True})

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert thread.comments[0].hidden
        assert "hidden: (.minimized != null)" in trial.shell.commands[-1]

    @staticmethod
    def test_plain_comments_in_the_wrong_shape_are_said(trial: Trial) -> None:
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page([])))
        trial.shell.replies(when=_USER, stdout="me\n")
        trial.shell.replies(when=_REMARKED, stdout='{"ref": "u"}\n')

        with pytest.raises(ForgeError, match="comments this could not read"):
            drive(trial, lambda: _FORGE.threads(7, []))

    @staticmethod
    def test_a_plain_review_item_your_comment_settles_is_settled(trial: Trial) -> None:
        trial.shell.replies(when=_GRAPHQL, stdout=threads_page(page([])))
        reply = _remark(f"{_ITEM_URL}9", f"fixed\n\n{settles(_ITEM_URL)}")
        _remarks(trial, _remark(_ITEM_URL, _ITEM), reply)

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert thread.resolved


class TestThreadWriters:
    # What an author is to the repository is asked for, once however many
    # comments they wrote: the word GitHub puts on a comment says only that
    # they belong, at any permission.
    @staticmethod
    @pytest.mark.parametrize(
        ("permission", "writes"),
        [("admin\n", True), ("write\n", True), ("read\n", False), ("none\n", False)],
    )
    def test_a_comment_by_someone_who_can_write_is_a_collaborator_s(
        trial: Trial, permission: str, *, writes: bool
    ) -> None:
        written = page([comment(101), comment(102)])
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", written)]))
        )
        trial.shell.replies(when=PERMISSION, stdout=permission)
        _remarks(trial)

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert [one.collaborator for one in thread.comments] == [writes, writes]
        assert trial.shell.commands.count(_REVIEWER) == 1

    # What gh will not vouch for is not vouched for here.
    @staticmethod
    def test_a_permission_gh_will_not_give_is_no_collaborator(trial: Trial) -> None:
        written = page([comment(101)])
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", written)]))
        )
        trial.shell.replies(when=PERMISSION, exit_code=1, stderr="403")
        _remarks(trial)

        [thread] = drive(trial, lambda: _FORGE.threads(7, []))

        assert not thread.comments[0].collaborator

    # You, an app and a login the project names are known without a call.
    @staticmethod
    def test_the_comments_of_you_and_apps_cost_no_call(trial: Trial) -> None:
        app = {"login": "coderabbitai", "__typename": "Bot"}
        written = page(
            [
                comment(101, mine=True),
                comment(102) | {"author": app},
                comment(103, author="alice"),
            ]
        )
        trial.shell.replies(
            when=_GRAPHQL, stdout=threads_page(page([node("PRRT_1", written)]))
        )
        _remarks(trial)

        drive(trial, lambda: _FORGE.threads(7, ["alice"]))

        assert not any("permission" in command for command in trial.shell.commands)


class TestBoard:
    @staticmethod
    def test_check_runs_become_checks(trial: Trial) -> None:
        answer = {
            "total_count": 3,
            "check_runs": [
                {"id": 5, "name": "test", "conclusion": "success"},
                {
                    "id": 6,
                    "name": "checks",
                    "conclusion": "failure",
                    "output": {"title": None},
                },
                {
                    "id": 7,
                    "name": "codecov/patch",
                    "conclusion": None,
                    "output": {"title": "96.84% of diff hit"},
                },
            ],
        }
        trial.shell.replies(when=_BOARD, stdout=json.dumps([answer]))

        assert drive(trial, lambda: _FORGE.board("feature")) == Board(
            checks=[
                Check(name="test", passed=True, id=5),
                Check(name="checks", passed=False, id=6),
                Check(name="codecov/patch", title="96.84% of diff hit", id=7),
            ]
        )

    @staticmethod
    def test_every_page_is_on_the_board(trial: Trial) -> None:
        pages = [
            {"total_count": 2, "check_runs": [{"id": 5, "name": "test"}]},
            {"total_count": 2, "check_runs": [{"id": 6, "name": "lint"}]},
        ]
        trial.shell.replies(when=_BOARD, stdout=json.dumps(pages))

        assert drive(trial, lambda: _FORGE.board("feature")) == Board(
            checks=[Check(name="test", id=5), Check(name="lint", id=6)]
        )

    @staticmethod
    @pytest.mark.parametrize(
        "answer", ['[{"total_count": 1, "check_runs": 1}]', '[{"check_runs": []}]']
    )
    def test_a_board_that_will_not_parse(trial: Trial, answer: str) -> None:
        trial.shell.replies(when=_BOARD, stdout=answer)

        with pytest.raises(ForgeError, match="board this could not read"):
            drive(trial, lambda: _FORGE.board("feature"))

    @staticmethod
    def test_a_board_gh_would_not_give(trial: Trial) -> None:
        trial.shell.replies(when=_BOARD, exit_code=1, stderr="502")

        with pytest.raises(ForgeError, match=r"check board.*502"):
            drive(trial, lambda: _FORGE.board("feature"))


_JOB = Check(name="test (3.11)", passed=False, id=42)
_RUNS = (
    "gh api 'repos/{owner}/{repo}/commits/feature/check-runs"
    "?check_name=test%20%283.11%29&filter=all&per_page=1'"
)

_TWICE = 2


def _runs(count: int) -> str:
    return json.dumps({"total_count": count, "check_runs": []})


class TestRuns:
    @staticmethod
    def test_every_run_of_the_check_is_counted(trial: Trial) -> None:
        trial.shell.replies(when=_RUNS, stdout=_runs(_TWICE))

        assert drive(trial, lambda: _FORGE.runs("feature", _JOB)) == _TWICE

    @staticmethod
    @pytest.mark.parametrize(
        "answer", ['{"total_count": "many"}', '{"check_runs": []}']
    )
    def test_runs_that_will_not_parse(trial: Trial, answer: str) -> None:
        trial.shell.replies(when=_RUNS, stdout=answer)

        with pytest.raises(ForgeError, match="runs this could not read"):
            drive(trial, lambda: _FORGE.runs("feature", _JOB))


class TestRerun:
    @staticmethod
    def test_the_job_runs_again(trial: Trial) -> None:
        trial.shell.replies(when="gh run rerun --job 42")

        drive(trial, lambda: _FORGE.rerun(_JOB))

        assert trial.shell.commands == ["gh run rerun --job 42"]

    @staticmethod
    def test_a_rerun_gh_refuses(trial: Trial) -> None:
        trial.shell.replies(when="gh run rerun --job 42", exit_code=1, stderr="404")

        with pytest.raises(ForgeError, match=r"could not rerun test \(3.11\): 404"):
            drive(trial, lambda: _FORGE.rerun(_JOB))


class TestLog:
    @staticmethod
    def test_the_failed_steps_are_read(trial: Trial) -> None:
        trial.shell.replies(when="gh run view --job 42 --log-failed", stdout="E501\n")

        assert drive(trial, lambda: _FORGE.log(_JOB)) == "E501\n"

    @staticmethod
    def test_a_log_gh_would_not_give(trial: Trial) -> None:
        trial.shell.replies(
            when="gh run view --job 42 --log-failed", exit_code=1, stderr="expired"
        )

        with pytest.raises(ForgeError, match=r"could not read the log.*expired"):
            drive(trial, lambda: _FORGE.log(_JOB))


class TestComment:
    @staticmethod
    def test_an_anchored_item_is_posted_on_its_line(trial: Trial) -> None:
        trial.shell.replies(when="gh pr view 7 --json headRefOid*", stdout="abc123\n")
        trial.shell.replies(when="gh api repos/*")

        assert drive(trial, lambda: _FORGE.comment(7, _ANCHORED)) == Posted(count=1)
        assert trial.shell.commands == [
            "gh pr view 7 --json headRefOid -q .headRefOid",
            (
                "gh api repos/{owner}/{repo}/pulls/7/comments -f commit_id=abc123"
                " -f path=src/thing.py -F line=12 -f side=RIGHT -f body=hm"
            ),
        ]

    @staticmethod
    def test_a_refused_anchor_falls_back_to_a_plain_comment(trial: Trial) -> None:
        trial.shell.replies(when="gh pr view 7 --json headRefOid*", stdout="abc123\n")
        trial.shell.replies(when="gh api repos/*", exit_code=1, stderr="422")
        trial.shell.replies(when="gh pr comment 7*")

        drive(trial, lambda: _FORGE.comment(7, _ANCHORED))

        assert trial.shell.commands[-1] == "gh pr comment 7 --body hm"

    @staticmethod
    def test_a_general_item_is_a_plain_comment(trial: Trial) -> None:
        trial.shell.replies(when="gh pr comment 7*")
        general = [Finding(path="", body="hm")]

        assert drive(trial, lambda: _FORGE.comment(7, general)) == Posted(count=1)
        assert trial.shell.commands == ["gh pr comment 7 --body hm"]

    # The head commit is the same for every item, so it is asked for once.
    @staticmethod
    def test_a_whole_review_costs_one_head_read(trial: Trial) -> None:
        trial.shell.replies(when="gh pr view 7 --json headRefOid*", stdout="abc123\n")
        trial.shell.replies(when="gh api repos/*", always=True)

        assert drive(trial, lambda: _FORGE.comment(7, _SEVERAL)) == Posted(count=2)
        head, first, second = trial.shell.commands
        assert head == "gh pr view 7 --json headRefOid -q .headRefOid"
        assert first.endswith("-f body=one")
        assert second.endswith("-f body=two")

    # Nothing raises: what is already up cannot be taken down, so how far it
    # got is the answer and the caller decides about the rest.
    @staticmethod
    def test_an_item_gh_refuses_stops_the_posting_and_says_how_far(
        trial: Trial,
    ) -> None:
        trial.shell.replies(when="gh pr view 7 --json headRefOid*", stdout="abc123\n")
        trial.shell.replies(
            when="gh api repos/*", exit_code=1, stderr="422", always=True
        )
        trial.shell.replies(when="gh pr comment 7 --body one")
        trial.shell.replies(
            when="gh pr comment 7 --body two", exit_code=1, stderr="403"
        )

        assert drive(trial, lambda: _FORGE.comment(7, _SEVERAL)) == Posted(
            count=1, stopped="could not comment on #7: 403"
        )

    # The anchor is what a head read buys, and losing it is not losing the
    # item: every one of them goes up plainly instead.
    @staticmethod
    def test_a_head_gh_will_not_give_costs_the_anchor_only(trial: Trial) -> None:
        trial.shell.replies(
            when="gh pr view 7 --json headRefOid*", exit_code=1, stderr="404"
        )
        trial.shell.replies(when="gh pr comment 7*")

        assert drive(trial, lambda: _FORGE.comment(7, _ANCHORED)) == Posted(count=1)
        assert trial.shell.commands[-1] == "gh pr comment 7 --body hm"


_OPENED = '{"number": 9, "html_url": "https://github.com/o/r/issues/9"}'
_ID = "gh api repos/{owner}/{repo}/issues/9 --jq .id"
_SUBS = "gh api repos/{owner}/{repo}/issues/7/sub_issues --paginate --jq '.[].number'"
_BLOCKERS = (
    "gh api repos/{owner}/{repo}/issues/7/dependencies/blocked_by"
    " --paginate --jq '.[].number'"
)


_WHO = "gh api user --jq .login"
_COMMENTS = (
    "gh api repos/{owner}/{repo}/issues/7/comments --paginate --jq '.[]"
    ' | select(.user.login == "me" and (.body | contains("<!-- m -->"))) | .id\''
)
_NOTE = "<!-- m -->\n\nhi"


def _commented(trial: Trial, *, ids: str = "") -> None:
    trial.shell.replies(when=_WHO, stdout="me\n")
    trial.shell.replies(when=_COMMENTS, stdout=ids)


class TestNote:
    @staticmethod
    def test_with_none_marked_the_body_is_posted_under_the_marker(trial: Trial) -> None:
        _commented(trial)
        trial.shell.replies(when="gh pr comment 7*")

        drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

        assert trial.shell.commands == [
            _WHO,
            _COMMENTS,
            f"gh pr comment 7 --body {shlex.quote(_NOTE)}",
        ]

    # Only comments whoever gh is logged in as wrote are asked for: a marker
    # anyone else typed is no claim on their comment.
    @staticmethod
    def test_the_first_marked_comment_of_yours_is_edited_in_place(trial: Trial) -> None:
        _commented(trial, ids="11\n12\n")
        trial.shell.replies(when="gh api repos/{owner}/{repo}/issues/comments/11*")

        drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

        assert trial.shell.commands == [
            _WHO,
            _COMMENTS,
            (
                "gh api repos/{owner}/{repo}/issues/comments/11 -X PATCH"
                f" -f body={shlex.quote(_NOTE)}"
            ),
        ]

    @staticmethod
    def test_a_user_gh_will_not_name(trial: Trial) -> None:
        trial.shell.replies(when=_WHO, exit_code=1, stderr="401")

        with pytest.raises(ForgeError, match="gh could not say who you are"):
            drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))

    @staticmethod
    def test_comments_gh_would_not_list(trial: Trial) -> None:
        trial.shell.replies(when=_WHO, stdout="me\n")
        trial.shell.replies(when=_COMMENTS, exit_code=1, stderr="502")

        with pytest.raises(ForgeError, match="could not read the comments on #7"):
            drive(trial, lambda: _FORGE.note(7, "hi", marker="<!-- m -->"))


class TestIssue:
    @staticmethod
    def test_the_number_and_the_url_come_back(trial: Trial) -> None:
        trial.shell.replies(when="gh api repos*issues -X POST*", stdout=_OPENED)

        assert drive(trial, lambda: _FORGE.issue("a title", "a body")) == Opened(
            number=9, url="https://github.com/o/r/issues/9"
        )
        assert trial.shell.commands == [
            (
                "gh api repos/{owner}/{repo}/issues -X POST"
                f" -f title={shlex.quote('a title')}"
                f" -f body={shlex.quote('a body')}"
            )
        ]

    @staticmethod
    def test_an_answer_without_a_number_will_not_do(trial: Trial) -> None:
        trial.shell.replies(when="gh api repos*issues -X POST*", stdout="{}")

        with pytest.raises(ForgeError, match="issue this could not read"):
            drive(trial, lambda: _FORGE.issue("a title", "a body"))


class TestOpenPull:
    @staticmethod
    def test_the_number_and_the_url_come_back(trial: Trial) -> None:
        trial.shell.replies(when="gh api repos*pulls -X POST*", stdout=_OPENED)

        assert drive(
            trial,
            lambda: _FORGE.open_pull("fix/it", "main", title="a title", body="a body"),
        ) == Opened(number=9, url="https://github.com/o/r/issues/9")
        assert trial.shell.commands == [
            (
                "gh api repos/{owner}/{repo}/pulls -X POST"
                " -f head=fix/it -f base=main -f title='a title' -f body='a body'"
            )
        ]

    @staticmethod
    def test_an_answer_without_a_number_will_not_do(trial: Trial) -> None:
        trial.shell.replies(when="gh api repos*pulls -X POST*", stdout="{}")

        with pytest.raises(ForgeError, match="pull request this could not read"):
            drive(
                trial, lambda: _FORGE.open_pull("fix/it", "main", title="t", body="b")
            )


class TestLabelIssue:
    @staticmethod
    def test_what_goes_on_and_what_comes_off_in_one_call(trial: Trial) -> None:
        trial.shell.replies(when="gh issue edit*")

        drive(trial, lambda: _FORGE.label_issue(7, add=["bug"], remove=["epic"]))

        assert trial.shell.commands == [
            "gh issue edit 7 --add-label bug --remove-label epic"
        ]

    @staticmethod
    def test_nothing_to_change_is_no_call(trial: Trial) -> None:
        drive(trial, lambda: _FORGE.label_issue(7))

        assert not trial.shell.commands


class TestLinks:
    @staticmethod
    def test_a_sub_issue_is_attached_by_the_id_behind_its_number(trial: Trial) -> None:
        trial.shell.replies(when=_ID, stdout="1234\n")
        trial.shell.replies(when="gh api repos*sub_issues -X POST*")

        drive(trial, lambda: _FORGE.attach(7, 9))

        assert trial.shell.commands == [
            _ID,
            (
                "gh api repos/{owner}/{repo}/issues/7/sub_issues -X POST"
                " -F sub_issue_id=1234"
            ),
        ]

    @staticmethod
    def test_blocked_by_takes_the_blocker_s_id(trial: Trial) -> None:
        trial.shell.replies(when=_ID, stdout="1234\n")
        trial.shell.replies(when="gh api repos*blocked_by -X POST*")

        drive(trial, lambda: _FORGE.blocks(7, 9))

        assert trial.shell.commands == [
            _ID,
            (
                "gh api repos/{owner}/{repo}/issues/7/dependencies/blocked_by"
                " -X POST -F issue_id=1234"
            ),
        ]

    # The API refuses a link it already holds, so one that is there is left
    # alone, and a cast run again is not refused on it.
    @staticmethod
    def test_a_sub_issue_already_attached_is_left_alone(trial: Trial) -> None:
        trial.shell.replies(when=_ID, stdout="1234\n")
        trial.shell.replies(
            when="gh api repos*sub_issues -X POST*", exit_code=1, stderr="422"
        )
        trial.shell.replies(when=_SUBS, stdout="3\n9\n")

        drive(trial, lambda: _FORGE.attach(7, 9))

        assert trial.shell.commands[-1] == _SUBS

    @staticmethod
    def test_a_blocker_already_linked_is_left_alone(trial: Trial) -> None:
        trial.shell.replies(when=_ID, stdout="1234\n")
        trial.shell.replies(
            when="gh api repos*blocked_by -X POST*", exit_code=1, stderr="422"
        )
        trial.shell.replies(when=_BLOCKERS, stdout="9\n")

        drive(trial, lambda: _FORGE.blocks(7, 9))

        assert trial.shell.commands[-1] == _BLOCKERS

    # Refused and not there: what the forge said to the write is the error.
    @staticmethod
    def test_a_refused_link_that_is_not_there_stops_the_link(trial: Trial) -> None:
        trial.shell.replies(when=_ID, stdout="1234\n")
        trial.shell.replies(
            when="gh api repos*blocked_by -X POST*", exit_code=1, stderr="Forbidden"
        )
        trial.shell.replies(when=_BLOCKERS, stdout="3\n")

        with pytest.raises(ForgeError, match="blocked by #9: Forbidden"):
            drive(trial, lambda: _FORGE.blocks(7, 9))

    @staticmethod
    def test_links_that_cannot_be_listed_stop_the_link(trial: Trial) -> None:
        trial.shell.replies(when=_ID, stdout="1234\n")
        trial.shell.replies(
            when="gh api repos*blocked_by -X POST*", exit_code=1, stderr="Forbidden"
        )
        trial.shell.replies(when=_BLOCKERS, exit_code=1, stderr="Not Found")

        with pytest.raises(ForgeError, match="could not say #7 is blocked by #9"):
            drive(trial, lambda: _FORGE.blocks(7, 9))

    @staticmethod
    def test_a_number_with_no_id_behind_it_stops_the_link(trial: Trial) -> None:
        trial.shell.replies(when=_ID, exit_code=1, stderr="Not Found")

        with pytest.raises(ForgeError, match="could not read the id of #9"):
            drive(trial, lambda: _FORGE.attach(7, 9))


_AUTHORED = (
    "gh issue list --author @me --state open --limit 1000"
    " --json number,title,url,body,labels,author"
)
_ASSIGNED = (
    "gh issue list --assignee @me --state open --limit 1000"
    " --json number,title,url,body,labels,author"
)


_PERMISSION = (
    "gh api repos/{owner}/{repo}/collaborators/alice/permission --jq .permission"
)
_REVIEWER = _PERMISSION.replace("alice", "reviewer")


def _issue(number: int, **extra: object) -> dict[str, object]:
    return {
        "number": number,
        "title": f"issue {number}",
        "url": f"https://github.com/o/r/issues/{number}",
        "body": "",
        "labels": [],
        **extra,
    }


class TestIssues:
    @staticmethod
    def test_authored_and_assigned_apart(trial: Trial) -> None:
        trial.shell.replies(
            when=_AUTHORED,
            stdout=json.dumps([_issue(9, labels=[{"name": "bug"}]), _issue(4)]),
        )
        trial.shell.replies(when=_ASSIGNED, stdout=json.dumps([_issue(4)]))
        four = Issue(number=4, title="issue 4", url="https://github.com/o/r/issues/4")

        assert drive(trial, lambda: _FORGE.issues([])) == Issues(
            authored=[
                Issue(
                    number=9,
                    title="issue 9",
                    url="https://github.com/o/r/issues/9",
                    labels=["bug"],
                ),
                four,
            ],
            assigned=[four],
        )
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED]

    # A listed issue does not say what its author is to the repository, so
    # each author is asked about, once however many issues they opened.
    @staticmethod
    @pytest.mark.parametrize(
        ("permission", "writes"),
        [("admin\n", True), ("write\n", True), ("read\n", False), ("none\n", False)],
    )
    def test_someone_else_s_issue_is_asked_about_once(
        trial: Trial, permission: str, *, writes: bool
    ) -> None:
        alice = {"login": "alice"}
        trial.shell.replies(when=_AUTHORED, stdout="[]")
        trial.shell.replies(
            when=_ASSIGNED,
            stdout=json.dumps([_issue(4, author=alice), _issue(5, author=alice)]),
        )
        trial.shell.replies(when=_PERMISSION, stdout=permission)

        assigned = drive(trial, lambda: _FORGE.issues([])).assigned

        assert [one.author for one in assigned] == ["alice", "alice"]
        assert [one.collaborator for one in assigned] == [writes, writes]
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED, _PERMISSION]

    # What gh will not vouch for is not vouched for here.
    @staticmethod
    def test_a_permission_gh_will_not_give_is_no_collaborator(trial: Trial) -> None:
        trial.shell.replies(when=_AUTHORED, stdout="[]")
        trial.shell.replies(
            when=_ASSIGNED, stdout=json.dumps([_issue(4, author={"login": "alice"})])
        )
        trial.shell.replies(when=_PERMISSION, exit_code=1, stderr="403")

        [issue] = drive(trial, lambda: _FORGE.issues([])).assigned

        assert not issue.collaborator

    @staticmethod
    def test_your_own_issue_and_an_app_s_cost_no_call(trial: Trial) -> None:
        yours = _issue(4, author={"login": "me"})
        app = _issue(5, author={"login": "app/renovate", "is_bot": True})
        trial.shell.replies(when=_AUTHORED, stdout=json.dumps([yours]))
        trial.shell.replies(when=_ASSIGNED, stdout=json.dumps([yours, app]))

        assigned = drive(trial, lambda: _FORGE.issues([])).assigned

        assert [one.bot for one in assigned] == [False, True]
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED]

    # gh writes an author it has no account for as an app named nothing.
    @staticmethod
    def test_an_account_that_is_gone_is_no_app(trial: Trial) -> None:
        gone = _issue(4, author={"login": "app/", "is_bot": True})
        trial.shell.replies(when=_AUTHORED, stdout="[]")
        trial.shell.replies(when=_ASSIGNED, stdout=json.dumps([gone]))

        [issue] = drive(trial, lambda: _FORGE.issues([])).assigned

        assert not issue.bot
        assert not issue.collaborator
        assert not issue.known
        assert not issue.author
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED]

    # A login the project names is an app's, and costs no call.
    @staticmethod
    def test_a_login_the_project_names_is_an_app(trial: Trial) -> None:
        trial.shell.replies(when=_AUTHORED, stdout="[]")
        trial.shell.replies(
            when=_ASSIGNED, stdout=json.dumps([_issue(4, author={"login": "alice"})])
        )

        [issue] = drive(trial, lambda: _FORGE.issues(["alice"])).assigned

        assert issue.bot
        assert trial.shell.commands == [_AUTHORED, _ASSIGNED]

    # A listing as long as the limit is a listing with no end in sight, and
    # what is past it is never asked for.
    @staticmethod
    @pytest.mark.parametrize(
        ("full", "empty"), [(_AUTHORED, _ASSIGNED), (_ASSIGNED, _AUTHORED)]
    )
    def test_a_listing_that_hit_the_limit_says_it_was_cut_short(
        trial: Trial, full: str, empty: str
    ) -> None:
        rows = [_issue(number) for number in range(1, 1001)]
        trial.shell.replies(when=full, stdout=json.dumps(rows))
        trial.shell.replies(when=empty, stdout="[]")

        assert drive(trial, lambda: _FORGE.issues([])).truncated

    # A backlog a project really grows to: `answer` ends its task on a
    # listing cut short, so this one has to come back whole.
    @staticmethod
    def test_a_backlog_of_a_few_hundred_is_listed_whole(trial: Trial) -> None:
        rows = [_issue(number) for number in range(1, 204)]
        trial.shell.replies(when=_AUTHORED, stdout=json.dumps(rows))
        trial.shell.replies(when=_ASSIGNED, stdout="[]")

        assert not drive(trial, lambda: _FORGE.issues([])).truncated

    @staticmethod
    def test_a_listing_that_will_not_parse(trial: Trial) -> None:
        trial.shell.replies(when=_AUTHORED, stdout="[{}]")

        with pytest.raises(ForgeError, match="issues this could not read"):
            drive(trial, lambda: _FORGE.issues([]))
