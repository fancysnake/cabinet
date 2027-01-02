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
| the session folders of `~/.claude`, and `~/.claude.json` | Claude Code: transcripts, session state, its login |
| `/tmp`                  | every tool                                              |
| the caches of your tools | the gate and `prepare`: `~/.cache`, `~/.local/share/mise`, `~/.local/state/mise` |

Open only the folders Claude Code writes during a session: `projects`,
`session-env`, `sessions`, `shell-snapshots`, `file-history`, `plans`, `debug`,
`telemetry`, `paste-cache` and the file `history.jsonl`. Do not open `~/.claude`
as a whole. It also holds settings, hooks, skills, plugins, `CLAUDE.md` and any
script a setting points at, such as a status-line script. A file that a later
Claude Code version adds there would be writable too.

## What stays read-only

A file that a program reads when it starts is a way out of the sandbox: the
agent writes it during the cast, and the program obeys it later, outside. Deny
writes to these, inside the paths allowed above:

- Claude Code's memory, `~/.claude/projects/*/memory`. Your next session
  reads it as its own notes.
- The same files in the checkout: `.claude/settings.json` and
  `.claude/settings.local.json`.
- Git's hook folder and settings file in the checkout, `.git/hooks` and
  `.git/config`. A hook runs at your next commit, and a setting such as
  `core.fsmonitor` names a program that git runs. fence denies both writes on
  its own; with another sandbox, deny them. A checkout of a remote branch
  tries to write tracking information to `.git/config`. Where the file is
  read-only, git prints an error and the checkout still succeeds.

Everything outside the allowed paths is read-only already. Check that this
holds for:

- the rest of `~/.claude`: settings, hooks, skills, plugins, agents, commands,
  `CLAUDE.md` and any script a setting points at. A hook is a command that
  runs in your next session.
- `~/.config/vekna/config.toml`, which names the modules a cast imports and
  the commands `prepare` runs
- `~/.gitconfig`, which names the credential helper
- `~/.config/mise` and your shell's startup files
- the sandbox's own profile

A profile that allows writes to all of `~/.config` fails on most of these.

## What stays unreadable

Deny reads of every credential the cast does not use: ssh keys, cloud
provider credentials, `~/.netrc`, package registry tokens, and any token kept
beside vekna's config. This includes the login that `gh auth login` or
`glab auth login` saved in `~/.config/gh` or `~/.config/glab-cli`: it carries
the whole `repo` scope, and the agent can read it. A cast pushes over https,
so it never needs an ssh key.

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
where it would send them. The hosts the cast needs take uploads too.
[What a profile cannot close](#what-a-profile-cannot-close) says why.

## Commands

A cast runs `git`, `gh` or `glab`, `mise` and `claude`, and whatever your
tasks run. The ritual itself runs `git` and `gh` or `glab` subcommands, so a
profile that denies those commands and enforces the denial on child processes
stops the cast. A list of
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
| Pull requests   | read and write | listing, comments, threads, labels, the pull request `heal.main` or `fabricate` opens |
| Issues          | read and write | `identify`, `labels` and `fabricate`: issues, labels, sub-issues |
| Checks          | read           | the checks on a branch                           |
| Actions         | read and write | the log of a failed job, and running it again    |

Grant nothing else: no administration, no secrets, no workflows, no gists. A
project that casts only the heal rituals can drop Issues to read.

Hand the token to the cast in `GH_TOKEN`, and point `GH_CONFIG_DIR` at an
empty folder, for example `~/.config/gh-cast`. `gh` then has no saved login
to read, and the profile below denies reads of the real one. git gets the
token through the `gh` credential helper that
[the remote](configuration.md#the-remote) sets up, and the helper takes it
from `GH_TOKEN`.

On GitLab, use a personal access token with the `api` and `write_repository`
scopes and an expiry date, in `GITLAB_TOKEN`, and point `GLAB_CONFIG_DIR` at
an empty folder. Do not use a project access token. It acts as a separate bot
user, and the rituals list the merge requests created by you and mark the
notes that are yours by your user id, so a bot sees none of your merge
requests. A personal access token reaches every project you can reach; GitLab
has no narrower token that keeps your identity.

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
      "~/.claude/projects/**",
      "~/.claude/session-env/**",
      "~/.claude/sessions/**",
      "~/.claude/shell-snapshots/**",
      "~/.claude/file-history/**",
      "~/.claude/plans/**",
      "~/.claude/debug/**",
      "~/.claude/telemetry/**",
      "~/.claude/paste-cache/**",
      "~/.claude/history.jsonl",
      "~/.claude.json",
      "~/.cache/**",
      "~/.local/share/mise/**",
      "~/.local/state/mise/**"
    ],
    "denyWrite": [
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
      "~/.config/gh/**",
      "~/.config/glab-cli/**",
      "~/.netrc",
      "~/.pypirc",
      "~/.git-credentials"
    ]
  }
}
```

Cast under it, with the token from above:

```bash
mkdir -p ~/.config/gh-cast
GH_CONFIG_DIR=~/.config/gh-cast GH_TOKEN=<the fine-grained token> \
  fence --settings ~/.config/fence/cast.jsonc -- vekna cast heal.this
```

Two things to know about it:

- fence resolves each path when it starts, and a path that does not exist
  then is not covered. This holds for a `denyWrite` rule, so the agent can
  create a denied path that is missing. It also holds for the paths in
  `allowWrite`, so create them all before the first cast. Create every denied
  path in the checkout too:

  ```bash
  mkdir -p .claude
  touch .claude/settings.local.json
  [ -e .claude/settings.json ] || echo '{}' > .claude/settings.json
  ```

  Do the same for the memory folder of each project that already has a
  transcript: `~/.claude/projects/<project>/memory`. A project or a worktree
  that first appears after fence starts has none, and its checkout settings
  and memory stay writable. A `heal.pr` makes such a worktree.
- A `heal.pr` that `heal.mine` queues runs under the vekna daemon, not under
  your command. The daemon must run inside the sandbox too; one that systemd
  starts does not.

To check the profile, try the write a cast must not make:

```bash
fence --settings ~/.config/fence/cast.jsonc -c 'echo "{}" > ~/.claude/settings.json'
```

It must fail.

## What a profile cannot close

- The agent can use the forge token for anything the token allows. A narrow
  token and a protected base branch bound the damage; they do not remove it.
- Every host the cast needs takes uploads. The agent can push to the forge,
  or send data through the AI provider's API, with a token that an attacker
  gives it. The scope of your token does not apply to that token. A host list
  can only leave out the hosts the cast does not need.
- The mise folders stay writable, because `prepare` installs tools there. The
  agent can replace a shim or an installed program, and the next shell that
  you open outside the sandbox runs it. A build cache under `~/.cache` can
  carry the same risk. Install the tools before the cast, and take the mise
  folders out of `allowWrite`, if your project lets you.
- Claude Code rewrites `~/.claude.json` while it runs, so the file stays
  writable, and it also lists the MCP servers your next session starts. Read
  its `mcpServers` entries after a cast you do not trust.
- A change the agent makes in the checkout is pushed for review, and review
  is the check on it. That includes `mise.toml` and `.vekna.toml`.
