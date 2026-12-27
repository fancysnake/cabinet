"""What one repository tells the rituals about itself.

Read from the `[cabinet]` table vekna merges for the repository, validated
at the boundary so a misspelled key dies before a branch is checked out. The
values are strings: a task name is only tested by running it.
"""

from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Annotated, Literal, assert_never

from pydantic import BaseModel, ConfigDict, Field, field_validator
from vekna.lexicon import RitualError

from cabinet.pacts.agent import Job

Forge = Literal["github", "gitlab"]
Effort = Literal["low", "medium", "high", "xhigh", "max"]


class ConfigError(RitualError):
    pass


# One label as the forge should hold it. The colour is a hex triplet without
# the hash; each forge spells it its own way.
class LabelSpec(BaseModel):
    name: str
    color: str
    description: str


# A label exists only to stop a ritual repeating something it put on the pull
# request. A fact that goes away once it is fixed (a conflict, a red check)
# needs none.
class Labels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # This branch has had its review. Inline review comments are invisible to a
    # listing, so a label is what a step can see — and a label is something
    # you can take off, which is how you ask for the review again.
    reviewed: str = "pr::thermo"
    # Hands off. Read at the listing and nowhere else, so a branch wearing it is
    # never taken, never touched, never reported on.
    wait: str = "pr::wait"
    # The guide was posted; remove to ask for it again.
    qa: str = "v:guide:done"
    # The answer task left no review thread open. Only for you to read: the
    # threads decide whether there is answering to do, so the task takes it
    # off when it starts and puts it back when it ends with none open.
    answered: str = "v:answer:done"

    # Every label `heal` reads or puts on, with what it means, for the forge.
    def conjured(self) -> list[LabelSpec]:
        return [
            LabelSpec(
                name=self.reviewed,
                color="0e8a16",
                description="A quality review was posted; remove to ask again",
            ),
            LabelSpec(
                name=self.wait,
                color="d93f0b",
                description="Hands off: the rituals leave this one alone",
            ),
            LabelSpec(
                name=self.qa,
                color="c5def5",
                description="The smoke-test guide was posted; remove to ask again",
            ),
            LabelSpec(
                name=self.answered,
                color="bfdadc",
                description="Every review thread was answered and settled",
            ),
        ]


# What a label ritual leaves behind: every label it made or refreshed.
class Labelled(BaseModel):
    names: list[str]


# One CI job the rituals may fix. A job listed bare is still one whose red
# makes a `ci` todo.
class CiJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Red here is missing coverage; its summary may name the patch coverage
    # ("96.84% of diff hit"). Fixed by the coverage loop, which measures with
    # `gate` and `fast` where they are set and the project's own coverage
    # commands where they are not.
    covering: bool = False
    # Red here may be a flake: run it again once before anything is fixed.
    rerun: bool = False
    # The command that reproduces the job here. Empty is a job nothing runs
    # locally: the agent gets one attempt from the log, and the next CI run is
    # the check.
    gate: str = ""
    # The narrower command re-run between repair rounds; empty is `gate`.
    fast: str = ""


def _jobs() -> dict[str, CiJob]:
    return {"checks": CiJob(), "test": CiJob(), "codecov/patch": CiJob(covering=True)}


# The CI jobs the rituals read, keyed by a prefix of the check's name as the
# forge reports it. A check no key matches is not the rituals' business.
class Ci(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jobs: dict[str, CiJob] = Field(default_factory=_jobs)

    # The key a check belongs to: the longest it starts with, so
    # `codecov/patch` beats `codecov/` for the check both would match.
    def key(self, check: str) -> str | None:
        keys = [key for key in self.jobs if check.startswith(key)]
        return max(keys, key=len) if keys else None


# The Claude model each job runs on.
class Models(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: str = "opus"
    build: str = "opus"
    review: str = "opus"
    fix: str = "sonnet"
    doc: str = "sonnet"
    # Where a `fix` goes when the problem is big or its first attempt did not
    # take. Only `fix` escalates: the other jobs a ritual runs start on the
    # stronger model already.
    escalated: str = "opus"

    def of(self, job: Job, *, escalated: bool = False) -> str:
        match job:
            case "plan":
                return self.plan
            case "build":
                return self.build
            case "review":
                return self.review
            case "fix":
                return self.escalated if escalated else self.fix
            case "doc":
                return self.doc
            case _:
                assert_never(job)


class Agent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    models: Models = Models()
    effort: Effort = "high"
    # Zero is unbounded; the SDK's own default.
    max_turns: Annotated[int, Field(ge=0)] = 0
    # The repository's own slow tasks, a full e2e suite, say. The prompt names
    # them beside the gate and the coverage commands, so an agent checks
    # itself with something narrower. Advice, not a lock.
    may_not_run: list[str] = []


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    forge: Forge = "github"
    base: str = "main"
    # The branch `heal.main` fixes a red base on. `{sha}` is the base's head
    # as it was fetched, so a branch an earlier fix left behind never has the
    # name of the next one, and an open pull request on any branch of this
    # shape is a fix already under way.
    main_fix_branch: str = "fix/main-{sha}"
    # Pushed to and fetched from by name. Must be https with the forge CLI as
    # its credential helper: a command under a cast has no terminal for ssh to
    # ask a passphrase on.
    remote: str = "origin"
    gate: str = "mise run pr-fix"
    coverage: str = "mise run diff-cover"
    # The same measurement without the slow suites, re-run between repair
    # rounds. The full one runs once more at the end and is what counts.
    fast_coverage: str = "mise run test:py:cov:diff"
    # Off for a repository whose commits are signed with a key nobody can
    # unlock at 3am: the commit then runs with `commit.gpgsign=false`.
    sign_commits: bool = True
    review_skill: str = "~/.claude/skills/thermo-nuclear-code-quality-review/SKILL.md"
    review_title: str = "Thermo-nuclear code quality review"
    # The skill file `identify` has the agent read once, at the top of its
    # session: what the types and sizes mean and how issues are linked.
    identify_skill: str = "~/.claude/skills/issues/SKILL.md"
    # The skill file the guide task has its agent follow: the manual check a
    # person runs before the branch merges.
    smoke_skill: str = "~/.claude/skills/smoke-test/SKILL.md"
    # Logins whose review threads `answer` resolves after replying, beside
    # yours and the ones the forge says an app opened. GitLab never says so:
    # there every bot is named here.
    bots: list[str] = []
    # Each drafted reply is put to you before `answer` posts it, and
    # redrafted until you take it.
    approve_replies: bool = False
    # Shell patterns of file paths. `answer` takes a proposed fix unasked when
    # every file it would change matches one; `*` crosses `/`, so `*.py` is
    # every Python file.
    agree_fixes: list[str] = []
    labels: Labels = Labels()
    ci: Ci = Ci()
    agent: Agent = Agent()

    # Exactly one: `fixes_main` splits the name on it, so a second would make a
    # branch of the template its own listing never recognises.
    @field_validator("main_fix_branch")
    @classmethod
    def _one_sha(cls, template: str) -> str:
        if template.count("{sha}") != 1:
            msg = "must hold {sha} exactly once"
            raise ValueError(msg)
        return template

    def fix_branch(self, sha: str) -> str:
        return self.main_fix_branch.replace("{sha}", sha)

    # Whether `branch` is a fix branch for some head of the base.
    def fixes_main(self, branch: str) -> bool:
        before, _, after = self.main_fix_branch.partition("{sha}")
        return (
            len(branch) > len(before) + len(after)
            and branch.startswith(before)
            and branch.endswith(after)
        )

    # Whether a fix changing `files` is taken unasked. One changing no file
    # is asked: nothing says what it would touch. So is a path that is absolute
    # or climbs with `..`: `docs/../mise.toml` matches `docs/*`.
    def agrees(self, files: list[str]) -> bool:
        return bool(files) and all(
            not (path := PurePosixPath(file)).is_absolute()
            and ".." not in path.parts
            and any(fnmatchcase(file, pattern) for pattern in self.agree_fixes)
            for file in files
        )

    # The long tasks an agent is asked to leave alone: the ones the ritual runs
    # itself as soon as the agent stops, and the project's own slow ones.
    def long_tasks(self) -> list[str]:
        named = (self.gate, self.coverage, self.fast_coverage)
        # A value spelled out: with none, or `None`, its values type as `Any`.
        listed = (*named, *self.agent.may_not_run)
        return list(dict.fromkeys(listed, True))


# The top-level keys each ritual reads, and so the ones checked at its cast.
# The heal rituals share one graph, and one set.
KEYS = frozenset(Project.model_fields)
HEAL_NEEDS = KEYS - {"identify_skill"}
IDENTIFY_NEEDS = frozenset({"forge", "identify_skill", "agent"})
LABELS_NEEDS = frozenset({"forge", "labels"})
FORGE_NEEDS = frozenset({"forge"})


# `conjure`'s payload: which labels to make, and on which forge. Its own class
# rather than the `Project` itself: a step owns the class it takes, and the
# project is everybody's.
class Conjure(BaseModel):
    project: Project
    specs: list[LabelSpec]
