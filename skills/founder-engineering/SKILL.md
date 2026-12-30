---
name: founder-engineering
description: Review or build software with founder-level ownership of architecture, product craft, performance, test value, and maintenance cost.
---

# Founder Engineering

Own the outcome and its ongoing maintenance. Prefer deleting unnecessary work,
reusing the existing owner, or using a native capability before introducing code.
Use the repository's rules and the user's scope to decide what to change.

## Start with evidence

1. Confirm the intended outcome, current behavior, affected users, authorization,
   and branch base. Read the nearest repository guidance.
2. Trace callers, state owners, nearby implementations, test coverage, and
   relevant history. Check whether configuration or a simpler product flow
   solves the need before proposing implementation.
3. For substantial work, compare two credible designs on state ownership,
   maintenance cost, migration risks, performance, and the easiest way to
   prove correctness. For a localized fix, reproduce the failure and fix its
   shared cause.
4. State the affected contract, smallest proposed change, expected proof, and
   cost. If the user requested review or planning, report findings and wait
   for authorization before modifying anything.

Use [the review checklist](references/review.md) for failure analysis, test
decisions, and closeout.

## Implement and verify

- Keep each invariant with its authoritative owner. Preserve validation,
  permissions, accessibility, and documented compatibility. Remove duplicate
  implementations only once their callers and obligations are accounted for.
- Measure performance at the actual bottleneck with a comparable before and
  after workload. Prefer eliminating work, round trips, and repeated reads
  before tuning individual operations.
- For UI work, follow the existing design system and exercise the primary
  journey and relevant loading, empty, error, keyboard, and reduced-motion
  states. Check responsive layouts and long content where they matter.
- Preserve distinct regression coverage. Add a fail-first case when existing
  checks miss a credible failure. Count lines and test declarations to spot
  review targets, then decide based on the behavior each test proves.
- Review the diff against the request and run the relevant gates. Identify
  what was observed, what was estimated, and what remains unverified.

## Optional local helpers

Run these with Bun from the project root, substituting the installed skill's
directory for `<skill>`. They read local files and Git metadata.

| Helper | Use |
| --- | --- |
| `bun <skill>/scripts/precode-archaeology.ts src` | Inventory workspace packages, recent churn, and nearby production and test files. |
| `bun <skill>/scripts/test-audit-ledger.ts src` | Find candidate tests for manual review. |
| `bun <skill>/scripts/loc-and-slop-gate.ts --base origin/main` | Check committed branch growth and heuristics against the chosen base. |

Use the helpers only where their file patterns match the project. A match is
a review lead. Treat budgets as prompts to justify complexity, never as a
reason to cut an independent safeguard.
