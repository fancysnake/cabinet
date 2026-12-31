"""What is said to git, and what is made of the answer."""

import os
import subprocess
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from vekna.trial import Trial

from cabinet.links.scm.git import GitScm
from cabinet.links.tasks.mise import MiseTasks
from cabinet.pacts.project import Project
from cabinet.pacts.scm import ScmError
from cabinet.pacts.tasks import Ran
from tests.conftest import FETCH, drive, fetches

_SCM = GitScm(Project())
_UNSIGNED = GitScm(Project(sign_commits=False))
_GITLAB = GitScm(Project(forge="gitlab", remote="lab"))
_ELSEWHERE = set(
    subprocess.run(
        ["git", "rev-parse", "--local-env-vars"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
)
_ISOLATED = {k: v for k, v in os.environ.items() if k not in _ELSEWHERE} | {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "cabinet",
    "GIT_AUTHOR_EMAIL": "cabinet@example.com",
    "GIT_COMMITTER_NAME": "cabinet",
    "GIT_COMMITTER_EMAIL": "cabinet@example.com",
}

_STATUS = "git status --porcelain"
_HERE = "git rev-parse --abbrev-ref HEAD"
_AHEAD = 2
_VERIFY = "git rev-parse --verify --quiet refs/heads/fix/main-abc1234"
_BEHIND = "git merge-base --is-ancestor origin/main origin/feature"
_GPG_TTY = 'GPG_TTY="${GPG_TTY:-$(tty </dev/tty 2>/dev/null)}"'
_COMMIT = (
    "git add -A && (git diff --cached --quiet || ("
    f"{_GPG_TTY} git commit -m fix && echo committed))"
)
_RELEASE = (
    "if git rev-parse -q --verify MERGE_HEAD >/dev/null; then git merge --abort; fi; "
    f'if [ -n "$({_STATUS})" ]; then git stash push -u -m '
    "'a pr sweep left feature unfinished' >/dev/null && echo stashed; fi"
)


class TestPreflight:
    @staticmethod
    def test_an_https_remote_with_a_helper_passes(trial: Trial) -> None:
        trial.shell.replies(
            when="git remote get-url origin", stdout="https://github.com/o/r.git\n"
        )
        trial.shell.replies(when="git config --get-urlmatch*", stdout="!gh auth\n")

        drive(trial, _SCM.preflight)

        assert trial.shell.commands == [
            "git remote get-url origin",
            "git config --get-urlmatch credential.helper https://github.com/o/r.git",
        ]

    @staticmethod
    def test_an_ssh_remote_is_refused_before_any_fetch(trial: Trial) -> None:
        trial.shell.replies(
            when="git remote get-url origin", stdout="git@github.com:o/r.git\n"
        )

        with pytest.raises(ScmError, match=r"not https.*gh auth setup-git"):
            drive(trial, _SCM.preflight)

    @staticmethod
    def test_a_missing_helper_names_the_forge_fix(trial: Trial) -> None:
        trial.shell.replies(
            when="git remote get-url lab", stdout="https://gitlab.example/o/r.git\n"
        )
        trial.shell.replies(when="git config --get-urlmatch*", exit_code=1)

        with pytest.raises(ScmError, match=r"no credential helper.*glab auth"):
            drive(trial, _GITLAB.preflight)

    @staticmethod
    def test_a_remote_that_is_not_there(trial: Trial) -> None:
        trial.shell.replies(when="git remote get-url origin", exit_code=2)

        with pytest.raises(ScmError, match="no remote named origin: exit code 2"):
            drive(trial, _SCM.preflight)


class TestReading:
    @staticmethod
    def test_status_is_the_porcelain_text(trial: Trial) -> None:
        trial.shell.replies(when=_STATUS, stdout=" M a.py\n")

        assert drive(trial, _SCM.status) == "M a.py"

    @staticmethod
    def test_a_status_that_fails_raises(trial: Trial) -> None:
        trial.shell.replies(when=_STATUS, exit_code=128, stderr="not a repo")

        with pytest.raises(ScmError, match="git status failed: not a repo"):
            drive(trial, _SCM.status)

    @staticmethod
    def test_here_is_the_branch(trial: Trial) -> None:
        trial.shell.replies(when=_HERE, stdout="feature\n")

        assert drive(trial, _SCM.here) == "feature"

    @staticmethod
    def test_contains_is_the_exit_code(trial: Trial) -> None:
        trial.shell.replies(when="git merge-base --is-ancestor main HEAD", exit_code=1)

        assert not drive(trial, lambda: _SCM.contains("main"))

    @staticmethod
    def test_unmerged_is_a_list_of_paths(trial: Trial) -> None:
        trial.shell.replies(
            when="git diff --name-only --diff-filter=U", stdout="a.py\nb.py\n"
        )

        assert drive(trial, _SCM.unmerged) == ["a.py", "b.py"]

    # `--name-only` leaves a space in a path unquoted, so splitting on
    # whitespace would hand the resolver two files that do not exist.
    @staticmethod
    def test_a_path_with_a_space_is_one_path(trial: Trial) -> None:
        trial.shell.replies(
            when="git diff --name-only --diff-filter=U",
            stdout="docs/release notes.md\na.py\n",
        )

        assert drive(trial, _SCM.unmerged) == ["docs/release notes.md", "a.py"]

    @staticmethod
    def test_merge_hands_back_what_git_said(trial: Trial) -> None:
        trial.shell.replies(
            when="git merge --no-edit main", exit_code=1, stdout="CONFLICT"
        )

        assert drive(trial, lambda: _SCM.merge("main")) == Ran(
            stdout="CONFLICT", stderr="", exit_code=1
        )


class TestMoving:
    @staticmethod
    def test_checkout(trial: Trial) -> None:
        trial.shell.replies(
            when="git -c checkout.defaultRemote=origin checkout feature"
        )

        drive(trial, lambda: _SCM.checkout("feature"))

        assert trial.shell.commands == [
            "git -c checkout.defaultRemote=origin checkout feature"
        ]

    @staticmethod
    def test_a_checkout_that_will_not_go_through(trial: Trial) -> None:
        trial.shell.replies(
            when="git -c checkout.defaultRemote=origin checkout feature",
            exit_code=1,
            stderr="busy",
        )

        with pytest.raises(ScmError, match="could not take feature: busy"):
            drive(trial, lambda: _SCM.checkout("feature"))

    @staticmethod
    def test_head_is_the_short_name_of_the_commit(trial: Trial) -> None:
        trial.shell.replies(when="git rev-parse --short*", stdout="abc1234\n")

        assert drive(trial, lambda: _SCM.head("origin/main")) == "abc1234"
        assert trial.shell.commands == ["git rev-parse --short origin/main"]

    @staticmethod
    def test_detaching_stands_on_no_branch(trial: Trial) -> None:
        command = "git -c checkout.defaultRemote=origin checkout --detach origin/main"
        trial.shell.replies(when=command)

        drive(trial, lambda: _SCM.checkout("origin/main", detach=True))

        assert trial.shell.commands == [command]

    @staticmethod
    @pytest.mark.parametrize(("exit_code", "exists"), [(0, True), (1, False)])
    def test_exists_is_the_exit_code(
        trial: Trial, exit_code: int, *, exists: bool
    ) -> None:
        trial.shell.replies(when=_VERIFY, exit_code=exit_code)

        assert drive(trial, lambda: _SCM.exists("fix/main-abc1234")) is exists

    @staticmethod
    def test_a_branch_is_cut_where_there_is_none(trial: Trial) -> None:
        trial.shell.replies(when=_VERIFY, exit_code=1)
        trial.shell.replies(when="git checkout --no-track*")

        drive(trial, lambda: _SCM.branch("fix/main-abc1234", "origin/main"))

        assert trial.shell.commands == [
            _VERIFY,
            "git checkout --no-track -b fix/main-abc1234 origin/main",
        ]

    # One that exists is taken as it is: its commits are still to push.
    @staticmethod
    def test_a_branch_that_exists_is_taken_as_it_is(trial: Trial) -> None:
        trial.shell.replies(when=_VERIFY)
        trial.shell.replies(when="git checkout fix/main-abc1234")

        drive(trial, lambda: _SCM.branch("fix/main-abc1234", "origin/main"))

        assert trial.shell.commands == [_VERIFY, "git checkout fix/main-abc1234"]

    @staticmethod
    def test_a_cut_that_fails_says_why(trial: Trial) -> None:
        trial.shell.replies(when="git rev-parse --verify*", exit_code=1)
        trial.shell.replies(
            when="git checkout --no-track*", exit_code=1, stderr="bad ref"
        )

        with pytest.raises(ScmError, match="could not take fix/x: bad ref"):
            drive(trial, lambda: _SCM.branch("fix/x", "origin/nope"))

    @staticmethod
    @pytest.mark.parametrize(("count", "beyond"), [("2\n", True), ("0\n", False)])
    def test_beyond_counts_the_commits_past_a_ref(
        trial: Trial, count: str, *, beyond: bool
    ) -> None:
        trial.shell.replies(when="git rev-list --count*", stdout=count)

        assert drive(trial, lambda: _SCM.beyond("origin/main")) is beyond
        assert trial.shell.commands == ["git rev-list --count origin/main..HEAD"]

    @staticmethod
    def test_fetch_checks_nothing_out(trial: Trial) -> None:
        fetches(trial)

        drive(trial, lambda: _SCM.fetch(forward=True))

        assert trial.shell.commands == list(FETCH)

    @staticmethod
    def test_a_fetch_leaves_the_local_base_alone(trial: Trial) -> None:
        trial.shell.replies(when="git fetch --prune*")

        drive(trial, _SCM.fetch)

        assert trial.shell.commands == [FETCH[0]]

    @staticmethod
    def test_a_fast_forward_git_refuses_is_no_failure(trial: Trial) -> None:
        trial.shell.replies(when="git fetch --prune*")
        trial.shell.replies(when="git rev-parse*")
        trial.shell.replies(when="git fetch --show*", exit_code=128, stderr="refusing")

        drive(trial, lambda: _SCM.fetch(forward=True))

        assert trial.shell.commands == list(FETCH)

    @staticmethod
    def test_catch_up_is_a_fast_forward_only(trial: Trial) -> None:
        trial.shell.replies(when="git merge --ff-only*")

        drive(trial, lambda: _SCM.catch_up("feature"))

        assert trial.shell.commands == ["git merge --ff-only origin/feature"]

    @staticmethod
    def test_continue_merge_only_where_one_is_open(trial: Trial) -> None:
        trial.shell.replies(when="if git rev-parse*")

        drive(trial, _SCM.continue_merge)

        assert trial.shell.commands == [
            (
                "if git rev-parse -q --verify MERGE_HEAD >/dev/null; then "
                "git add -A && git -c core.editor=true merge --continue; fi"
            )
        ]

    @staticmethod
    def test_push_goes_to_the_named_remote(trial: Trial) -> None:
        trial.shell.replies(when="git push*")

        drive(trial, lambda: _SCM.push("feature"))

        assert trial.shell.commands == ["git push origin feature"]

    @staticmethod
    def test_a_push_that_fails(trial: Trial) -> None:
        trial.shell.replies(when="git push*", exit_code=1, stderr="rejected")

        with pytest.raises(ScmError, match="could not push feature: rejected"):
            drive(trial, lambda: _SCM.push("feature"))


class TestBehind:
    @staticmethod
    @pytest.mark.parametrize(("exit_code", "behind"), [(0, False), (1, True)])
    def test_asked_of_the_remote_refs(
        trial: Trial, exit_code: int, *, behind: bool
    ) -> None:
        trial.shell.replies(when=_BEHIND, exit_code=exit_code)

        assert drive(trial, lambda: _SCM.behind("main", "feature")) is behind
        assert trial.shell.commands == [_BEHIND]

    @staticmethod
    def test_refs_git_could_not_compare(trial: Trial) -> None:
        trial.shell.replies(when=_BEHIND, exit_code=128, stderr="bad ref")

        with pytest.raises(
            ScmError, match="could not compare main and feature: bad ref"
        ):
            drive(trial, lambda: _SCM.behind("main", "feature"))


class TestCommit:
    @staticmethod
    def test_stages_everything_and_names_the_tty(trial: Trial) -> None:
        trial.shell.replies(
            when="git add -A*", stdout="[feature 1a2b] fix\ncommitted\n"
        )

        assert drive(trial, lambda: _SCM.commit("fix"))
        assert trial.shell.commands == [_COMMIT]

    @staticmethod
    def test_nothing_staged_is_nothing_committed(trial: Trial) -> None:
        trial.shell.replies(when="git add -A*")

        assert not drive(trial, lambda: _SCM.commit("fix"))

    @staticmethod
    def test_unsigned_where_the_project_says_so(trial: Trial) -> None:
        trial.shell.replies(when="git add -A*")

        drive(trial, lambda: _UNSIGNED.commit("fix"))

        assert trial.shell.commands == [
            _COMMIT.replace(" git commit", " git -c commit.gpgsign=false commit")
        ]

    @staticmethod
    def test_a_commit_that_fails(trial: Trial) -> None:
        trial.shell.replies(when="git add -A*", exit_code=1, stderr="gpg failed")

        with pytest.raises(ScmError, match="could not commit: gpg failed"):
            drive(trial, lambda: _SCM.commit("fix"))


@pytest.fixture(name="repo")
def _repo(tmp_path: Path) -> Path:
    for argv in (
        ["git", "init", "-q"],
        ["git", "config", "user.name", "cabinet"],
        ["git", "config", "user.email", "cabinet@example.com"],
        ["git", "commit", "-q", "--allow-empty", "-m", "root"],
    ):
        subprocess.run(argv, cwd=tmp_path, env=_ISOLATED, check=True)
    return tmp_path


# The scripted shell answers whatever it is told, so what bash makes of the
# operators in the commit command only shows when bash runs it.
class TestCommitInBash:
    @staticmethod
    def test_a_change_is_committed_and_said(trial: Trial, repo: Path) -> None:
        (repo / "fixed.py").write_text("x = 1\n")

        [ran] = _in_bash(trial, repo, lambda: _UNSIGNED.commit("fix"))

        assert ran.stdout.splitlines()[-1:] == ["committed"]
        assert _log(repo) == ["fix", "root"]

    @staticmethod
    def test_nothing_staged_says_nothing(trial: Trial, repo: Path) -> None:
        [ran] = _in_bash(trial, repo, lambda: _UNSIGNED.commit("fix"))

        assert not ran.returncode
        assert "committed" not in ran.stdout
        assert _log(repo) == ["root"]


# Every command succeeds in the scripted shell unless the test has scripted it
# otherwise; each one the adapter issued is then run for real.
def _in_bash(
    trial: Trial, repo: Path, call: Callable[[], Awaitable[object]]
) -> list[subprocess.CompletedProcess[str]]:
    trial.shell.replies(when="git *", always=True)
    drive(trial, call)
    return [
        subprocess.run(
            ["bash", "-c", command],
            cwd=repo,
            env=_ISOLATED,
            capture_output=True,
            text=True,
            check=False,
        )
        for command in trial.shell.commands
    ]


def _log(repo: Path, ref: str = "HEAD") -> list[str]:
    return _git(repo, "log", "--format=%s", ref).splitlines()


def _forwarding() -> Awaitable[None]:
    return _SCM.fetch(forward=True)


# What git makes of the fetch command only shows when git runs it: `work` is
# a clone standing on `feature`, one commit behind the remote's `main`.
class TestFetchInBash:
    @staticmethod
    @pytest.fixture
    def work(tmp_path: Path) -> Path:
        _git(tmp_path, "init", "-q", "-b", "main", "up")
        _git(tmp_path / "up", "commit", "-q", "--allow-empty", "-m", "root")
        _git(tmp_path, "clone", "-q", "up", "work")
        _git(tmp_path / "work", "switch", "-q", "-c", "feature")
        _git(tmp_path / "up", "commit", "-q", "--allow-empty", "-m", "newer")
        return tmp_path / "work"

    @staticmethod
    def test_the_local_base_is_fast_forwarded(trial: Trial, work: Path) -> None:
        remote, _, forward = _in_bash(trial, work, _forwarding)

        assert not remote.returncode
        assert not forward.returncode
        assert _log(work, "main") == ["newer", "root"]
        assert _git(work, "branch", "--show-current") == "feature"

    @staticmethod
    def test_a_base_some_worktree_stands_on_is_left(trial: Trial, work: Path) -> None:
        _git(work, "worktree", "add", "-q", "../standing", "main")

        remote, _, forward = _in_bash(trial, work, _forwarding)

        assert not remote.returncode
        assert forward.returncode
        assert _log(work, "main") == ["root"]
        assert _log(work, "origin/main") == ["newer", "root"]

    @staticmethod
    def test_a_base_with_commits_of_its_own_is_left(trial: Trial, work: Path) -> None:
        _git(work, "commit", "-q", "--allow-empty", "-m", "mine")
        _git(work, "branch", "-f", "main", "feature")

        remote, _, forward = _in_bash(trial, work, _forwarding)

        assert not remote.returncode
        assert forward.returncode
        assert _log(work, "main") == ["mine", "root"]

    @staticmethod
    def test_no_local_base_is_made(trial: Trial, work: Path) -> None:
        _git(work, "branch", "-D", "main")
        trial.shell.replies(when="git rev-parse*", exit_code=1)

        remote, look = _in_bash(trial, work, _forwarding)

        assert not remote.returncode
        assert look.returncode
        assert not _git(work, "branch", "--list", "main")

    @staticmethod
    def test_a_remote_that_is_gone_fails(trial: Trial, work: Path) -> None:
        _git(work, "remote", "set-url", "origin", str(work / "nowhere"))

        assert _in_bash(trial, work, _SCM.fetch)[0].returncode


# Which remote's branch git takes only shows when git runs the checkout.
class TestCheckoutInBash:
    @staticmethod
    def test_a_branch_two_remotes_hold_is_taken(trial: Trial, tmp_path: Path) -> None:
        _git(tmp_path, "init", "-q", "-b", "main", "up")
        _git(tmp_path / "up", "commit", "-q", "--allow-empty", "-m", "root")
        _git(tmp_path / "up", "branch", "feature")
        _git(tmp_path, "clone", "-q", "up", "work")
        work = tmp_path / "work"
        _git(work, "remote", "add", "second", str(tmp_path / "up"))
        _git(work, "fetch", "-q", "second")

        [ran] = _in_bash(trial, work, lambda: _SCM.checkout("feature"))

        assert not ran.returncode
        assert _git(work, "branch", "--show-current") == "feature"


def _git(repo: Path, *argv: str) -> str:
    ran = subprocess.run(
        ["git", *argv],
        cwd=repo,
        env=_ISOLATED,
        capture_output=True,
        text=True,
        check=True,
    )
    return ran.stdout.strip()


class TestRelease:
    @staticmethod
    def test_says_whether_a_stash_was_made(trial: Trial) -> None:
        trial.shell.replies(when="if git rev-parse*", stdout="stashed\n")

        assert (
            drive(trial, lambda: _SCM.release("feature"))
            == "a pr sweep left feature unfinished"
        )
        assert trial.shell.commands == [_RELEASE]

    @staticmethod
    def test_a_clean_tree_stashes_nothing(trial: Trial) -> None:
        trial.shell.replies(when="if git rev-parse*")

        assert not drive(trial, lambda: _SCM.release("feature"))


class TestAhead:
    @staticmethod
    def test_counts_against_the_remote(trial: Trial) -> None:
        trial.shell.replies(when="test feature*", stdout=f"{_AHEAD}\n")

        assert drive(trial, lambda: _SCM.ahead("feature")) == _AHEAD
        assert trial.shell.commands == [
            f'test feature = "$({_HERE})" && git rev-list --count origin/feature..HEAD'
        ]

    @staticmethod
    def test_none_where_git_could_not_say(trial: Trial) -> None:
        trial.shell.replies(when="test feature*", exit_code=1)

        assert drive(trial, lambda: _SCM.ahead("feature")) is None

    @staticmethod
    def test_none_where_the_answer_is_not_a_number(trial: Trial) -> None:
        trial.shell.replies(when="test feature*", stdout="fatal\n")

        assert drive(trial, lambda: _SCM.ahead("feature")) is None


class TestMise:
    @staticmethod
    def test_a_task_streams_under_ci(trial: Trial) -> None:
        trial.shell.replies(
            when="CI=1 mise run pr-fix", exit_code=1, stdout="1 failed\n", stderr="x"
        )

        assert drive(trial, lambda: MiseTasks().run("mise run pr-fix")) == Ran(
            stdout="1 failed\n", stderr="x", exit_code=1
        )
        assert trial.shell.calls[0].command == "CI=1 mise run pr-fix"
        assert trial.deltas == ["1 failed", "x"]
