"""One round of a repair loop: what was run, and what it comes to.

Three loops make the same bargain — run a task, read what it said, and either
move on, give up, or pay for one more attempt. What they measure differs; how
the decision is made does not, so it is made in one place and handed back as
one of the three rulings below.
"""

from pydantic import BaseModel

from cabinet.pacts.agent import Prompt
from cabinet.pacts.project import Project
from cabinet.pacts.tasks import Ran


# What the loop knew when it ran the task, and what the task said.
class Attempt(BaseModel):
    project: Project
    ran: Ran
    # The task that ran: the loop's own gate, or the narrow one that broke
    # last round.
    gate: str
    # The gate the loop owes green before it moves on. Anything else passing
    # is a reason to spend this one, not a reason to move on.
    whole: str
    # What a repair round re-runs where the runner named no narrower task;
    # empty is `whole`.
    fast: str = ""
    spent: int
    bound: int
    # Every verdict this run has already given up on, for the loops that carry
    # a memory across branches. Empty is a loop with none.
    seen: list[str] = []
    # The task measures coverage, so a report naming missing lines is a
    # failure however the task exited, and the repair is a test to write.
    covering: bool = False


# Nothing is red. `whole` says the gate that owes green is the one that gave
# this answer, rather than a narrow task on its way there.
class Fixed(BaseModel):
    whole: bool


# Nobody is paying for another attempt: the budget is gone, or this run has
# given up on this verdict once already.
class Stalled(BaseModel):
    reason: str
    # What the run remembers from here on; none leaves its memory as it was.
    seen: list[str] | None = None


# One more attempt, with the asking already written.
class Repair(BaseModel):
    asking: Prompt
    next_gate: str


# A round that did not come out green.
Failing = Stalled | Repair

Ruling = Fixed | Failing


# A test that would still pass with the lines it covers broken.
class Weak(BaseModel):
    # The test as the project's runner selects it: its file and its name.
    test: str
    # What could break under it unnoticed, in one line.
    why: str


# The tests one to a line, as a person or an agent reads them.
def listed(weak: list[Weak]) -> str:
    return "\n".join(f"- {test.test}: {test.why}" for test in weak)


# What the judge made of the tests a gap bought. Empty is every test holding.
class Judged(BaseModel):
    weak: list[Weak]


# The judge's reading beside what the coverage loop has left to spend on it:
# a rewrite is paid from the budget that bought the tests.
class Reading(BaseModel):
    project: Project
    weak: list[Weak]
    # What measures the rewrite first; empty is the whole measurement.
    fast: str = ""
    spent: int
    bound: int
