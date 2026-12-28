#!/usr/bin/env python3
"""Auto-clean ingestion for the prompt library (D1 + Vectorize v2).

Input: JSON on stdin (object or list of objects) and/or flags. Flags override JSON fields.
Fields: id, title, body_md (or body), tags, category, source_url, source_author (or author),
        source_post_id, source_created_at, notes, kind, target_tools (or tools), when_to_use,
        quality_tier (or quality), pinned.

Pipeline per prompt:
  1. trim body; expand t.co links that resolve cleanly
  2. content_hash exact-duplicate check against D1 (blocks unless --force-update)
  3. embed with Workers AI bge-m3; near-duplicate check: Vectorize top-5 (full + body-only query), then exact
     body-to-body cosine against those candidates. Blocks (exit 2) if a Vectorize match >= 0.92 or a body
     cosine >= 0.90, unless --allow-near-dup. When category is omitted it is inferred from taxonomy keyword/tag
     signals plus a weighted vote of the nearest Vectorize neighbors.
  4. normalize category to taxonomy.json, strip noise tags, map tags to the controlled vocabulary,
     classify kind / quality / tools, fill when_to_use
  5. upsert into D1 (FTS kept in sync by triggers) and upsert the vector into prompt-library-idx
  6. verify the row is findable by hybrid search

Examples:
  python3 scripts/ingest-prompt.py --title "My prompt" --body-file new.md --author bjorn --category coding --tags '["code-review"]'
  echo '[{"title": "...", "body_md": "..."}]' | python3 scripts/ingest-prompt.py --dry-run
  python3 scripts/ingest-prompt.py --check-id theo-06-slop-audit      # duplicate check only
"""
import argparse, json, math, os, re, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import promptlib as p
import classify as cl

# Locked taxonomy shipped with this skill (references/taxonomy.json), resolved relative to this file.
TAXONOMY_PATH = Path(__file__).resolve().parent.parent / "references" / "taxonomy.json"

NEAR_DUP = 0.92       # Vectorize score (stored full embedding) at/above which a match blocks
BODY_NEAR_DUP = 0.90  # exact body-to-body cosine at/above which a candidate blocks


def slug(s):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (s or "").lower())).strip("-")[:60]


def make_id(d):
    if d.get("id"):
        return d["id"]
    author = slug((d.get("source_author") or "anon").lstrip("@"))
    if d.get("source_post_id"):
        base = f"{author}-x{d['source_post_id']}"
    else:
        base = f"{author}-{slug(d.get('title'))}"
    cand, n = base, 2
    while p.d1("SELECT 1 FROM prompts WHERE id = ?1", [cand]):
        cand = f"{base}-{n}"
        n += 1
    return cand


def prepare(d, tax):
    body = (d.get("body_md") if d.get("body_md") is not None else d.get("body") or "").strip()
    if not body:
        raise SystemExit("empty body_md")
    body, tco = p.expand_tco(body)
    src, tco2 = p.expand_tco(d.get("source_url") or "")
    row = {
        "title": (d.get("title") or body.splitlines()[0][:80]).strip(),
        "body_md": body,
        "source_url": src or d.get("source_url"),
        "source_author": d.get("source_author") or d.get("author"),
        "source_post_id": d.get("source_post_id"),
        "source_created_at": d.get("source_created_at"),
        "notes": d.get("notes"),
        "category": d.get("category"),
        "tags": json.dumps(p.parse_tags(d.get("tags"))),
        "id": d.get("id"),
    }
    kind = d.get("kind") if d.get("kind") in tax["kinds"] else cl.classify_kind(row)
    tags = pl_tags = p.normalize_tags(row["tags"], tax)
    given = pl_cat_ok(d.get("category"), tax) if d.get("category") else None
    if given:
        cat, row["_category_source"] = given, "given"
    else:
        # provisional; finalized by infer_category() once the Vectorize neighbors are known
        cat, row["_category_source"] = cl.classify_category(row, tags, kind, tax), "pending"
        if d.get("category"):
            row["_bad_category"] = d["category"]
    row.update(kind=kind, tags=json.dumps(tags), category=cat)
    row["_tags_norm"] = tags
    row["_when_given"] = bool((d.get("when_to_use") or "").strip())
    row["_tools_given"] = bool(d.get("target_tools", d.get("tools")))
    q = d.get("quality_tier", d.get("quality"))
    row["quality_tier"] = int(q) if q not in (None, "") else cl.quality_tier(row, kind)
    row["pinned"] = int(bool(d.get("pinned"))) if d.get("pinned") is not None else (1 if (row["id"] or "").startswith("bjorn-") else 0)
    tools = d.get("target_tools", d.get("tools"))
    if tools:
        tl = [t for t in p.parse_tags(tools) if t in tax["target_tools"]]
        row["target_tools"] = json.dumps(tl or ["generic"])
    else:
        row["target_tools"] = json.dumps(cl.target_tools(row, cat))
    row["when_to_use"] = (d.get("when_to_use") or "").strip() or cl.when_to_use(row["title"], kind, cat, tags)
    row["content_hash"] = p.content_hash(body)
    row["_tco"] = tco + tco2
    return row


def pl_cat_ok(c, tax):
    return p.normalize_category(c, tax)


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def check_duplicates(row, self_id=None):
    """Exact hash check + near-duplicate check.

    Near-duplicates: query Vectorize top-5 with the stored-style (full) embedding and with a body-only
    embedding, union the candidates, then embed [new body] + candidate bodies in ONE Workers AI call and
    compute exact body-to-body cosine. A candidate is a near-duplicate if its Vectorize score >= 0.92
    or its body-to-body cosine >= 0.90.
    Returns (exact, near, vec, neighbors) where neighbors is the merged candidate list (for category inference).
    """
    exact = p.d1("SELECT id, title FROM prompts WHERE content_hash = ?1", [row["content_hash"]])
    exact = [e for e in exact if e["id"] != self_id]
    exact_ids = {e["id"] for e in exact}
    vec, body_vec = p.embed([p.embedding_text(row), row["body_md"][:6000]])
    cands = {}
    for label, q in (("full", vec), ("body", body_vec)):
        for m in p.vectorize_query(q, top_k=6 if self_id else 5):
            if m["id"] == self_id:
                continue
            c = cands.setdefault(m["id"], {"id": m["id"], "vec_score": 0.0, "via": [], "metadata": m.get("metadata") or {}})
            c["vec_score"] = max(c["vec_score"], m["score"])
            c["via"].append(label)
            if len(cands) and not c["metadata"]:
                c["metadata"] = m.get("metadata") or {}
    neighbors = sorted(cands.values(), key=lambda c: c["vec_score"], reverse=True)
    if neighbors:
        ids = [c["id"] for c in neighbors]
        rows = {r["id"]: r for r in p.d1("SELECT id, title, body_md, category, kind FROM prompts WHERE id IN (%s)"
                                        % ",".join("?" for _ in ids), ids)}
        present = [c for c in neighbors if c["id"] in rows]
        if present:
            vecs = p.embed([row["body_md"][:6000]] + [(rows[c["id"]]["body_md"] or "")[:6000] for c in present],
                           batch=len(present) + 1)
            for c, v in zip(present, vecs[1:]):
                c["body_cosine"] = cosine(vecs[0], v)
        for c in neighbors:
            r = rows.get(c["id"], {})
            c["title"] = r.get("title")
            c["category"] = r.get("category") or c["metadata"].get("category")
            c["kind"] = r.get("kind") or c["metadata"].get("kind")
            c.setdefault("body_cosine", None)
    near = []
    for c in neighbors:
        if c["id"] in exact_ids:
            continue
        reasons = []
        if c["vec_score"] >= NEAR_DUP:
            reasons.append(f"vectorize {c['vec_score']:.4f} >= {NEAR_DUP}")
        if c["body_cosine"] is not None and c["body_cosine"] >= BODY_NEAR_DUP:
            reasons.append(f"body cosine {c['body_cosine']:.4f} >= {BODY_NEAR_DUP}")
        if reasons:
            near.append({"id": c["id"], "title": c["title"], "score": round(c["vec_score"], 4),
                         "body_cosine": None if c["body_cosine"] is None else round(c["body_cosine"], 4),
                         "reasons": reasons})
    return exact, near, vec, neighbors


# ---------- category inference (used when --category is omitted or not canonical) ----------

TAG_CATEGORY = {
    "coding": ["slop", "code-quality", "dead-code", "code-review", "refactor", "testing", "vitest", "debugging",
               "architecture", "performance", "bundler", "lint-tooling", "ci", "security", "dependencies", "coding",
               "engineering", "simplicity", "migration", "launch", "observability", "database", "reliability",
               "sdlc", "github", "build", "network", "formal-verification", "edge-cases", "cross-platform", "cleanup"],
    "agent-ops": ["agents", "agents-md", "agent-config", "subagents", "orchestration", "loop", "skills", "memory",
                  "mcp", "automation", "workflow", "cost", "setup", "guardrails", "claude-code", "codex", "goal",
                  "claude-council", "operations", "review-loop", "shipping", "jev", "grok-bot"],
    "design-ui": ["ui", "design", "accessibility"],
    "writing": ["writing", "documentation", "communications", "chinese", "japanese"],
    "research": ["research", "math", "hallucination", "assumptions"],
    "product-strategy": ["marketing", "founder", "content", "ugc", "revenue", "slides"],
    "prompt-engineering": ["prompting", "system-prompt", "evaluation", "ask-first", "delusional", "advisor"],
    "visual-media": ["video", "imagegen", "game-dev"],
    "data-ml": ["spreadsheets", "semantic-search"],
    "productivity": ["productivity", "planning", "career", "finance", "learning", "personal", "life", "meetings",
                     "people", "macos", "windows", "workspace", "legal", "briefs", "practice"],
    "personas": ["persona", "agent-team"],
}
TAG_TO_CAT = {t: c for c, ts in TAG_CATEGORY.items() for t in ts}

KEYWORD_CATEGORY = {
    "coding": r"\b(code|codebase|coding|refactor\w*|debug\w*|bugs?|tests?|testing|pull requests?|prs?|code review|"
              r"review (?:the|this|my) (?:code|pr|diff)|slop|dead code|lint\w*|typescript|javascript|python|rust|"
              r"react|api|functions?|repositor(?:y|ies)|repo|git|commits?|ci|build|deploy\w*|performance|latency|"
              r"security vulnerabilit\w*|dependencies|migrat\w*|architect\w*|implementation)\b",
    "agent-ops": r"\b(agents?|sub-?agents?|agents\.md|claude\.md|skills?|hooks?|memory|orchestrat\w*|mcp|"
                 r"claude code|codex|cursor|workflow|autonomous|loops?)\b",
    "design-ui": r"\b(ui|ux|design|interface|layout|typography|css|frontend|landing page|accessib\w*|animation)\b",
    "writing": r"\b(writ(?:e|ing)|rewrit\w*|edit(?:ing)?|copywriting|tone|prose|blog post|essay|documentation|docs|"
               r"summari[sz]\w*|translat\w*)\b",
    "research": r"\b(research|deep research|literature|sources|cite|citations?|fact[- ]check\w*|analy[sz]e|proof)\b",
    "product-strategy": r"\b(product|startup|marketing|seo|growth|sales|customers?|pricing|business|launch strategy|"
                        r"go-to-market|positioning|competitors?)\b",
    "prompt-engineering": r"\b(prompt engineering|meta[- ]prompt|system prompt|improve (?:this|my) prompt|"
                          r"evals?|evaluation)\b",
    "visual-media": r"\b(image|images|photo\w*|video|midjourney|render|3d|blender|illustration|cinematic)\b",
    "data-ml": r"\b(dataset|sql|dataframe|pandas|machine learning|model training|spreadsheet|analytics|statistics)\b",
    "productivity": r"\b(productivity|calendar|schedule|weekly review|habits?|career|resume|finance|budget|learning plan)\b",
}


def infer_category(row, neighbors, tax):
    """Canonical category from keyword/tag signals plus a similarity-weighted vote of the Vectorize neighbors."""
    kind = row["kind"]
    if kind == "persona":
        return "personas", "kind=persona"
    if kind == "reference":
        return "reference", "kind=reference"
    votes = {}
    why = {}

    def add(cat, w, reason):
        if cat not in tax["categories"] or cat == "reference":
            return
        if cat == "personas" and kind != "persona":
            return
        votes[cat] = votes.get(cat, 0) + w
        why.setdefault(cat, []).append(reason)

    for t in row.get("_tags_norm") or []:
        c = TAG_TO_CAT.get(t)
        if c:
            add(c, 2.0, f"tag:{t}")
    title = (row.get("title") or "").lower()
    body = (row.get("body_md") or "").lower()[:6000]
    for c, pat in KEYWORD_CATEGORY.items():
        nt = len(re.findall(pat, title))
        nb = len(re.findall(pat, body))
        if nt:
            add(c, 1.5 * min(nt, 3), f"title-keywords:{nt}")
        if nb:
            add(c, 0.5 * min(nb, 6), f"body-keywords:{nb}")
    for n in neighbors[:10]:
        c = n.get("category")
        if not c:
            continue
        sim = max(n.get("body_cosine") or 0, n.get("vec_score") or 0)
        # neighbors only vote meaningfully when they are actually similar
        if sim < 0.55:
            continue
        add(c, 3.0 * sim, f"neighbor:{n['id']}({sim:.2f})")
    if not votes:
        return "productivity", "no signals"
    best = max(votes, key=lambda c: (votes[c], c))
    detail = ", ".join(f"{c}={votes[c]:.2f}" for c in sorted(votes, key=votes.get, reverse=True)[:4])
    return best, detail


def finalize_category(row, neighbors, tax):
    if row.get("_category_source") != "pending":
        return
    cat, detail = infer_category(row, neighbors, tax)
    row["category"] = cat
    row["_category_source"] = "inferred (" + detail + ")"
    if row.get("_bad_category"):
        print(f"  note: category '{row['_bad_category']}' is not canonical; inferred '{cat}'", file=sys.stderr)
    tags = row.get("_tags_norm") or []
    if not row.get("_when_given"):
        row["when_to_use"] = cl.when_to_use(row["title"], row["kind"], cat, tags)
    if not row.get("_tools_given"):
        row["target_tools"] = json.dumps(cl.target_tools(row, cat))


def upsert(row):
    p.d1("""INSERT INTO prompts (id, title, body_md, tags, category, source_url, source_author, source_post_id, source_created_at, notes,
              kind, when_to_use, target_tools, quality_tier, pinned, content_hash)
            VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15, ?16)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title, body_md=excluded.body_md, tags=excluded.tags, category=excluded.category,
              source_url=excluded.source_url, source_author=excluded.source_author, source_post_id=excluded.source_post_id,
              source_created_at=excluded.source_created_at, notes=excluded.notes, kind=excluded.kind, when_to_use=excluded.when_to_use,
              target_tools=excluded.target_tools, quality_tier=excluded.quality_tier, pinned=excluded.pinned,
              content_hash=excluded.content_hash, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
         [row["id"], row["title"], row["body_md"], row["tags"], row["category"], row["source_url"], row["source_author"],
          row["source_post_id"], row["source_created_at"], row["notes"], row["kind"], row["when_to_use"], row["target_tools"],
          row["quality_tier"], row["pinned"], row["content_hash"]])
    p.vectorize_upsert([{"id": row["id"], "values": row["_vec"], "metadata": p.vector_metadata(row)}])


def verify_findable(row):
    import subprocess
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "search-prompts.py"),
                          "--query", row["title"], "--kind", "all", "--limit", "10", "--json"], capture_output=True, text=True)
    try:
        ids = [r["id"] for r in json.loads(out.stdout)]
    except Exception:
        return False, []
    return row["id"] in ids, ids


def ingest_one(d, a, tax):
    row = prepare(d, tax)
    existing = p.d1("SELECT id, content_hash FROM prompts WHERE id = ?1", [row["id"]]) if row.get("id") else []
    self_id = row["id"] if existing else None
    exact, near, vec, neighbors = check_duplicates(row, self_id)
    finalize_category(row, neighbors, tax)
    if row.get("_category_source") != "given":
        # stored vectors include Category/When-to-use text; embed with the final category
        vec = p.embed([p.embedding_text(row)])[0]
    row["_vec"] = vec
    label = row.get("id") or row["title"]
    print(f"== {label}")
    for t, r in row["_tco"]:
        print(f"  expanded {t} -> {r}")
    print(f"  kind={row['kind']} category={row['category']} [{row.get('_category_source')}] quality={row['quality_tier']} pinned={row['pinned']} tags={row['tags']} tools={row['target_tools']}")
    if neighbors:
        print("  nearest candidates:")
        for c in neighbors[:5]:
            bc = "-" if c.get("body_cosine") is None else f"{c['body_cosine']:.4f}"
            print(f"    {c['id']}  vectorize={c['vec_score']:.4f}  body_cosine={bc}  category={c.get('category')}  ({c.get('title')})")
    if existing and existing[0]["content_hash"] == row["content_hash"] and not a.force_update:
        print(f"  SKIP: id {row['id']} already stored with identical body")
        return "skipped"
    if exact and not a.force_update:
        print(f"  BLOCKED exact duplicate of {exact[0]['id']} ({exact[0]['title']}). Use --force-update to overwrite that id's content only if intended.")
        return "blocked-exact"
    if near and not a.allow_near_dup:
        for n in near:
            print(f"  WARNING near-duplicate [{'; '.join(n['reasons'])}]: {n['id']} ({n['title']})")
        print("  BLOCKED near-duplicate. Re-run with --allow-near-dup to store anyway.")
        return "blocked-near"
    if a.dry_run or a.check_only:
        print("  OK: no blocking duplicates (dry run, nothing written)")
        return "ok-dry"
    if not row.get("id"):
        row["id"] = make_id(row)
    upsert(row)
    ok, ids = verify_findable(row)
    print(f"  STORED {row['id']} in D1 + Vectorize; hybrid search by title {'finds it' if ok else 'did NOT find it in top 10: ' + ', '.join(ids[:5])}")
    return "stored"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--title"); ap.add_argument("--body"); ap.add_argument("--body-file")
    ap.add_argument("--id"); ap.add_argument("--author"); ap.add_argument("--source-url"); ap.add_argument("--notes")
    ap.add_argument("--category"); ap.add_argument("--tags", help="JSON array or comma list"); ap.add_argument("--kind")
    ap.add_argument("--tools", help="JSON array or comma list"); ap.add_argument("--when-to-use")
    ap.add_argument("--quality", type=int); ap.add_argument("--pinned", action="store_true", default=None)
    ap.add_argument("--check-id", help="run duplicate checks for an existing stored prompt and exit")
    ap.add_argument("--dry-run", action="store_true", help="run all checks, write nothing")
    ap.add_argument("--force-update", action="store_true", help="allow storing even if the body exactly matches an existing row")
    ap.add_argument("--allow-near-dup", action="store_true", help="allow storing despite a near-duplicate (Vectorize >= 0.92 or body cosine >= 0.90)")
    a = ap.parse_args()
    with open(TAXONOMY_PATH, encoding="utf-8") as f:
        tax = json.load(f)
    a.check_only = False

    if a.check_id:
        r = p.d1("SELECT * FROM prompts WHERE id = ?1", [a.check_id])
        if not r:
            raise SystemExit(f"no such id {a.check_id}")
        r = r[0]
        exact, near, _, _ = check_duplicates(r, r["id"])
        print(f"== duplicate check for {r['id']} ({r['title']})")
        print("  exact duplicates:", exact or "none")
        for n in near:
            print(f"  near-duplicate [{'; '.join(n['reasons'])}]: {n['id']} ({n['title']})")
        if not near:
            print(f"  near duplicates (cosine >= {NEAR_DUP}): none")
        # also simulate re-ingesting it as a new prompt
        exact2, near2, _, _ = check_duplicates(r, None)
        print("  re-ingest simulation:", "BLOCKED exact duplicate" if exact2 else ("BLOCKED near duplicate" if near2 else "would be accepted"))
        if exact2 or near2:
            sys.exit(2)
        return

    items = []
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            j = json.loads(raw)
            items = j if isinstance(j, list) else [j]
    flags = {}
    for k_flag, k in [("id", "id"), ("title", "title"), ("body", "body_md"), ("author", "source_author"), ("source_url", "source_url"),
                      ("notes", "notes"), ("category", "category"), ("kind", "kind"), ("when_to_use", "when_to_use"), ("quality", "quality_tier")]:
        v = getattr(a, k_flag)
        if v is not None:
            flags[k] = v
    if a.body_file:
        flags["body_md"] = open(a.body_file).read()
    if a.tags:
        flags["tags"] = p.parse_tags(a.tags) if a.tags.strip().startswith("[") else [t.strip() for t in a.tags.split(",")]
    if a.tools:
        flags["target_tools"] = p.parse_tags(a.tools) if a.tools.strip().startswith("[") else [t.strip() for t in a.tools.split(",")]
    if a.pinned:
        flags["pinned"] = 1
    if flags:
        if items:
            items = [dict(it, **flags) for it in items]
        else:
            items = [flags]
    if not items:
        ap.error("no input: pass JSON on stdin or --title/--body-file flags")
    results = [ingest_one(d, a, tax) for d in items]
    print("summary:", {k: results.count(k) for k in sorted(set(results))})
    if any(r.startswith("blocked") for r in results):
        sys.exit(2)


if __name__ == "__main__":
    main()
