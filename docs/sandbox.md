# Sandbox

[Agents](agents.md#the-sandbox-is-the-only-boundary) says why the sandbox is
the only boundary. This page says what that sandbox must allow, what it must
deny, and what the forge token may do. A profile written for everyday work
with an agent allows much more than a cast needs, so give the casts a profile
of their own.

The lists are for a project on GitHub that runs its tasks through mise. Change
the forge host and the package registries to match yours.

## What a cast writes

Allow writes to these paths and to nothing else.

| path                    | who writes it                                           |
| ----------------------- | ------------------------------------------------------- |
| the checkout            | git and the agent                                       |
| `~/.local/state/vekna`  | vekna: the daemon's log, the history of casts, and the [worktrees](configuration.md#worktrees) a `heal.pr` runs in |
| `~/.claude`, `~/.claude.json` | Claude Code: transcripts, session state, its login |
| `/tmp`                  | every tool                                              |
| the caches of your tools | the gate and `prepare`: `~/.cache`, `~/.local/share/mise`, `~/.local/state/mise` |

## What stays read-only

A file that a program reads when it starts is a way out of the sandbox: the
agent writes it during the cast, and the program obeys it later, outside. Deny
writes to these, inside the paths allowed above:

- Claude Code's settings, hooks, skills, plugins, agents, commands and
  `CLAUDE.md` under `~/.claude`. A hook is a command that runs in your next
  session.
- Claude Code's memory, `~/.claude/projects/*/memory`. Your next session
  reads it as its own notes.
- The same files in the checkout: `.claude/settings.json` and
  `.claude/settings.local.json`.

Everything outside the allowed paths is read-only already. Check that this
holds for:

- `~/.config/vekna/config.toml`, which names the modules a cast imports and
  the commands `prepare` runs
- `~/.config/gh` or `~/.config/glab-cli`, and `~/.gitconfig`, which names the
  credential helper
- `~/.config/mise`, your shell's startup files and `.git/hooks`
- the sandbox's own profile

A profile that allows writes to all of `~/.config` fails on most of these.

## What stays unreadable

Deny reads of every credential the cast does not use: ssh keys, cloud
provider credentials, `~/.netrc`, package registry tokens, and any token kept
beside vekna's config. A cast pushes over https, so it never needs an ssh
key.

Two credentials must stay readable: the forge token, because the ritual's own
`gh` or `glab` calls run in the same sandbox as the agent, and Claude Code's
login. [The forge token](#the-forge-token) says how to make the first one
worth little. A cast that signs its commits also needs `~/.gnupg`; set
`sign_commits = false` to keep that unreadable too.

## Hosts

| host                                   | for                                   |
| -------------------------------------- | ------------------------------------- |
| `github.com`, `api.github.com`         | fetch, push and every forge call      |
| `api.anthropic.com`, `claude.ai`, `platform.claude.com` | the agent and its login |
| the registries your tasks download from | `prepare` and the gate, for example `pypi.org` and `files.pythonhosted.org` |

On GitLab the first row is your GitLab host.

Allow no host that takes an upload from anyone: object storage
(`*.amazonaws.com`, `storage.googleapis.com`), paste sites and file drops.
The agent can read the repository and the forge token, and such a host is
where it would send them. The forge takes uploads too, and no host rule can
stop that; the token's scope does.

## Commands

A cast runs `git`, `gh` or `glab`, `mise` and `claude`, and whatever your
tasks run. The ritual itself calls `git merge`, `git push`, `gh api`,
`gh pr comment` and `gh issue create`, so a profile that denies those
commands and enforces the denial on child processes stops the cast. A list of
denied commands is no boundary for an agent with a shell; leave it out of the
cast's profile and rely on the paths, the hosts and the token.

## The forge token

The agent can read the forge token, so the token decides what a hijacked
agent can do on the forge. The token `gh auth login` makes carries the whole
`repo` scope for every repository you can reach, and often `gist` and
`workflow`. Give the casts a fine-grained personal access token instead,
limited to the repositories they work:

| permission      | access         | for                                              |
| --------------- | -------------- | ------------------------------------------------ |
| Metadata        | read           | every call                                       |
| Contents        | read and write | pushing the branch                               |
| Pull requests   | read and write | listing, comments, threads, labels, the pull request `heal.main` opens |
| Issues          | read and write | `identify` and `labels`: issues, labels, sub-issues |
| Checks          | read           | the checks on a branch                           |
| Actions         | read and write | the log of a failed job, and running it again    |

Grant nothing else: no administration, no secrets, no workflows, no gists. A
project that casts only the heal rituals can drop Issues to read.

Hand the token to the cast in `GH_TOKEN`. `gh` prefers it to the stored
login, and git gets it through the `gh` credential helper that
[the remote](configuration.md#the-remote) sets up.

On GitLab, use a project access token with the Developer role and the `api`
and `write_repository` scopes, in `GITLAB_TOKEN`.

## The base branch

Protect the base branch on the forge. A token that can push a pull request's
branch can push `main` as well, and nothing in the sandbox tells the two
apart. On GitHub, add a ruleset or a branch protection rule that requires a
pull request and blocks force pushes. On GitLab, protect the branch and allow
no one to push to it. A ritual never pushes the base branch, so the rule
costs a cast nothing.

## An example profile for fence

For [fence](https://github.com/fencesandbox/fence) on Linux. Save it as
`~/.config/fence/cast.jsonc`:

```json
{
  "allowPty": true,
  "network": {
    "allowedDomains": [
      "github.com",
      "api.github.com",
      "api.anthropic.com",
      "claude.ai",
      "platform.claude.com",
      "pypi.org",
      "files.pythonhosted.org"
    ]
  },
  "filesystem": {
    "allowWrite": [
      ".",
      "/tmp",
      "~/.local/state/vekna/**",
      "~/.claude/**",
      "~/.claude.json",
      "~/.cache/**",
      "~/.local/share/mise/**",
      "~/.local/state/mise/**"
    ],
    "denyWrite": [
      "~/.claude/settings.json",
      "~/.claude/settings.local.json",
      "~/.claude/CLAUDE.md",
      "~/.claude/hooks",
      "~/.claude/skills",
      "~/.claude/plugins",
      "~/.claude/agents",
      "~/.claude/commands",
      "~/.claude/projects/*/memory",
      "**/.claude/settings.json",
      "**/.claude/settings.local.json"
    ],
    "denyRead": [
      "~/.ssh/id_*",
      "~/.ssh/*.pem",
      "~/.gnupg/**",
      "~/.aws/**",
      "~/.config/gcloud/**",
      "~/.kube/**",
      "~/.docker/**",
      "~/.netrc",
      "~/.pypirc",
      "~/.git-credentials"
    ]
  }
}
```

Cast under it, with the token from above:

```bash
GH_TOKEN=<the fine-grained token> \
  fence --settings ~/.config/fence/cast.jsonc -- vekna cast heal.this
```

Four things to know about it:

- fence resolves a pattern when it starts, so a rule protects only a file
  that already exists. Create an empty `~/.claude/settings.local.json`
  before the first cast, or the agent can create one.
- The profile hides `~/.gnupg`, so the project must set
  `sign_commits = false`.
- A `heal.pr` that `heal.mine` queues runs under the vekna daemon, not under
  your command. The daemon must run inside the sandbox too; one that systemd
  starts does not.
- The two registry hosts are what this project's `prepare` and gate download
  from. Replace them with yours.

To check the profile, try the write a cast must not make:

```bash
fence --settings ~/.config/fence/cast.jsonc -c 'echo "{}" > ~/.claude/settings.json'
```

It must fail.

## What a profile cannot close

- The agent can use the forge token for anything the token allows. A narrow
  token and a protected base branch bound the damage; they do not remove it.
- Claude Code rewrites `~/.claude.json` while it runs, so the file stays
  writable, and it also lists the MCP servers your next session starts. Read
  its `mcpServers` entries after a cast you do not trust.
- A change the agent makes in the checkout is pushed for review, and review
  is the check on it. That includes `mise.toml` and `.vekna.toml`.
