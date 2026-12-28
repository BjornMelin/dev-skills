#!/usr/bin/env python3
"""Hybrid search over the prompt library: D1 FTS5 BM25 + Vectorize v2 semantic search, fused with RRF.

Examples:
  python3 scripts/search-prompts.py "delete dead code and simplify PR reviews"
  python3 scripts/search-prompts.py --query "design a clean mobile UI" --limit 5
  python3 scripts/search-prompts.py "research a topic deeply" --kind prompt --json
  python3 scripts/search-prompts.py "pr review hardening" --full --limit 1
"""
import argparse, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import promptlib as p

RRF_K = 60
STOP = set("a an the and or of to in on for with is are be this that it my me i you your we our as at by from how what".split())


def fts_query(q):
    toks = [t for t in re.findall(r"[\w][\w.+#-]*", q.lower()) if t not in STOP and len(t) > 1]
    if not toks:
        toks = re.findall(r"\w+", q.lower())
    return " OR ".join('"' + t.replace('"', '') + '"' for t in toks)


def build_filters(a):
    where, params = [], []
    kinds = None
    if a.kind and a.kind != "all":
        kinds = [k.strip() for k in a.kind.split(",")]
    elif not a.kind and not a.include_reference:
        where.append("p.kind != 'reference'")
    if kinds:
        where.append("p.kind IN (%s)" % ",".join("?" for _ in kinds))
        params += kinds
    if a.category:
        where.append("p.category = ?")
        params.append(a.category)
    if a.tool:
        where.append("EXISTS (SELECT 1 FROM json_each(p.target_tools) WHERE value = ?)")
        params.append(a.tool)
    if a.tag:
        where.append("EXISTS (SELECT 1 FROM json_each(p.tags) WHERE value = ?)")
        params.append(a.tag)
    if a.min_quality:
        where.append("p.quality_tier >= ?")
        params.append(int(a.min_quality))
    return where, params, kinds


def fts_search(q, a, n):
    where, params, _ = build_filters(a)
    sql = ("SELECT p.id, bm25(prompts_fts, 6.0, 4.0, 1.0, 3.0, 2.0, 1.0, 1.0) AS score FROM prompts_fts "
           "JOIN prompts p ON p.rowid = prompts_fts.rowid WHERE prompts_fts MATCH ? ")
    if where:
        sql += "AND " + " AND ".join(where) + " "
    sql += "ORDER BY score LIMIT ?"
    try:
        return [r["id"] for r in p.d1(sql, [fts_query(q)] + params + [n])]
    except RuntimeError as e:
        print("FTS warning:", e, file=sys.stderr)
        return []


def semantic_search(q, a, n):
    vec = p.embed([q])[0]
    flt = {}
    if a.kind and a.kind != "all":
        ks = [k.strip() for k in a.kind.split(",")]
        flt["kind"] = ks[0] if len(ks) == 1 else {"$in": ks}
    elif not a.kind and not a.include_reference:
        flt["kind"] = {"$ne": "reference"}
    if a.category:
        flt["category"] = a.category
    if a.min_quality:
        flt["quality_tier"] = {"$gte": int(a.min_quality)}
    # over-fetch when post-filtering by tag/tool in D1
    top = min(50, n * 3 if (a.tag or a.tool or (a.kind and "," in a.kind)) else n)
    matches = p.vectorize_query(vec, top_k=top, flt=flt or None)
    ids = [m["id"] for m in matches]
    scores = {m["id"]: m["score"] for m in matches}
    if ids and (a.tag or a.tool or (a.kind and "," in a.kind)):
        where, params, _ = build_filters(a)
        sql = "SELECT p.id FROM prompts p WHERE p.id IN (%s)" % ",".join("?" for _ in ids)
        if where:
            sql += " AND " + " AND ".join(where)
        ok = {r["id"] for r in p.d1(sql, ids + params)}
        ids = [i for i in ids if i in ok]
    return ids[:n], scores


def search(q, a):
    n = max(a.limit * 4, 20)
    fts_ids, sem_ids, sem_scores = [], [], {}
    with ThreadPoolExecutor(2) as ex:
        f_f = ex.submit(fts_search, q, a, n) if a.mode in ("hybrid", "fts") else None
        f_s = ex.submit(semantic_search, q, a, n) if a.mode in ("hybrid", "semantic") else None
        if f_f:
            fts_ids = f_f.result()
        if f_s:
            sem_ids, sem_scores = f_s.result()
    fused = {}
    for rank, i in enumerate(fts_ids, 1):
        fused.setdefault(i, {"rrf": 0, "fts_rank": None, "sem_rank": None})
        fused[i]["rrf"] += 1.0 / (RRF_K + rank)
        fused[i]["fts_rank"] = rank
    for rank, i in enumerate(sem_ids, 1):
        fused.setdefault(i, {"rrf": 0, "fts_rank": None, "sem_rank": None})
        fused[i]["rrf"] += 1.0 / (RRF_K + rank)
        fused[i]["sem_rank"] = rank
    if not fused:
        return []
    ids = list(fused)
    rows = p.d1("SELECT id, title, kind, category, tags, target_tools, quality_tier, pinned, when_to_use, source_url, source_author, body_md "
                "FROM prompts WHERE id IN (%s)" % ",".join("?" for _ in ids), ids)
    out = []
    for r in rows:
        f = fused[r["id"]]
        boost = 1.0 + 0.04 * (int(r["quality_tier"] or 3) - 3) + (0.08 if r["pinned"] else 0)
        if r["kind"] == "persona" and not a.kind:
            boost *= 0.85  # deprioritize persona cards unless explicitly requested
        if r["kind"] == "reference" and not a.kind:
            boost *= 0.8
        r.update(f)
        r["cosine"] = sem_scores.get(r["id"])
        r["score"] = f["rrf"] * boost
        out.append(r)
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[: a.limit]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", nargs="*", help="query text")
    ap.add_argument("--query", "-q")
    ap.add_argument("--kind", help="prompt,snippet,persona,checklist,reference (comma list) or all. Default: all except reference stubs; personas deprioritized")
    ap.add_argument("--category")
    ap.add_argument("--tool")
    ap.add_argument("--tag")
    ap.add_argument("--min-quality", type=int)
    ap.add_argument("--limit", "-n", type=int, default=10)
    ap.add_argument("--mode", choices=["hybrid", "semantic", "fts"], default="hybrid")
    ap.add_argument("--include-reference", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--full", action="store_true", help="print verbatim bodies")
    a = ap.parse_args()
    q = a.query or " ".join(a.text)
    if not q.strip():
        ap.error("provide a query")
    res = search(q, a)
    if a.json:
        if not a.full:
            for r in res:
                r.pop("body_md", None)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    if not res:
        print("No results.")
        return
    for i, r in enumerate(res, 1):
        pin = " [pinned]" if r["pinned"] else ""
        cos = f" cos={r['cosine']:.3f}" if r.get("cosine") is not None else ""
        print(f"{i}. {r['title']}{pin}")
        print(f"   id={r['id']}  kind={r['kind']}  category={r['category']}  quality={r['quality_tier']}  "
              f"score={r['score']:.4f} (fts#{r['fts_rank']} sem#{r['sem_rank']}{cos})")
        print(f"   tags={r['tags']}  tools={r['target_tools']}  source={r['source_url'] or ''}")
        if r.get("when_to_use"):
            print(f"   {r['when_to_use']}")
        if a.full:
            print("   ---- body ----")
            print(r["body_md"])
            print("   --------------")
    print()


if __name__ == "__main__":
    main()
