---
name: code-review-brm
description: "Review changes since a commit/branch/tag for repo-standards and spec match. For \"review since X\", branch, PR or WIP reviews."
---

Read-only. Write no files; output the report in chat.

Two-axis review of the changes since a fixed point the user supplies:

- **Standards**: does the code follow this repo's documented coding standards?
- **Spec**: does the code implement the originating issue / spec?

Each axis runs as a fresh-context parallel sub-agent; this skill then aggregates their reports.

## Process

### 1. Pin the fixed point

Whatever the user said is the fixed point (a commit SHA, branch name, tag, `main`, `HEAD~5`, etc.). If they didn't specify one, ask for it.

The diff is `git diff --merge-base <fixed-point>` plus the untracked files (`git ls-files --others --exclude-standard`). List the commits with `git log <fixed-point>..HEAD --oneline`.

Before going further, confirm the fixed point resolves (`git rev-parse <fixed-point>`) and the diff is non-empty. A bad ref or empty diff should fail here, not inside two parallel sub-agents.

### 2. Identify the spec source

Look for the originating spec, in this order:

1. Issue references in the commit messages (`#123`, `Closes #45`, GitLab `!67`), fetched with `gh issue view` (or `glab`) if available; otherwise skip to the next source.
2. A path the user passed as an argument.
3. A spec file under `docs/` or `specs/` matching the branch name or feature.
4. If nothing is found, ask once where the spec is. If there is none, skip the Spec axis and say so in the report.

### 3. Identify the standards sources

Search the repo for every file that documents how code should be written. When `CODING_STANDARDS.md` or `CONTRIBUTING.md` exists, it must be on the list.

On top of whatever the repo documents, the Standards axis always carries the **smell baseline** below: a fixed set of Fowler code smells (_Refactoring_, ch.3) that applies even when a repo documents nothing. Two rules bind it:

- **The repo overrides.** A documented repo standard always wins; where it endorses something the baseline would flag, suppress the smell.
- **Always a judgement call.** Each smell is a labelled heuristic ("possible Feature Envy"), never a hard violation. Like any standard here, skip anything tooling already enforces.

Rules for the reviewer:

- **Evidence or drop.** Quote the hunk (`file:line`) for every smell. Where a check is listed below, run it and report the result. A smell you can't back with the quote or check isn't reported.
- **Changed lines only.** Report smells the diff adds or makes worse. A pre-existing smell counts only if the diff touches it.
- **Cap.** At most 5 smell findings, ranked by how much code they affect.

**Search tools** (read-only; use these, not plain `grep`/`find`):

- `rg` for exact text, names and callers.
- `ast-grep` (alias `sg`) for structure: `ast-grep run -p '<pattern>' -l <lang> <paths>`. `$X` matches one node, `$$$` matches many. Use the `ast-grep` skill for pattern syntax if available.
- `ast-grep outline <files> [--items exports|imports] [--view signatures] [--match <symbol>]` (see the `ast-grep-outline` skill) for a map of a file's structure and members before reading full source.
- `git log`, `git blame` for history.

Each smell reads *what it is* → *how to fix*, plus a **Check** where one can be run. Tuned for TypeScript; adapt `-l` and the pattern to the repo's language.

- **Mysterious Name**: a function, variable, or type whose name doesn't reveal what it does or holds. → rename it; if no honest name comes, the design's murky. Judgement: quote the hunk.
- **Duplicated Code**: the same logic shape appears 3+ times in the change, or an ~8+ line block twice. → extract the shared shape, call it from both. Check: `rg` a distinctive identifier or `ast-grep run -p` with `$X` metavariables for the shape, across the repo and not only the diff.
- **Feature Envy**: a method that reaches into another object's data more than its own. → move the method onto the data it envies. Judgement: quote the hunk.
- **Data Clumps**: the same 3+ params or fields appear together in 3+ signatures. → bundle them into one type, pass that. Check: `ast-grep outline <changed files> --view signatures`, then compare the parameter lists.
- **Primitive Obsession**: a primitive or string standing in for a domain concept that deserves its own type. → give the concept its own small type. Judgement: quote the hunk.
- **Repeated Switches**: 2+ `switch`/`if`-cascades on the same discriminant. → replace with polymorphism, or one map both sites share. Check: `ast-grep run -p 'switch ($X) { $$$ }' -l ts <paths>`, then compare the `$X` values.
- **Shotgun Surgery**: one logical change forces scattered edits across many files in the diff. → gather what changes together into one module. Check: `git log --name-only` on the touched files; the same set changing together across recent commits confirms it.
- **Divergent Change**: one file or module is edited for several unrelated reasons. → split so each module changes for one reason. Check: `git log --oneline -- <file>` (last ~30 commits); several unrelated reasons for edits confirms it.
- **Speculative Generality**: a new parameter, hook or abstraction with zero callers or a single implementation. → delete it; inline back until a real need shows. Check: `rg` for callers and implementers; report the count.
- **Message Chains**: a chain of 3+ calls reaching through objects the caller shouldn't know about (not a fluent builder or pipeline). → hide the walk behind one method on the first object. Check: `ast-grep run -p '$A.$B().$C().$D()' -l ts <paths>`.
- **Middle Man**: a new function or class whose whole body is one delegating call, and which isn't a public API or port. → cut it, call the real target direct. Check: `ast-grep run -p 'function $F($$$A) { return $X.$M($$$B); }' -l ts <paths>`.
- **Refused Bequest**: a subclass or implementer that ignores or overrides most of what it inherits. → drop the inheritance, use composition. Check: `ast-grep outline <file> --match <Class> --view expanded` to compare its members with the parent's.

### 4. Spawn both sub-agents in parallel

Issue both sub-agent calls together, in the foreground, and aggregate the reports they return.

**Standards sub-agent prompt:**

- Both diff commands and the commit list.
- The standards-source files from step 3 and the smell baseline pasted in full (the sub-agent has no other access to it).
- The brief: "Report, per file/hunk where relevant, (a) every place the diff violates a documented standard: cite the file and rule; and (b) any baseline smell the diff introduces or worsens: name it, quote the hunk, and give the result of its listed check; at most 5 smells, ranked by code affected. Use the search tools listed in the baseline, read-only. Documented-standard breaches can be hard violations; baseline smells are always judgement calls, and a documented repo standard overrides the baseline. Skip anything tooling enforces."

**Spec sub-agent prompt:**

- Both diff commands and the commit list.
- The path or fetched contents of the spec.
- The brief: "Report: (a) requirements the spec asked for that are missing or partial; (b) behaviour in the diff that wasn't asked for (scope creep); (c) requirements that look implemented but where the implementation looks wrong. Quote the spec line for each finding."

### 5. Aggregate

Present the two reports under `## Standards` and `## Spec` headings, verbatim or lightly cleaned. Do not merge or rerank findings across axes.

End with a one-line summary: total findings per axis, and the worst issue within each axis (if any).
