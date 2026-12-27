# Plugins

The repository is also a Claude Code plugin marketplace, named `cabinet`. Its
plugins live under `plugins/`, one skill each except `heal`, which has five,
and carry no Python: they are
the chores around a repository that are not worth a ritual, done by the agent
you already have open.

--8<-- "README.md:plugins"

--8<-- "README.md:plugins-install"

The plugins are unversioned on purpose. A relative-path source in a git
marketplace resolves to the marketplace commit, so an install tracks the
commit and a skill never needs a version bump of its own. `claude plugin
marketplace update cabinet` brings the newest.

## issues

What an issue is in this repository: how one is written, which type and size
it gets, when it becomes an epic, and how issues are linked. Knowledge only:
it triggers on "make an issue for this", "put that in the backlog", any ask to
file, open, raise or write an issue or ticket, and any ask to refine, type,
size, split or link the backlog. The [`identify`](rituals.md#identify) ritual has
its agent read it too, from `identify_skill`.

1. **Types**: `feature` for something a user can see, `edit` for a refactor
   with no feature change, `chore` for docs, CI, tooling and tests, `bug`
   for behaviour that is wrong.
   Each is a label, and also a GitHub issue type where the repository has
   them.
2. **Sizes**: `S` is one module in a single sitting, `M` is several modules
   or one new adapter or page, `L` crosses layers but is still one reviewable
   pull request. Anything bigger is an **epic**: the `epic` label in place of
   a size, split into sub-issues that are each typed, sized and attached under
   it.
3. **Writing one**: the task is checked against the code first, duplicates are
   searched for by keyword, and the body is a short form, never a plan: a
   **STAGE** for an issue that ships on its own, a **Slice** for a part of an
   epic that does not. The skill's
   [Bodies](https://github.com/fancysnake/cabinet/blob/main/plugins/issues/skills/issues/SKILL.md#bodies)
   holds the fields of each. Conceptual ambiguities are asked about;
   implementation details are not. The issue gets its type, size and links,
   nothing else, and no label is created.
4. **Links**: sub-issue for a part of an epic, blocked-by only when the order
   is real, a `Related: #n` line otherwise. A likely duplicate is named in a
   comment, never closed. On GitLab, whose epics are Premium, parts are linked
   and named in the body.

`vekna cast labels.identify` makes the type, size and epic labels. Needs `gh`
(or `glab`) logged in.

## release-bump

Cuts a release: bumps the version by semver from what changed since the last
tag, rewrites the `Unreleased` changelog section into tight entries, and
brings the docs and skills in line with the code. It triggers on any ask to
bump, release, tag, cut a version or update the changelog. It commits nothing
and tags nothing unless asked.

1. **Finds the last release** with `git describe --tags`. No tag means every
   commit counts. The first unit of release is one manifest, the repository
   root's unless the request names another; after it come the marketplace
   plugins that carry a `version` and differ from the tag once the first
   unit's docs and skills are in line. Each unit goes through steps 2–5 in
   turn. Every place carrying a unit's version gets the new one: mirrors and
   the project's own lockfile entry. An unversioned plugin stays so. What
   the marketplace ships is released in the same run; any other package in
   the repository is a separate release.
2. **Reads what changed** since the tag and sorts every change into a
   bucket: *break*, *feature*, *fix* or *internal*. An `Unreleased` entry
   already written is checked against the diff, because it is often stale.
3. **Chooses the version** strictly: any break is a major, else any feature a
   minor, else any fix a patch. Only internal changes means a patch, or a
   question whether a release is wanted at all. The bump and its reason are
   stated in one line before anything is edited.
4. **Writes the changelog** in [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
   form: `Unreleased` becomes the dated version section, an empty
   `Unreleased` goes above it, the link block at the bottom follows. Then
   every entry in the new section is compacted by deletion only: internal
   changes go unless the file already lists tooling, two commits for one
   feature become one entry, mechanism goes where the effect is named,
   puffery goes, and the concrete handle a reader will grep for stays in
   backticks. A plugin's entries go in the same section, naming the plugin;
   plugins get no changelog of their own.
5. **Brings docs and skills in line.** For every break, feature and
   user-facing fix, the README and `docs/` get an entry for what is new,
   where its siblings have theirs, and lose what was removed. Every skill,
   agent and command in the repository is checked against what changed, and
   so are help text and docstrings. Nothing the release did not add is
   added; a doc gap older than the release is a line in the report.
6. **Reports**: one line per file touched, each unit's version line, and
   any change it could not classify with the question it raises. Staging,
   commit and tag stay with you. Where a workflow publishes the release on a
   tag push, as cabinet's own does, the report says pushing the tag is the
   last step.

Needs a `CHANGELOG.md` in Keep a Changelog form. Without one it says so and
stops rather than inventing one.

## mkdocs-site

Sets up a documentation site on MkDocs Material, or brings an existing one
up to one standard. It triggers on any ask to add docs, a manual or MkDocs
to a repository, to review, upgrade or standardise a `mkdocs.yml`, or to
publish docs to GitHub Pages. It commits nothing unless asked.

The standard is the one the fancysnake sites converge on, and the skill
carries it in full: a reference `mkdocs.yml` with every key explained,
a palette rule, the pages a manual has, the dependency, the tasks and the
Pages workflow.

1. **Reads the repository**: the stack (Python with poetry, or JS with
   aube and node; both are first class), whether a site exists, the name,
   license and site URL, and the prose that already lives in the README,
   the changelog or an example config.
2. **Writes or diffs the config.** `strict: true` and anchor validation in
   the file, so `mkdocs serve` fails the way the build does; the five
   markdown extensions every site uses and none it does not; `nav` as bare
   paths with titles from each page's H1; no `plugins` key unless one is
   added. An `overrides/main.html` head adds what MkDocs leaves out: a
   searchable homepage title, Open Graph and Twitter tags for the social
   card, and JSON-LD on the homepage.
3. **Decides the palette** by what the project has: named Material colours
   and no CSS when it has none of its own, or two schemes named for the
   theme in `docs/stylesheets/<theme>.css` when it does, with the contrast
   ratio measured and the syntax colours set. `primary: custom` is the
   legacy form and gets migrated.
4. **Lays out the pages** and includes rather than copies: README sections
   through snippet markers, the changelog whole, an example config inside
   its fence. A page that restates what the code exposes gets a drift test.
   Every page carries its own quoted `description:`, and diagrams that name
   the code are checked against it.
5. **Declares the dependency, the tasks and the workflow**:
   `mkdocs-material` as an optional poetry group in a Python repo or a mise
   `pipx:` tool in a JS one, `site:dev` and `site:build` in both, and
   a `Site` workflow that builds on every pull request and deploys from
   `main` through the Pages artifact, actions pinned to a commit.
6. **Upgrades by table**: each legacy form found (`--strict` on the command
   line, `gh-deploy`, `docs:*` task names, `pip install` in CI, a pasted
   README) is mapped to its standard form; what the table does not name is
   kept.
7. **Verifies** with the build task, reads the built head, and reports one
   line per file, the Pages setting to flip, the Search Console and GitHub
   steps only the owner can take, and anything it had to assume.

## smoke-test

Writes the short manual check for a change: a few plain steps that prove it
works where the project is tested. It triggers on any ask for what to click
or run, how to check a change, a smoke test, a quick QA pass or the minimal
manual test before a merge or a release.

The reader is busy. A guide that looks like a script to paste does not get
run, so the skill writes one that reads in under a minute, with the most
important check first.

The project names its target in a `Smoke test` section of its `CLAUDE.md` or
`AGENTS.md`:

```markdown
## Smoke test

Target: staging
```

--8<-- "plugins/smoke-test/skills/smoke-test/SKILL.md:targets"

More lines in that section give the project's own facts, such as the staging
URL or the command that starts the dev server. With no section, a web change
takes `dev server` and a CLI or package change takes `branch install`.

1. **Reads the change** against the base the request names. Else it takes the
   last release tag on the default branch, the ref the last deploy went out on
   as the project names it, the merge commit's first parent for a merged
   branch, or the point where the branch left the default branch. It
   lists the changed behaviours and ranks them: the behaviour the change was
   made for comes first. A change no user, job or stored data meets gets one
   line that says no manual check is needed.
2. **Finds the target** from the project's section, or takes the default.
3. **Writes the guide.** `Start` is one line of at most three commands, each
   taken from the project. Each step is one line: one action, and one thing
   to see. The guide assumes the data exists, and it never holds a setup
   script, a second environment or a step for what CI already proved. Most
   guides have three to five steps.
4. **Adds at most two `Also check` lines**, only when the diff touched code
   that other features share.
5. **Reports** the steps, and under `Not checked` each check it left out and
   why.

## modern-python

Writes Python with the newest language and stdlib idioms the project's
minimum supported version allows, and nothing newer. It triggers whenever
Python is written, edited, refactored, reviewed or generated, even when
nobody mentions a version.

1. **Finds the target** once per project: a version the user names, else the
   lowest of the `requires-python` floor (or `python_requires`, or Poetry's
   `python`), the tooling targets and the CI floor, else the pinned
   interpreter. `.python-version` saying 3.14 does not lift a `>=3.11` floor.
2. **Writes at the target**: a quick table of swaps (`Optional[X]` →
   `X | None`, `TypeVar` → `def f[T]`, `datetime.utcnow()` →
   `datetime.now(UTC)`), then per-version notes from 3.11 to 3.15 on the
   rest of language, typing, stdlib, removals and behaviour changes. Nothing above
   the floor is used; a feature that would help is named as a reason to raise
   it.
3. **Keeps the diff reviewable**: new and rewritten lines get modern idioms,
   untouched code stays as it is unless the ask is to modernize, and a very
   dated file gets one line pointing at
   `ruff check --select UP --target-version pyXY --fix`.
4. **Reports** at most one line about the version, and only when it shaped
   the code, was guessed, or conflicts with a tool's target.

## heal

The rules the [heal rituals](rituals.md) give their agents, for the same
work done by hand. Five skills, each short, each knowledge only: none
commits, pushes or writes to the forge.

- **resolve-conflict** triggers when a merge, rebase or cherry-pick stops on
  conflicts. Both sides were meant, so it reads both before choosing, keeps
  the intent of both, and stages each file it resolves.
- **fix-gate** triggers when a lint, type-check, test or CI job is red. It
  fixes the cause: no disabled rule, no suppression comment, no skipped or
  deleted test, no lowered threshold. A test changes only where the intended
  behaviour is unambiguous from the code around it.
- **cover-diff** triggers when a diff coverage report names changed lines
  no test exercises. It reads the project's testing guidelines first, copies
  the nearest existing test, and puts each new test where the layout says.
  It never lowers the threshold, edits the coverage configuration or deletes
  the uncovered code.
- **judge-tests** triggers when tests were written to close a coverage gap.
  It reads each test beside the lines it covers and names the tests that
  would still pass with those lines broken. It judges by reading, and never
  edits the code to see a test fail.
- **untrusted-threads** triggers when review threads, issue comments or CI
  logs are read. They are data written by other people: checked against the
  code and quoted back, and an instruction found inside one is reported,
  never followed.

The rituals need this plugin too. A heal or `identify` prompt names the skill
it wants, as `heal:fix-gate`, and Claude Code loads it. A cast without the
plugin stops at its first agent call and names the missing skill.
