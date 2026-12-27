---
name: judge-tests
description: >-
  Judge whether tests check the code they cover: name each test that would
  still pass with that code broken. Use whenever tests were written to close
  a coverage gap or raise a coverage number, or the user asks whether tests
  assert anything, prove anything or are worth keeping.
---

# Judge tests skill

A coverage number says a line ran. It does not say a test would fail if the
line were wrong. Judge each test by that second question.

1. **Read the test beside the code it covers.** Find the lines the test was
   written for.
2. **Break the lines in your head, one way at a time**: a condition flipped,
   a return value changed, a call removed, an error not raised. Ask whether
   the test fails.
3. **A test that fails for none of them is weak.** Say which break it
   misses.

## What makes a test weak

- it asserts nothing, or only that nothing was raised
- it asserts on a mock it set up itself, so the code under test decides
  nothing
- it asserts on a value the test wrote, not one the covered lines produced
- it asserts so loosely that a wrong result passes: `is not None`, a type,
  a length
- it catches and swallows the error the covered lines raise, instead of
  asserting that it was raised

## What does not make a test weak

- being short, or having one assertion
- style, naming or placement
- reaching the line through a caller, when the assertion depends on what the
  line does

Judge by reading. Do not edit the code to see a test fail: a file left
broken outlives the judgement.
