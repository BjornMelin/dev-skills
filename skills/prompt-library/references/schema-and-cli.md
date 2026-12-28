# Prompt library: schema and CLI reference

Cloud-only. Cloudflare D1 holds the `prompts` rows and the `prompts_fts` FTS5 index; Cloudflare Vectorize v2 holds one embedding per prompt (1024 dimensions, cosine, by default from Workers AI `@cf/baai/bge-m3`). Each vector id is the prompt `id`. Nothing is deployed publicly.

## Configuration

| Setting | Environment variable | Config file key | Default |
| --- | --- | --- | --- |
| Cloudflare account id | `PROMPT_LIBRARY_CF_ACCOUNT_ID` | `account_id` | required |
| D1 database id | `PROMPT_LIBRARY_D1_ID` | `d1_database_id` | required |
| Vectorize index | `PROMPT_LIBRARY_VECTORIZE_INDEX` | `vectorize_index` | `prompt-library-idx` |
| Embedding model | `PROMPT_LIBRARY_EMBEDDING_MODEL` | `embedding_model` | `@cf/baai/bge-m3` |
| API token | `PROMPT_LIBRARY_CF_API_TOKEN`, then `CLOUDFLARE_API_TOKEN` | `api_token` | wrangler session |

Resolution order for each value: environment variable, then the config file (`$PROMPT_LIBRARY_CONFIG` or `~/.config/prompt-library/config.json`). For the token, each candidate is tested against the configured D1 database, and if none works the scripts fall back to `wrangler auth token`. Tokens are never printed.

    python3 scripts/setup.py --init --account-id <id> --d1-id <id> [--vectorize-index prompt-library-idx] [--api-token <token>]
    python3 scripts/setup.py --check

The token needs D1, Vectorize, and Workers AI access on the account. If `account_id` or `d1_database_id` is missing, the scripts stop with a message pointing to `setup.py --init`.

## Schema

`prompts` columns:

| Column | Meaning |
| --- | --- |
| `id` | Primary key. `<author>-<nn>-<short-slug>` for curated sets; `<author>-x<post id>` for X posts, with `-<n>` when one post yields several prompts. |
| `title`, `body_md` | Title and verbatim prompt body (Markdown). |
| `tags` | JSON array from the controlled vocabulary in `taxonomy.json`. Noise tags such as `x-bookmark` are stripped; at most 6 tags. |
| `category` | One of the 12 locked categories in `taxonomy.json`. |
| `source_url`, `source_author`, `source_post_id`, `source_created_at`, `notes` | Provenance. `t.co` links are expanded on ingest when they resolve cleanly. |
| `created_at`, `updated_at` | Timestamps (UTC). |
| `kind` | `prompt`, `snippet`, `persona`, `checklist`, or `reference`. |
| `when_to_use` | One-line intent summary. Indexed by FTS and included in the embedding text. |
| `target_tools` | JSON array from `claude-code`, `codex`, `cursor`, `chatgpt`, `grok`, `gemini`, `image`, `video`, `generic`. |
| `quality_tier` | Integer 1-5 (5 = best). |
| `pinned` | 0 or 1. Pinned prompts get a small search boost. |
| `content_hash` | Hash of the normalized body; a unique index blocks exact duplicate bodies. |

`prompts_fts` is an FTS5 external-content table over `title, when_to_use, body_md, tags, category, kind, notes`, kept in sync by triggers. Select `p.id` through a join on `rowid`.

Vector metadata: `kind`, `category`, `quality_tier`, `pinned`, `author`. The embedded text is `Title`, `Kind`, `Category`, `When to use`, `Tags`, and the body.

## Search

    python3 scripts/search-prompts.py "<query>" [options]

Options: `--query/-q`, `--kind` (comma list, or `all`), `--category`, `--tool`, `--tag`, `--min-quality`, `--limit/-n` (default 10), `--mode hybrid|semantic|fts`, `--include-reference`, `--json`, `--full` (print verbatim bodies).

Raw SQL full-text search, if needed:

    SELECT p.id, p.title, snippet(prompts_fts, 2, '[', ']', '...', 12) AS snippet
    FROM prompts_fts JOIN prompts p ON p.rowid = prompts_fts.rowid
    WHERE prompts_fts MATCH ?1 ORDER BY rank;

Get one prompt:

    SELECT id, title, body_md, kind, category, tags, when_to_use, target_tools, quality_tier, pinned, source_url, notes
    FROM prompts WHERE id = ?1;

Use bound parameters (`?` or `?1`) for outside values.

## Ingest

    python3 scripts/ingest-prompt.py [flags]      # or JSON object / array on stdin; flags override JSON fields

JSON fields: `id`, `title`, `body_md` (or `body`), `tags`, `category`, `source_url`, `source_author` (or `author`), `source_post_id`, `source_created_at`, `notes`, `kind`, `target_tools` (or `tools`), `when_to_use`, `quality_tier` (or `quality`), `pinned`.

Flags: `--title`, `--body`, `--body-file`, `--id`, `--author`, `--source-url`, `--notes`, `--category`, `--tags`, `--kind`, `--tools`, `--when-to-use`, `--quality`, `--pinned`, `--check-id <id>` (duplicate check for a stored prompt), `--dry-run`, `--force-update`, `--allow-near-dup`.

Pipeline per prompt:

1. Trim the body and expand `t.co` links that resolve cleanly.
2. Block exact duplicates by `content_hash` (unless `--force-update`).
3. Near-duplicate check: Vectorize top-5 with the stored-style embedding and a body-only embedding, then exact body-to-body cosine against those candidates. Blocked (exit code 2) if a Vectorize match is >= 0.92 or a body cosine is >= 0.90, unless `--allow-near-dup`.
4. Normalize category, tags, `kind`, `quality_tier`, `target_tools`, and `when_to_use`. An omitted or non-canonical category is inferred from keyword and tag signals plus a similarity-weighted vote of the nearest Vectorize neighbors.
5. Upsert into D1 and upsert the vector into the Vectorize index.
6. Verify the new row is findable by hybrid search on its title.

## Update or delete

    UPDATE prompts SET tags = ?2, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?1;
    DELETE FROM prompts WHERE id = ?1;

If you change a title, body, category, kind, or tags directly in D1, re-embed that prompt by re-ingesting it with the same `--id` and `--force-update`. If you delete a row, also delete its vector (`promptlib.vectorize_delete([id])`).

If the FTS index looks out of sync: `INSERT INTO prompts_fts(prompts_fts) VALUES ('rebuild');`.
