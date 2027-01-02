# cabinet

A cabinet is two things. It is the cupboard in the study where the tome and
the instruments are kept, and it is the body of people who do the work of
keeping a house in order. This repository is both.

**The tome** is a set of [vekna](https://vekna.fancysnake.dev) rituals for
pull request and issue maintenance, installed as a package and cast from any
repository on GitHub or GitLab, hosted or self-hosted. A pull request left open
overnight drifts: the base moves under it, CI goes red, a reviewer's questions
sit unanswered. A backlog drifts too: issues pile up untyped, unsized and
unlinked. The rituals do those chores, and each one is an ordinary program
whose loop, branches and stopping condition are code you can read. The agent
is handed one task at a time: see [Agents](agents.md).

**The cabinet** is a Claude Code plugin marketplace of skills for the chores
around a repository that are not worth a ritual: filing an issue that will
still make sense in six months, cutting a release with a changelog someone can
act on. They run inside the agent session you already have open.

## The rituals

Each is filed under a school of magic, the way a spellbook is.

- **`heal.mine`**, **`heal.pr`**, **`heal.this`** (Evocation): to take your
  pull requests as far as they go, `heal.mine` each in a worktree of
  its own, or with `--plan-only true` to see what each needs next.
- **`heal.main`** (Evocation): to fix a red base on a branch and open a pull
  request for it.
- **`merge`** (Transmutation): to merge the base into a branch that is behind
  it.
- **`fabricate`** (Transmutation): to have an issue planned, approve the plan,
  and get a pull request that closes it.
- **`ci`** (Abjuration): to rerun, fix or cover your branch's red CI jobs.
- **`answer`** (Enchantment): to work through the review threads on your
  branch with you.
- **`review`** (Divination): to post the quality review on your branch.
- **`guide`** (Divination): to post the manual smoke test on a branch with
  nothing else to do.
- **`identify`** (Divination): when your backlog has piled up unrefined.
- **`labels`**, **`labels.heal`**, **`labels.identify`** (Conjuration): once,
  to set a project up.

[Rituals](rituals.md) has each one in full, with its flags.

## The skills

--8<-- "README.md:plugins"

[Plugins](plugins.md) has what each does, step by step.

## Install

### The tome

cabinet is not on PyPI; it installs from its
[releases](https://github.com/fancysnake/cabinet/releases) into the repository
that wants the rituals:

--8<-- "README.md:install"

Then a `.vekna.toml` names the rituals and tells them what the repository is:

--8<-- "README.md:vekna-toml"

Every `[cabinet]` key has a default; [Configuration](configuration.md) lists
them all.

--8<-- "README.md:heal-skills"

The heal rituals run in a pooled worktree, which vekna makes once per
repository:

```bash
vekna altar init
```

With that in place:

```bash
vekna cast labels
vekna cast heal.mine
```

### The cabinet

The skills come from the marketplace in this repository; [Plugins](plugins.md)
has the two commands that add it and install a skill, and what each one does.

## Where to go next

- [Rituals](rituals.md) — what each one does, its flags, and loading only some
  of them.
- [Configuration](configuration.md) — the `[cabinet]` section, the review
  skill, and the remote.
- [Agents](agents.md) — what an agent may and may not do during a cast. Worth
  reading before the first unattended one.
- [Sandbox](sandbox.md) — the paths, hosts and forge token a cast needs, with
  an example profile.
- [Plugins](plugins.md) — the skills, what triggers each, and what it needs.
- [Architecture](architecture.md) — the layout, for anyone sending a patch.
- [Changelog](changelog.md) — what each release changed.
