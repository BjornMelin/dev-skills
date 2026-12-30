# Founder Engineering Review Checklist

## Establish the contract

- Identify the public entry points, source of truth, and callers. Read current
  behavior and recent changes before proposing a second implementation.
- For data mutations, check retries, concurrent writers, partial failure, and
  recovery. For permissions and money flows, trace the decision to the
  authority that can enforce it.
- For migration work, identify persisted data and dependent clients before
  removing compatibility. Where a cut is authorized, update producers,
  consumers, fixtures, and documentation together.

## Audit the evidence

- Group tests by invariant, failure mode, and boundary. Retain the smallest
  set that exercises the real behavior and distinguishes meaningful failures.
- Consolidate repeated setup if assertions still identify distinct failures.
  Replace mocks that encode the expected answer with observable behavior.
- Check performance against equivalent inputs and environment. Record the
  metric, baseline, and result. Mark unmeasured effects as hypotheses.
- For visible changes, inspect the complete affected journey at representative
  sizes with real states and input methods.

## Close out

- Compare the diff with the agreed scope and remove unnecessary indirection,
  duplicated rules, and unrelated edits.
- Run applicable repository checks at the final revision. Report commands and
  outcomes, remaining gaps, and any manual or environment-specific proof.
- Follow repository and user authorization for publishing, deployment, or
  external writes.
