# Configuration

The rituals read the `[cabinet]` table from every place vekna reads config.
Per key the nearest wins. The places, nearest first, are the
repository's own `.vekna.toml`, `[projects.<name>.cabinet]` in your vekna user
config, and `[cabinet]` at the top level of the user config. A
repository with no `.vekna.toml` is configured from the user config alone;
vekna's [scopes](https://vekna.fancysnake.dev/scopes/) page describes the
three places.

Every key has the default shown; a missing `[cabinet]` table means all of
them. A ritual checks the keys it reads when it is cast, and a refused value
names the tables that set `[cabinet]`. The heal rituals read every key but
`identify_skill`; `identify` reads `forge`, `identify_skill` and
`[cabinet.agent]`; the label rituals read `forge` and `[cabinet.labels]`. A
key that is not one of these is refused by every ritual before anything is
checked out, so a misspelled key dies at the boundary. The values are not
checked against anything: a task name that does not exist fails when the
ritual runs it.

```toml
[cabinet]
forge = "github"                      # or "gitlab"
base = "main"
main_fix_branch = "fix/main-{sha}"    # must hold {sha} once
issue_branch = "{type}/{issue}-{slug}"  # {issue} once, apart from {slug} and digits
remote = "origin"
gate = "mise run pr-fix"
coverage = "mise run diff-cover"
fast_coverage = "mise run test:py:cov:diff"
sign_commits = true
review_skill = "~/.claude/skills/thermo-nuclear-code-quality-review/SKILL.md"
review_title = "Thermo-nuclear code quality review"
identify_skill = "~/.claude/skills/issues/SKILL.md"
smoke_skill = "~/.claude/skills/smoke-test/SKILL.md"
bots = []                             # more logins whose review threads answer resolves
approve_replies = false               # true puts each drafted reply to you before answer posts it
agree_fixes = []                      # file patterns; answer takes a fix in these files without asking

[cabinet.labels]
reviewed = "pr::thermo"               # a review was posted; take it off to ask again
wait = "pr::wait"                     # hands off this pull request
qa = "v:guide:done"                   # the guide was posted; take it off to ask again
answered = "v:answer:done"            # the answer task left no review thread open

[cabinet.ci.jobs.checks]              # one table per CI job, keyed by a prefix of its check name
covering = false                      # red here is missing coverage
rerun = false                         # run it again once before fixing it
gate = ""                             # the command that reproduces it here; "" is none
fast = ""                             # re-run between repair rounds; "" is gate

[cabinet.ci.jobs.test]

[cabinet.ci.jobs."codecov/patch"]
covering = true

[cabinet.agent]
effort = "high"
max_turns = 0                         # 0 is unbounded
may_not_run = []                      # slow tasks the prompt asks an agent to leave alone

[cabinet.agent.models]                # each job's model; these are the defaults
plan = "opus"
build = "opus"
review = "opus"
fix = "sonnet"
doc = "sonnet"
escalated = "opus"                    # where a big or retried fix goes
```

## The keys

| key             | what it is                                                                  |
| --------------- | --------------------------------------------------------------------------- |
| `forge`         | `github` through `gh`, or `gitlab` through `glab`, hosted or self-hosted    |
| `base`          | the branch every pull request is merged from                                |
| `main_fix_branch` | the branch `heal.main` fixes a red base on; `{sha}` becomes the base's head commit, so each fix gets a name of its own, and an open pull request of yours on any branch of this shape counts as a fix already open |
| `issue_branch`  | the branch `fabricate` builds an issue on: `{issue}` becomes the issue's number, `{type}` its type label and `{slug}` the first five words of its title. It must hold `{issue}` once, and `{issue}` must not sit directly beside `{slug}` or a digit. An open pull request of yours on a branch of this shape with the same number counts as the issue already under way |
| `remote`        | pushed to and fetched from by name; must be https, see [the remote](#the-remote) |
| `gate`          | the command a merge has to pass before it is committed; the merge task repairs until it does |
| `coverage`      | the full diff coverage measurement a `covering` job runs, named to agents as a task to leave alone |
| `fast_coverage` | the same measurement without the slow suites, re-run between repair rounds  |
| `sign_commits`  | `false` commits with `commit.gpgsign=false`, for casts nobody can unlock a key for |
| `review_skill`  | the skill file the review task reviews with; see [the review skill](#the-review-skill) |
| `review_title`  | the heading its review comments open with                                   |
| `identify_skill`  | the skill file `identify` has its agent read; see [the issues skill](#the-issues-skill) |
| `smoke_skill`   | the skill file the guide task writes its smoke test with; see [the smoke-test skill](#the-smoke-test-skill) |
| `bots`          | more logins whose review threads `answer` resolves after it replies; see [answer](rituals.md#answer). `answer` already resolves your threads and, on GitHub, the threads an app such as CodeRabbit opened. GitLab does not say which accounts are bots, so name each one here. The review agent and `identify` also read what a login named here wrote; see [Agents](agents.md#the-sandbox-is-the-only-boundary) |
| `approve_replies` | `true` puts each drafted reply to you before `answer` posts it: press return or answer `ok` to post, or say what to change and the agent redrafts it, up to `--bound` times |
| `agree_fixes`   | shell patterns of file paths, such as `["*.py"]`. At the triage, `answer` takes a proposed fix without asking you when the file the thread is on matches a pattern. `*` also matches `/`, so `*.py` is every Python file and `docs/*` is everything under `docs/`. A fix for a thread on any other file, or on no file, is put to you, and so is every reject and every file. Empty asks about every item. The pattern is matched against where the comment is, not against what the fix changes; see [fixes taken without asking](#fixes-taken-without-asking) |

### `[cabinet.labels]`

| key        | what it is                                                                    |
| ---------- | ----------------------------------------------------------------------------- |
| `reviewed` | on means a review was posted; take it off to ask for another                  |
| `wait`     | hands off: a pull request wearing it is never taken, touched or reported on   |
| `qa`       | on means the guide was posted; take it off to ask for it again                |
| `answered` | on means the answer task left no review thread open; it comes off when an answer task starts |

### `[cabinet.ci.jobs]`

One table per CI job the rituals may fix, keyed by a prefix of the check's
name as the forge reports it; where two keys match a check, the longer wins.
A red check no key matches is never a `ci` todo. Listing `jobs` replaces the
defaults, so a project lists every job it wants read. A job listed bare is
still read; every key is optional:

| key        | what it is                                                                     |
| ---------- | ------------------------------------------------------------------------------ |
| `covering` | red here is missing coverage, and the check's summary may name the patch coverage, "96.84% of diff hit" |
| `rerun`    | the job may be a flake: run it again, once per head, before anything is fixed |
| `gate`     | the command that reproduces the job here; the agent's fix is repaired until it passes |
| `fast`     | the narrower command re-run between repair rounds; empty runs `gate`           |

A red check on a listed job makes a `ci` todo in the survey, and so does a
green `covering` check whose summary names less than 100% of the diff. The
[ci](rituals.md#ci) task then fixes it:

- With `rerun`, the job runs again first, and the task ends for the next cast
  to read the result.
- With a `gate`, an agent reads the end of the job's log and fixes it, then
  the gate runs and is repaired until it passes, `fast` between rounds.
- Without a `gate`, the agent makes one attempt from the log and the ritual
  commits it. The next CI run checks it.
- With `covering`, coverage is measured here with `gate` and `fast`, or
  `coverage` and `fast_coverage` where they are empty, and the agent writes
  tests for the lines the report names.

A check some other app posts, such as Codecov's, has no job to rerun or log
to read: give it `covering`, not `rerun`.

### `[cabinet.agent]`

| key           | what it is                                                                     |
| ------------- | ------------------------------------------------------------------------------ |
| `models`      | the Claude model for each job: `plan`, `build`, `review`, `fix`, `doc`, and `escalated` for a big or retried `fix`; see [Agents](agents.md) |
| `effort`      | `low`, `medium`, `high`, `xhigh` or `max`                                      |
| `max_turns`   | the turn limit per agent call; `0` is unbounded                                |
| `may_not_run` | slow tasks the prompt asks an agent to leave alone, beside the gate and coverage commands; see [Agents](agents.md) |

## The review skill

The review task uses the thermo-nuclear code quality review, which is not
part of this tome: it is Cursor's, from the
[cursor-team-kit](https://github.com/cursor/plugins/tree/main/cursor-team-kit/skills/thermo-nuclear-code-quality-review)
plugin. Put it where `review_skill` points before the first cast:

```bash
mkdir -p ~/.claude/skills/thermo-nuclear-code-quality-review
curl -fsSL -o ~/.claude/skills/thermo-nuclear-code-quality-review/SKILL.md \
  https://raw.githubusercontent.com/cursor/plugins/refs/heads/main/cursor-team-kit/skills/thermo-nuclear-code-quality-review/SKILL.md
```

Or point `review_skill` at any other skill file and `review_title` at the
heading its comments should open with.

## The issues skill

`identify` has its agent read the `issues` skill, which lives in this
repository's [plugins](plugins.md). Put a copy where `identify_skill` points
before the first cast:

```bash
mkdir -p ~/.claude/skills/issues
curl -fsSL -o ~/.claude/skills/issues/SKILL.md \
  https://raw.githubusercontent.com/fancysnake/cabinet/refs/heads/main/plugins/issues/skills/issues/SKILL.md
```

Or point `identify_skill` at the copy the plugin install left, or at a skill of
your own that names the same labels. A repository that already carries the
skill in its own tree can name that path instead, which is what this one does:

```toml
[cabinet]
identify_skill = "plugins/issues/skills/issues/SKILL.md"
```

## The smoke-test skill

The guide task has its agent follow the `smoke-test` skill, which also lives
in this repository's [plugins](plugins.md). Put a copy where `smoke_skill`
points before the first cast:

```bash
mkdir -p ~/.claude/skills/smoke-test
curl -fsSL -o ~/.claude/skills/smoke-test/SKILL.md \
  https://raw.githubusercontent.com/fancysnake/cabinet/refs/heads/main/plugins/smoke-test/skills/smoke-test/SKILL.md
```

Or point `smoke_skill` at the copy the plugin install left, or at a skill of
your own.

## Fixes taken without asking

`agree_fixes` decides by the file the review comment is on. It does not look
at the files the fix changes.

**Warning:** a fix taken without asking can change a file that no pattern
matches. With `agree_fixes = ["*.py"]`, a comment on `src/export.py` can lead
to a fix that also edits `pyproject.toml` or a workflow file, and you see no
card for it. Anyone who can comment on a matching file can start such a fix.

This is on purpose. The file of the comment is a fact from the forge. The
files a fix will change are known only as the reading agent's estimate, so a
rule on that estimate would promise a limit it cannot keep.

What still stands between such a fix and the branch:

- Only a proposed fix is taken. Every reject and every file is put to you.
- The cast prints one line for each fix it takes.
- The gate runs on the result before anything is pushed.
- The change is in the pull request's diff, where you review it.

`agree_fixes` does not guard your configuration files. Guard them in the
gate: a check that fails on a new lint suppression or on a changed
configuration file stops the fix, whoever made it.

## The remote

Pushes go over https with the forge CLI as the credential helper. A cast has
no terminal for ssh to ask a passphrase on, so an ssh remote is refused before
the first fetch.

```bash
# GitHub
gh auth login && gh auth setup-git
git remote set-url origin https://github.com/<owner>/<repo>.git

# GitLab, hosted or self-hosted
glab auth login --hostname gitlab.example.com
git config --global credential.helper '!glab auth git-credential'
git remote set-url origin https://gitlab.example.com/<group>/<repo>.git
```

A repository that wants to keep its ssh `origin` adds a second remote for the
rituals and names it in `remote`: both point at the same repository, so this
is a route and not a destination.

Signed commits stay with `gpg-agent`. A cast that runs unattended cannot type
a passphrase, so either keep the key unlocked for the night or set
`sign_commits = false`.

## Worktrees

`heal.mine` queues one `heal.pr` per pull request on the vekna daemon, and
the daemon runs each in a worktree from its pool. The pool is vekna's, set
under `[circle]` in `.vekna.toml` or in your vekna user config:

```toml
[circle]
worktrees = 3                                  # trees per repository, default 2
processes = 3                                  # casts running at once
prepare = "mise install && poetry install"     # once, in each new tree
```

A tree holds only what git tracks, so a `[cabinet]` table kept in
`.vekna.toml` must be committed for a `heal.pr` to find it; one in the user
config speaks for every tree. Whatever `prepare` builds must be
gitignored, or every tree reads dirty and the pool blocks it. A `heal.pr`
that stands a branch down stashes its changes in its tree; the stash is shared
by every worktree of the repository, so `git stash list` in your own checkout
shows it.
