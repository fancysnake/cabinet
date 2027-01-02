# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A [vekna](https://vekna.fancysnake.dev) **tome**: pull request and issue
maintenance rituals (`heal.mine`, `heal.this`, `heal.main`, `fabricate`, `merge`, `ci`, `answer`, `review`, `guide`,
`identify`, `labels`, `labels.heal`, `labels.identify`) packaged under `src/cabinet` and cast from other
repositories via `vekna cast <ritual>`. The repo is also a Claude Code plugin
marketplace (`.claude-plugin/marketplace.json`) whose
plugins live under `plugins/<name>/` as skills only, no Python. The heal
plugin's skills are the only copy of the rules the heal rituals give their
agents: a prompt in `src/cabinet/mills/prompts.py` names a skill from
`pacts/agent.py`, and the step passes the same name to the agent call. A new plugin
is an entry there plus a row in README's `plugins` snippet, which `docs/`
includes. `docs/` is the
manual, built by mkdocs-material into <https://cabinet.fancysnake.dev> by
`.github/workflows/site.yml` on every push to `main`; README.md is the front
door and points there. Keep both in step with code and config changes: a new
page needs a `nav` entry in `mkdocs.yml`, and `strict: true` is set there, so
a broken internal link fails both `site:build` and `site:dev`.

## Commands

Python in the `requires-python` range of `pyproject.toml`, via mise; never
call python tools directly, always `mise run`.
`mise.toml` pins the local interpreter to the floor of that range on
purpose — that is where a syntax or stdlib break shows first — and CI's test
matrix covers the rest of the range. black reads the floor from
`requires-python`; mypy and pylint take it from the interpreter. CI's
`versions` job fails when the mise pin leaves the floor.
`mise tasks` lists everything. Task definitions come from the shared
`fancysnake/shared-configs` include in `mise.toml`, so `mise tasks info <task>`
shows what one actually runs.

```bash
mise run fullcheck            # the commit gate: format, lint, deptry, hk, tests + diff coverage
mise run test:unit            # tests/unit  (pure: mills, pacts)
mise run test:int             # tests/integration (links, rituals — via vekna's trial)
mise run test:py              # both
mise run test:unit -- tests/unit/mills/test_pulls.py -k wanted   # one file / one case
mise run lint:py              # every linter (black, ruff, mypy, pylint, vulture, import-linter, codespell, taplo)
mise run lint:mypy            # or lint:ruff, lint:import-linter, ... one at a time
mise run lint:tingle          # advisory: suppression debt vs main; not in fullcheck
mise run site:build           # the docs site; site:dev serves it with live reload
vekna rituals show heal.mine  # draw a ritual's step graph
```

Tests use `pytest -n auto`; `.env.test` is loaded for test and mypy tasks.
The pre-commit hook (`hk`, installed by the mise enter hook) runs black,
ruff, codespell, taplo, yamllint, actionlint on staged files.

## Strictness

mypy runs fully strict including `disallow_any_expr`/`disallow_any_explicit`.
ruff selects `ALL`. tingle
counts every `noqa`, `type: ignore`, `pragma`, `cast`, `Any`, `object`
symbol use and `TODO` as debt against main. Fix the code rather than
suppress; a new suppression needs a comment saying why.

## Architecture: GLIMPSE layers

Layer import rules are enforced by import-linter contracts in `pyproject.toml`
(`mise run lint:import-linter`). Load the `glimpse` skill before adding or
moving modules.

| layer      | holds                                                         | may import               |
| ---------- | ------------------------------------------------------------- | ------------------------ |
| `pacts/`   | pydantic payloads, `Project` config, protocols (forge/scm/tasks/agent/services) | nothing internal |
| `specs.py` | numeric invariants (`BUDGET`, `VERDICT_LINES`, `WHOLE`, `HEAL_STEPS`) | pacts                 |
| `mills/`   | pure logic: `Pulls`, `Backlog`, `Verdicts`, `Prompts`, `Repairs`, `Report`, `Steps` | pacts, specs  |
| `links/`   | adapters: `forge/{github,gitlab}`, `scm/git`, `tasks/mise`, `agent/claude`, `config/vekna_toml` | pacts only; `links/*` subpackages independent of each other |
| `gates/`   | `@step` bodies (`gates/ritual/vekna/{identify,labels}.py`, `heal/` with a module per task) | pacts only            |
| `inits/`   | `Services` binds concrete adapters, `wire()`                   | everything               |
| `rituals/` | one facade per ritual: the `@ritual` entrypoint; `steps.py` imports every step module | layers; nothing imports it back |
| `api.py`   | the public door for other tomes: re-exports only, stable across minor releases | inits, pacts; nothing imports it back |
| `edges/`   | reserved, empty, excluded from coverage                        | nothing                  |

### The services seam

vekna registers a step when it is decorated and routes by payload class, so
nothing constructs a step and nothing can inject into one. Every step reaches
its collaborators through `services()` in `pacts/services.py`: a single slot
filled once by `bind()`. `rituals/__init__.py` and `api.py` both import
`inits/wiring.py`,
which calls `inits.services.wire()` at import, so the slot is bound before any
facade body runs, exactly once. Calling `wire()` from a facade is a bug (each
call discards the previous `Services` caches).

`Services.project(needs)` reads `[cabinet]` through vekna's `config_table`:
the user config and `.vekna.toml` that speak for `Path.cwd()`, merged key by
key. Only the keys in `needs` are checked, and each ritual passes its own set
from `pacts/project.py` (`HEAL_NEEDS`, `IDENTIFY_NEEDS`, ...); a new `Project`
key read outside heal goes in the set of the ritual that reads it.
`forge()` picks GitHub or GitLab from `project.forge`.

### Payloads are the graph

A step returns the next step's payload, or `Done(result)`, and its return
annotation lists every exit; vekna routes by the payload's exact class, so each
class belongs to one step. Every step has a class named for it that adds no
fields, in `pacts/<ritual>.py`, subclassing a carrier: `SetAside(Work)` in
`pacts/heal.py` rebuilds the `Work` from `pacts/healing.py`. Carriers are
`Hop`s (`pacts/hops.py`), and `payload.to(NextStep)` — declared per carrier,
bound to that carrier's own steps — is the one way across. A new step gets a new class; mypy checks every
`return` against the annotation.

### Facades

Each `rituals/<name>.py` wraps a module in `gates/ritual/vekna/` (`heal.mine`, `heal.pr`, `heal.this`, `heal.main`, `fabricate`, `merge`, `ci`, `answer`, `review` and `guide` share the `heal/` package, whose `__init__` imports each task module; a new heal task is a module there).
A step registers when its module is imported, and `rituals/__init__.py` imports
`rituals/steps.py`, which imports all three step modules. So naming any facade
registers the whole graph, and a new step touches no facade (`test_facade.py`
checks that `rituals.steps` holds the three step modules). A facade imports only what its body uses (`mustered`). A ritual's
name is the `@ritual("...")` string, not the module, and holds no `:`: vekna
reserves it for the tome prefix (`vekna cast cabinet:review` when another
tome offers a `review`). A ritual is named for a D&D spell or a heal task, and its facade's docstring opens
with that spell's school (`identify` is Divination). Step names are global across the package, so a new step must not
reuse one already registered under `gates/ritual/vekna/` (`tend` is
heal's).

### Who runs what

Agents (`links/agent/claude.py`) run under `dontAsk` with plain `Bash` for
every job and no deny list: a shell gets round any prefix
list, so the sandbox every cast runs in is the boundary. The prompt names
`Project.long_tasks()` (gate, coverage commands, `project.agent.may_not_run`)
and asks the agent to run narrow checks instead. Every commit, push, long
task run and forge write is the ritual's own, through vekna's `shell` medium
in the `links` adapters. That includes `identify`'s labels, sub-issues and
links — its agent reads the backlog and answers what each issue is, and
`gates/ritual/vekna/identify.py:pin` puts it on.

## Tests

- `tests/unit/`: mills and pacts, plain pytest, no shell.
- `tests/integration/`: vekna's `trial` fixture (pytest plugin from
  `vekna[trial]`) walks steps with a scripted shell (`trial.shell.replies(...)`)
  and agent double. `tests/conftest.py` binds real `Services`, provides
  `project`, `pull`, `work`, `branch`, `here` fixtures and the `gh`/`git`
  command strings steps are expected to issue. `falling.py` swaps in an agent
  that dies, for the abort paths.
- A test asserts on transitions: `trial.walk(step, work.to(Step)) == work.to(Next)`,
  or `== Done(result)`.

## Config that is code

- `.vekna.toml`: this repo casting its rituals on itself; `[cabinet]` keys
  are validated by `pacts/project.py` (extra keys refused). A new setting
  means `Project` + `docs/configuration.md` + `CHANGELOG.md`.
- `CHANGELOG.md` is Keep a Changelog; user-visible changes go under
  `Unreleased`. The `release-bump` plugin skill cuts releases.
- `pyproject.toml` carries the only version. Plugins under `plugins/` are
  unversioned on purpose: a relative-path source in a git marketplace resolves
  to the marketplace commit SHA, so an install tracks the commit and skills
  never need a version bump.
