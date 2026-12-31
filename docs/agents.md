# Agents

Every agent call in a ritual is one task: resolve this conflict, make this
gate green, write tests for these lines, answer this thread. A task has one
goal and one check, and the ritual runs the check when the agent stops. After a
repair call, the check is a re-run of the gate or job. A CI job with no local
command has nothing to re-run: its fix is committed as the agent left it, and
the next CI run is the first check. After any other call,
the check is that the ritual can read the answer: an answer it cannot read sets
the work aside, and one it can read is acted on or posted. A task has no size
limit: a one-line conflict is a task, and so is a gate with forty failures.

Cabinet splits work by job, not by size. The jobs are `plan`, `build`,
`review`, `fix` and `doc`. Each is a separate call with its own model and
tools: see the [field rules](#field-rules).

Every agent has a shell, and cabinet denies it no command.

## The sandbox is the only boundary

A shell can run anything: `mise exec` or `sh -c` gets round any list of
command prefixes. Nothing bounds paths either: `Read`, `Grep` and `Glob` reach
any file the user can read. The prompts that carry other people's text
(review threads, issue bodies) fence it as untrusted and ask the agent to stay
in the repository, but a prompt is an instruction, and the text it fences is
written by other people.

Before a prompt is built, the ritual removes two kinds of that text:

- **Hidden text**, from every prompt that carries a thread or an issue: an
  HTML comment, which the forge's page does not show, and on GitHub a comment
  somebody hid.
- **A stranger's text**, from the two agents nobody attends. The review agent
  gets only the comments that you, a bot or a collaborator wrote. `identify`
  gets only the issues that one of those opened. A bot is an app, where the
  forge says so, or a login in `bots`. A collaborator is someone who can write
  to the repository: on GitHub, a user with admin or write permission, asked
  for once per author, and on GitLab a project member at Developer or above.
  Where the forge will not say, the author counts as a stranger. The report
  says how many comments or issues were left out.

The triage in `answer` is attended, so its agent still reads every author's
threads, and you get a card for each. The log of a CI job goes to its agent
whole: a log has no author, and the forge shows all of it.

The filter makes the text shorter and does not make it safe. A collaborator's
account can be taken over, and visible text can carry an instruction too.

The sandbox the cast runs in, such as
[fence](https://github.com/fencesandbox/fence), is what bounds both the paths an
agent reaches and the commands it runs. Run every cast, attended or not, inside one.
[Sandbox](sandbox.md) lists what it must allow and deny, and what the forge
token may do.

## Permission modes

A cast is attended unless it runs under `vekna cast --unattended`. Attended,
the mode is `auto`, with somebody there to be asked. Unattended, every agent
call runs under Claude's `dontAsk` permission mode, so a cast at 3am never
hangs on a prompt. A cron job must pass `--unattended`, or its agents run in
`auto` with nobody to answer.

## Field rules

Every agent call names its job, and the job picks the model and the tools.

| job    | what the call does                              | default  | tools  |
| ------ | ----------------------------------------------- | -------- | ------ |
| plan   | verifies a bug, plans, checks issues against code, reads review threads for triage | `opus`   | shell  |
| build  | implements a plan or a feature                  | `opus`   | edit   |
| review | judges a branch, or the tests written for a coverage gap | `opus`   | shell  |
| fix    | resolves conflicts, repairs a gate or a CI job, closes a coverage gap, rewrites the tests the judge failed, works triaged threads | `sonnet` | edit   |
| doc    | writes from the branch: the smoke-test guide    | `sonnet` | shell  |

`shell` means `Read`, `Grep`, `Glob` and `Bash`; `edit` adds `Edit`, `Write`
and `MultiEdit`. A `shell` job gets no edit tools, but it is not read-only: its
shell writes. A job limits which tools the agent holds, never which paths they
touch, so it is no substitute for the sandbox.

No ritual runs `build` yet. Set a model per job under
`[cabinet.agent.models]`; `effort` stays one setting for every job:

```toml
[cabinet.agent.models]
fix = "opus"
```

### Escalation

A `fix` call moves from the `fix` model to the `escalated` model, `opus` by
default, when the problem is big or the step is retrying:

| signal         | escalates at                                   | used by                              |
| -------------- | ---------------------------------------------- | ------------------------------------ |
| conflicts      | 5 files left conflicted by the merge           | merge: resolving conflicts           |
| failing checks | 3 red checks still to work on the branch       | every gate repair, a CI job's fix    |
| open threads   | 10 review threads open on the pull request     | answer: working the triaged threads  |
| retry          | the step already spent an attempt              | resolving conflicts, every gate repair |

A retry continues the same agent session on the stronger model, so the agent
still remembers the attempt that failed. The thresholds are fixed. Only `fix`
escalates: the other jobs a ritual runs start on `opus` already. Set
`escalated` to the `fix` model to turn escalation off.

## What the ritual owns

The ritual commits, pushes and runs the long tasks, and makes every forge
call through vekna's `shell` medium in the `links` adapters, including
`identify`'s labels, sub-issues and links. Its agent reads the backlog and
hands back what each issue is, and the ritual puts that on. After every
repair attempt the ritual re-runs the task the runner named as broken and
hands the agent the output. The prompt tells the agent all this.

## `may_not_run`

An agent that runs one test file, or one linter over one file, before it
stops makes an attempt more likely to count. An agent that runs a sweep
spends minutes on an answer the ritual is about to give it. So the prompt
names the long tasks and asks the agent to leave them alone: the project's
`gate`, `coverage` and `fast_coverage`, and every prefix in `may_not_run`:

```toml
[cabinet.agent]
may_not_run = ["mise run lint:py", "mise run test:py"]
```

The list is advice in the prompt, not a lock.
