---
name: improve-codebase-architecture-brm
description: "Scan a codebase for deepening opportunities (shallow modules to deep) and report ranked candidates in chat."
disable-model-invocation: true
---

# Improve Codebase Architecture

Read-only. Write no files; report in chat.

Surface architectural friction and propose **deepening opportunities**: refactors that turn shallow modules into deep ones, for testability and AI-navigability.

Use the `codebase-design-brm` skill for the vocabulary (**module**, **interface**, **depth**, **seam**, **adapter**, **leverage**, **locality**) and principles (the deletion test, "the interface is the test surface", "one adapter = hypothetical seam, two = real"). Use those terms exactly in every suggestion; don't drift into "component," "service," "API," or "boundary."

If the repo has a domain glossary or ADRs (e.g. `GLOSSARY.md`, `docs/adr/`), read the ones in the area you're touching and use their terms. Don't re-litigate an ADR unless the friction is real enough to warrant it; if you do, say so on that candidate.

## Process

### 1. Explore

**Scope before you scan: YAGNI.** Deepening a module pays off by making future changes to it easier, so weight the parts of the codebase that changed recently. Decide *where* to look before you look:

- If the user named a direction (a module, a subsystem, a pain point), take it and skip the inference below.
- Otherwise, find the hot spots by churn: `git log --since="90 days ago" --name-only --pretty=format: | rg -v '^$' | sort | uniq -c | sort -rn | head -30`. Look at the top files and their directories first. If churn is scattered with no clear hot spot, widen the window.

**Search tools** (read-only; use these, not plain `grep`/`find`):

- `rg` for exact text, names and callers.
- `ast-grep` (alias `sg`) for structure: `ast-grep run -p '<pattern>' -l <lang> <paths>`. Use the `ast-grep` skill for pattern syntax if available.
- `ast-grep outline <dir> --items exports` (see the `ast-grep-outline` skill) to map a directory's public surface, and `ast-grep outline <file> --match <symbol> --view expanded` to see a module's members, before reading full source.
- `git log`, `git blame` for history.

Then spawn a sub-agent with a fresh context window to walk the codebase, giving it the search tools above. Don't follow rigid heuristics; explore organically and note where you experience friction:

- Where does understanding one concept require bouncing between many small modules?
- Where are modules **shallow**, with an interface nearly as complex as the implementation?
- Where have pure functions been extracted just for testability, but the real bugs hide in how they're called (no **locality**)?
- Where do tightly-coupled modules leak across their seams?
- Which parts of the codebase are untested, or hard to test through their current interface?

Apply the **deletion test** to anything you suspect is shallow: would deleting it concentrate complexity, or just move it? A "yes, concentrates" is the signal you want. Check it with evidence: `rg` the module's callers and count them (zero or one caller often means a pass-through), and outline its interface against its implementation.

### 2. Present candidates

Report at most 5 candidates in chat, ranked, strongest first. Every candidate must carry evidence or be dropped: `file:line` for the code involved, the caller count, and the deletion-test result. For each:

- **Files**: which files/modules are involved (`file:line`)
- **Problem**: why the current architecture causes friction, with the evidence (caller count, deletion-test result, churn)
- **Solution**: plain-English description of what would change
- **Benefits**: in terms of locality and leverage, and how tests would improve
- **Before / After**: a one-line sketch of each (e.g. `A → B → C → D` becomes `A → Deep`)
- **Strength**: `Strong`, `Worth exploring`, or `Speculative`

End with a **Top recommendation**: which candidate to tackle first and why.

Do NOT propose interfaces yet. Ask: "Which of these would you like to explore?"

### 3. Explore the chosen candidate

Once the user picks one, walk the decision tree with them in conversation: constraints, dependencies, the shape of the deepened module, what sits behind the seam, what tests survive.

Offer, don't start, the design-it-twice pattern from the `codebase-design-brm` skill (3+ parallel sub-agents, each designing a radically different interface). It costs several sub-agent runs, so run it only if the user says yes.
