---
name: prompt-library
description: Use when the user wants to search, pull, add, or grow their saved prompt library ("my prompt DB", "save these prompts", "find a prompt for X"). Hybrid full-text + semantic search and duplicate-checked ingest over Cloudflare D1 + Vectorize v2.
---
# Prompt library

A personal prompt library stored in the cloud: Cloudflare D1 holds the rows and the FTS5 full-text index, and Cloudflare Vectorize v2 holds one embedding per prompt. There is no local markdown mirror. All paths below are relative to this skill's directory (the folder that contains this SKILL.md), so the skill works from any working directory and in Claude Code, Codex, Antigravity, Cursor, or Grok Bot.

Requirements: Python 3.9+ (standard library only) and a Cloudflare credential that can read/write the library's D1 database, Vectorize index, and Workers AI.

## First-time setup (once per machine)

Configuration is resolved per value in this order:

1. Environment variables: `PROMPT_LIBRARY_CF_ACCOUNT_ID`, `PROMPT_LIBRARY_D1_ID`, `PROMPT_LIBRARY_VECTORIZE_INDEX` (default `prompt-library-idx`), `PROMPT_LIBRARY_EMBEDDING_MODEL` (default `@cf/baai/bge-m3`), and `PROMPT_LIBRARY_CF_API_TOKEN` (`CLOUDFLARE_API_TOKEN` is tried as a fallback token).
2. Config file: `$PROMPT_LIBRARY_CONFIG`, else `~/.config/prompt-library/config.json` with `account_id`, `d1_database_id`, `vectorize_index`, and optional `api_token`.
3. If no configured token can read the D1 database, the scripts fall back to the logged-in wrangler session (`wrangler auth token`).

If the machine is not configured yet, write the config file (created with 0600 permissions, outside the skill folder):

    python3 scripts/setup.py --init --account-id <cloudflare-account-id> --d1-id <d1-database-id> [--vectorize-index prompt-library-idx] [--api-token <token>]

Then verify (read-only; prints the D1 row count and Vectorize index info):

    python3 scripts/setup.py --check

Never print, commit, or paste API tokens.

## Find or pull a prompt

    python3 scripts/search-prompts.py "<query>" [--kind prompt|snippet|persona|checklist|reference|all] [--category <slug>] [--tool <tool>] [--tag <tag>] [--min-quality <1-5>] [--limit <N>] [--mode hybrid|semantic|fts] [--json] [--full]

- Default `hybrid` mode fuses D1 FTS5 BM25 and Vectorize semantic similarity with reciprocal rank fusion, with small boosts for `quality_tier` and `pinned`. Reference stubs are hidden and persona cards are deprioritized unless `--kind` asks for them.
- Add `--full` to print verbatim bodies, or `--json` for machine-readable results.
- For an exact id, use `--full` on a search that finds it, or query D1: `SELECT * FROM prompts WHERE id = ?1`.
- Return the prompt body **verbatim** in a code block, with its title and source link. Never paraphrase, trim, or "improve" a stored prompt when handing it back.

## Add prompts

    python3 scripts/ingest-prompt.py --title "<title>" --body "<text>" [--author <author>] [--source-url <url>] [--category <canonical-slug>] [--tags <t1,t2>] [--kind <kind>] [--tools <tools>] [--when-to-use "<one-line intent>"] [--quality <1-5>] [--pinned] [--dry-run]
    python3 scripts/ingest-prompt.py --title "<title>" --body-file <path> ...
    echo '[{"title": "...", "body_md": "...", "source_author": "..."}]' | python3 scripts/ingest-prompt.py [--dry-run]

Rules:

1. Capture each prompt **verbatim** (for X threads, read the full note text and the author's own replies; check linked gists or pages). Never paraphrase, summarize, or invent prompt text.
2. Prefer a `--dry-run` first when unsure; it runs every check and writes nothing.
3. The ingest script trims whitespace, expands `t.co` links, infers a canonical category from `references/taxonomy.json` when omitted, strips noise tags, maps tags to the controlled vocabulary, classifies `kind`, `quality_tier`, and `target_tools`, fills `when_to_use`, computes `content_hash`, and upserts the row into D1 and its vector into Vectorize in one step.
4. Duplicates are blocked: an exact body match (`content_hash`) or a near-duplicate (Vectorize score >= 0.92 or body-to-body cosine >= 0.90) is refused with exit code 2. Report the existing prompt it matched instead of forcing it in. Use `--force-update` or `--allow-near-dup` only when the user explicitly wants that.
5. Use the ingest script rather than raw `INSERT` statements; a raw insert skips normalization, duplicate checks, and the Vectorize upsert.
6. Tell the user how many prompts were added or skipped as duplicates, and list their titles.

## Reference

- `references/taxonomy.json`: the 12 locked categories, category aliases, kinds, target tools, noise tags, and the tag vocabulary.
- `references/schema-and-cli.md`: D1 schema, configuration details, full CLI options, and update/delete notes.
