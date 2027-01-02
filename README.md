# cabinet

A [vekna](https://vekna.fancysnake.dev) **tome**: pull request and issue
maintenance rituals, installed as a package and cast from any repository on GitHub or
GitLab (hosted or self-hosted).

Documentation is at [cabinet.fancysnake.dev](https://cabinet.fancysnake.dev).

## The rituals

Grouped by school, the way a spellbook is.

### Evocation

- **`heal.mine`**, **`heal.pr`** and **`heal.this`**: take each pull request as
  far as it goes. `heal.this` takes the one for the branch at the cwd. Each
  pull request is surveyed into its todos (merge, ci, review, answer, guide)
  and printed on one line; then the merge, ci, review, answer and guide tasks
  are worked, what was committed is pushed, and the branch is surveyed again
  until nothing new is found. `heal.mine` surveys every open
  pull request of yours not wearing the wait label, oldest-modified first, and
  queues a `heal.pr --number N` on the vekna daemon for each one with work,
  then reports which cast took which branch and ends.
  The daemon runs each in a pooled worktree, so your own checkout never
  moves. An unattended cast leaves review threads for you.
  `--plan-only true` stops after the survey and changes nothing.
- **`heal.main`**: fixes a red base. Where a configured CI job is red on the
  base and no fix of yours is open, it cuts a branch from the base, has an
  agent fix each red job, pushes, and opens a pull request for `heal.mine` to
  tend. It never pushes to the base and never merges.

### Transmutation

- **`merge`**: `heal.this` with the merge task alone. Where your branch
  is behind its base, it merges the base in, has an agent resolve any
  conflicts, makes the gate green, and pushes. Like *Mending*: what was split
  is joined.
- **`fabricate`**: turns one open issue of yours into a pull request. An agent
  plans the issue and the plan is put to you until you approve or reject it.
  Once approved it is built on a branch, the gate is made green, and the
  branch is pushed and opened as a pull request that closes the issue, for
  `heal.mine` to tend. Nothing is written before you approve, and it never
  merges. Like *Fabricate*: raw material made into a finished thing.

### Abjuration

- **`ci`**: `heal.this` with the ci task alone. Reruns a flaky job once, or
  has an agent fix each red job from its log, against the job's own `gate`
  where it has one, and covers the lines a coverage job names with tests.
  Like *Lesser Restoration*: one condition ended at a time.

### Enchantment

- **`answer`**: `heal.this` with the answer task alone, attended only. An
  agent triages the open review threads, you decide each item, another agent
  fixes what you said to fix, and the ritual posts the replies, files the
  issues, settles the threads, and commits and pushes the fixes once the gate
  is green. Like *Command*: one word to each listener.

### Divination

- **`review`**: `heal.this` with the review task alone. Posts the quality
  review as inline comments and puts the reviewed label on.
- **`guide`**: `heal.this` with the guide task alone. Once a branch has nothing
  else to do, an agent writes the manual smoke test for it, and the ritual
  posts it as a plain comment and puts the qa label on. Like *Guidance*: a
  hand for whoever checks the branch.
- **`identify`**: the backlog, a page at a time. Takes your open issues that
  lack a type or a size; an agent reads each one and says what it is, and the
  ritual puts that on the forge: a type and a size, or an epic split into
  sub-issues, and the links between them. A write the forge refuses is
  reported on its issue, and the cast goes on unless the forge refused
  every write on a page.

### Conjuration

- **`labels`**: makes every label cabinet uses: what `labels.heal` and
  `labels.identify` make, in one cast. Cast it once to set a project up.
- **`labels.heal`**: makes the labels `heal` reads and puts on: reviewed,
  wait, qa and answered. Cast it again after changing `[cabinet.labels]`.
- **`labels.identify`**: makes the labels `identify` puts on issues: the types
  (`feature`, `edit`, `chore`, `bug`), the sizes (`S`, `M`, `L`) and
  `epic`.

Every label ritual creates what is missing and refreshes what is there, so
casting one twice is as safe as once.

<!-- --8<-- [start:cast] -->
```bash
vekna cast heal.mine [--plan-only true] [--bound N] [--batch N] [--tasks merge,ci]
vekna cast heal.pr --number N [--plan-only true] [--bound N] [--batch N] [--tasks merge,ci]
vekna cast heal.this [--plan-only true] [--bound N] [--batch N] [--tasks merge,ci]
vekna cast heal.main [--plan-only true] [--bound N]
vekna cast fabricate --number N [--bound N]
vekna cast merge [--plan-only true] [--bound N]
vekna cast ci [--plan-only true] [--bound N]
vekna cast answer [--plan-only true] [--bound N] [--batch N]
vekna cast review [--plan-only true]
vekna cast guide [--plan-only true]
vekna cast identify [--batch N]
vekna cast labels
vekna cast labels.heal
vekna cast labels.identify
```
<!-- --8<-- [end:cast] -->

`--bound` is how many times one step may be retried on one branch, 1 to 5,
default 3. A cast is attended unless you cast it with `vekna cast --unattended`.
An attended cast asks you about review threads
and runs its agents in Claude's `auto` permission mode; repairs never wait for
you. `--batch` is how many issues go on one
page, or how many open threads one round of answers takes, default 7.
`--tasks` names the only tasks the cast may work, separated by commas, default
every task.

## Install

cabinet is not on PyPI; it installs from its
[releases](https://github.com/fancysnake/cabinet/releases). In the repository
that wants the rituals:

<!-- --8<-- [start:install] -->
```bash
poetry add --group dev https://github.com/fancysnake/cabinet/releases/download/v<version>/cabinet-<version>-py3-none-any.whl
```

A pinned release means a cast tonight runs the rituals you read yesterday.
Releases after 4.0.0 carry the wheel; for an older one, or a commit not yet
released, install from the git source instead:

```bash
poetry add --group dev git+https://github.com/fancysnake/cabinet.git#<tag-or-sha>
```

It runs on the Python range its `pyproject.toml` declares:
[![supported Python](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Ffancysnake%2Fcabinet%2Fmain%2Fpyproject.toml&query=%24.project%5B%22requires-python%22%5D&label=python)](https://github.com/fancysnake/cabinet/blob/main/pyproject.toml)
<!-- --8<-- [end:install] -->

Either way `poetry install` brings `vekna` and its `trial` extra with it. Then tell
vekna where the rituals are and the rituals what the repository is:

<!-- --8<-- [start:vekna-toml] -->
```toml
# .vekna.toml
[rituals]
modules = ["cabinet.rituals"]

[cabinet]
forge = "github"                      # or "gitlab"
gate = "mise run pr-fix"
```
<!-- --8<-- [end:vekna-toml] -->

The `[cabinet]` table can also live in your vekna user config, under
`[projects.<name>.cabinet]`, for a repository with no `.vekna.toml`.
Every `[cabinet]` key has a default; the
[configuration reference](https://cabinet.fancysnake.dev/configuration/)
lists them all, with the review skill to fetch and the remote to set up before
the first cast.

<!-- --8<-- [start:heal-skills] -->
The agents work by the skills of the `heal` plugin, so install it for the
user who casts:

```bash
claude plugin marketplace add fancysnake/cabinet
claude plugin install heal@cabinet
```
<!-- --8<-- [end:heal-skills] -->

Run every cast in a sandbox, attended or not. Every agent has a shell and can
read any file you can; nothing in cabinet keeps it to the repository. The
[Agents](https://cabinet.fancysnake.dev/agents/#the-sandbox-is-the-only-boundary)
page says why the sandbox is the only boundary, and
[Sandbox](https://cabinet.fancysnake.dev/sandbox/) says what it must allow
and deny.

## Claude Code plugins

The repository is also a Claude Code plugin marketplace, named `cabinet`.
Its plugins live under `plugins/`, each with its own manifest and skills.

<!-- --8<-- [start:plugins] -->
| plugin          | what it does                                                            |
| --------------- | ----------------------------------------------------------------------- |
| `issues`        | writes, types, sizes and links issues; what `identify` follows          |
| `release-bump`  | cuts a release: the version, the changelog, the docs                    |
| `mkdocs-site`   | sets up a MkDocs site, or upgrades one to the standard                  |
| `smoke-test`    | writes the short manual check for a change, where the project tests it  |
| `modern-python` | writes Python with the newest idioms the project's floor version allows |
| `heal`          | five skills: resolve a conflict, fix a gate, cover a diff, judge tests, read threads |
<!-- --8<-- [end:plugins] -->

<!-- --8<-- [start:plugins-install] -->
Add the marketplace once, then install what you want:

```bash
claude plugin marketplace add fancysnake/cabinet
claude plugin install issues@cabinet
```

Or from inside a session: `/plugin marketplace add fancysnake/cabinet`, then
`/plugin install issues@cabinet`.
<!-- --8<-- [end:plugins-install] -->

What each skill does, step by step, is at
[Plugins](https://cabinet.fancysnake.dev/plugins/).

## Layout

[GLIMPSE](https://glimpse.fancysnake.dev/) layering under `src/cabinet`,
enforced by import-linter; the
[architecture page](https://cabinet.fancysnake.dev/architecture/) draws it.

## Development

<!-- --8<-- [start:development] -->
```bash
mise run test:py       # the suite
mise run lint:py       # every linter
mise run fullcheck     # the gate before a commit
mise run site:dev      # the docs site, with live reload
mise run site:build    # the docs site, as the Pages workflow builds it
vekna rituals show heal.mine
```
<!-- --8<-- [end:development] -->
