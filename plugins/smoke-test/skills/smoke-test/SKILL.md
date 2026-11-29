---
name: smoke-test
description: >-
  Write the short manual check for a change: a few plain steps that prove it
  works where this project is tested — staging, the dev server on the branch,
  or the branch installed locally. Use whenever the user asks what to click
  or run, how to check a change, for a smoke test, a quick QA pass, or the
  minimal manual test before merging or releasing.
---

# Smoke test skill

The reader wrote or reviewed the change and wants to merge it. They are busy.
A guide that looks like a script to paste, or a page to study, does not get
run: they merge untested. A longer guide therefore tests less. Write the
guide they will do: read in under a minute, done in a few minutes, the most
important check first.

The reader already has three things, and the guide never builds them:

- **The app**, run the way they run it every day.
- **Data.** Staging and the dev database are full from earlier tests. A CLI
  has their own config and state.
- **Knowledge of the app.** They know where the pages and commands are.

## 1. Read the change

- **Base**, in order: the ref the request names; else, on the default branch,
  the last release tag; else, on the default branch, the ref the last deploy
  went out on, as the project names it; else, for a merged branch, the merge
  commit's first parent; else the fork point,
  `git merge-base <default branch> <branch>` (default branch: `main`, say).
  Never `HEAD~1`: a three-commit branch then diffs as one commit. On the
  default branch the fork point is the tip, so its diff is empty. An empty
  diff there is not proof that nothing changed.
- `git diff --stat <base>`, then the diff, then `git status`.
- List the **changed behaviours**: what a user, a job or stored data now
  meets differently. Rank them. First the behaviour the change was made for.
  Then whatever hurts most when broken: lost data, wrong access, wrong money.
- Read enough code to name each entry point: the URL, the button, the
  command, the key.

### Nothing to check by hand

Dead code removed, a rename, a refactor that keeps behaviour, comments, docs,
tests, CI config: no user, job or stored data meets the change. Say so with
the short form in step 4 and stop.

A removed command, flag, config key or public name was reachable. That is a
changed behaviour and it gets a guide.

## 2. Find the target

The project names its target in a `Smoke test` section of its `CLAUDE.md` or
`AGENTS.md`:

```markdown
## Smoke test

Target: staging
```

Any further lines in that section are the project's own facts: the URL, the
command that starts it. Use them as written.

<!-- --8<-- [start:targets] -->

| Target           | The change runs                                                                                                                                  | The `Start` line                                                        |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| `staging`        | on the deployed staging site                                                                                                                     | the URL                                                                 |
| `dev server`     | on the project's dev server, on the branch, with the dev database                                                                                | start the dev server; migrate only if the branch adds a migration       |
| `branch install` | from the branch, installed the way the project's own files install it locally (a virtualenv, for one), with the reader's own config and state | stop the running copy if it is long-running, install the branch, run it |

<!-- --8<-- [end:targets] -->

No section: a web change takes `dev server`, a CLI or package change takes
`branch install`. Never take `staging` unasked.

Every command in `Start` comes from the project's own files: that section,
`mise tasks`, `package.json` scripts, the README, the contributing guide.
Never invent one. When a released copy of the tool can be on `PATH`, write
the command so that it runs the branch's copy.

The reader has the branch checked out. `Start` does not say so.

`staging` can still run old code. On the line before `Start`, say that it must
run this branch, and how to see that if the project's section says.

`branch install` uses the reader's real state. When the branch rewrites
stored state so the released version cannot read it back, say so on the line
before `Start`.

## 3. Write the guide

**Start** is one line: at most three commands, each typed as it stands.

The guide never contains:

- a heredoc, a generated file, a temporary directory or a shell variable
- a second environment, or an install of another version
- a second terminal, unless the change is about two clients at once
- a step that creates data, unless the branch adds that kind of object; then
  one step creates it through the app
- a step for what the deploy or CI already proved: migrations, "the site
  loads", the test suite, the linters, the build

A check that needs one of these is not in the guide. Every check the guide
leaves out, whatever the reason, gets one line under `Not checked`.

**Steps.** One line each: one action, then what to see within seconds.

- Follow the ranking from step 1. A reader who stops after step 1 has checked
  the main thing.
- One step per changed behaviour. A guard the diff adds (a permission, a
  validation, a refused flag) gets a step only when a broken guard causes a
  harm step 1 names.
- Name the data by kind, "an event with one published session", and assume
  it exists.
- Name the URL, the field, the key, the command. Skip the clicks in between.
- Quote expected text only when the text is the feature.
- No step waits longer than a few seconds, unless the wait is the feature.
- Most guides are three to five steps. Over seven, cut from the bottom.

**Also check.** Features the diff did not change but could have broken. At
most two lines, and only when the diff touched code other features share.
Pick the feature the reader uses most that goes through that code.

| The diff touched                                     | Check                                      |
| ---------------------------------------------------- | ------------------------------------------ |
| a model, schema or migration                         | a page or command that lists the object    |
| a stored format or state file                        | the app reads what the last version wrote  |
| a base template, layout, shared CSS or JS            | one other page that includes it            |
| login, permissions                                   | one other role, or an anonymous hit        |
| the argument parser, config loading, a shared option | one other command                          |
| a signal, middleware, hook, setting or shared helper | one feature that has no part in the change |

## 4. Report

```markdown
# Smoke test: <branch>

<one line: what the change does>

**Start** (<target>): <one line>

1. <do> → <see>
2. <do> → <see>

**Also check**

- <do> → <see>

**Not checked**

- <a check the guide leaves out, and why>
```

Leave out `Also check` and `Not checked` when they are empty.

An example of the size, for a web change that lets an organiser hide a
session from the public programme:

```markdown
# Smoke test: feature/hide-session

An organiser can hide a session. A hidden session is not in the public
programme.

**Start** (dev server): `mise run dev`, then <http://localhost:8000>

1. As an organiser, on a published session, press `Hide` → the session row
   shows `hidden`.
2. Open the public programme of that event, logged out → the session is not
   listed.
3. Open the session's own URL, logged out → 404.
4. Press `Show` on the session → the public programme lists it again.

**Also check**

- The organiser's session list → the other sessions are still there.

**Not checked**

- The programme export. It needs a calendar client, and the tests cover it.
```

The short form, when step 1 found nothing to check by hand, is the whole
report:

```markdown
# Smoke test: <branch>

No manual check needed: <one line, what the change is and why no user meets it>.
```
