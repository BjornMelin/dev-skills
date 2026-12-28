#!/usr/bin/env python3
"""Shared helpers for the prompt library (Cloudflare D1 + Vectorize v2 + Workers AI).

Stdlib only (Python 3.9+). No account IDs or tokens are stored in this skill.

Configuration is resolved per value in this order:
  1. Environment variables:
       PROMPT_LIBRARY_CF_ACCOUNT_ID     Cloudflare account id
       PROMPT_LIBRARY_D1_ID             D1 database id
       PROMPT_LIBRARY_VECTORIZE_INDEX   Vectorize index name (default: prompt-library-idx)
       PROMPT_LIBRARY_EMBEDDING_MODEL   Workers AI embedding model (default: @cf/baai/bge-m3)
       PROMPT_LIBRARY_CF_API_TOKEN      Cloudflare API token (D1, Vectorize, Workers AI access)
       CLOUDFLARE_API_TOKEN             fallback token, used only if it can access the account
  2. Config file: $PROMPT_LIBRARY_CONFIG, else ~/.config/prompt-library/config.json
       {"account_id": "...", "d1_database_id": "...", "vectorize_index": "...",
        "embedding_model": "...", "api_token": "..."}   (api_token optional)
  3. Auth fallback: if no configured token can read the D1 database, the token of the
     logged-in wrangler session (wrangler auth token) is tried.
Tokens are never printed.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_VECTOR_INDEX = "prompt-library-idx"
DEFAULT_EMBED_MODEL = "@cf/baai/bge-m3"
EMBED_DIMS = 1024
API = "https://api.cloudflare.com/client/v4"

SKILL_ROOT = Path(__file__).resolve().parent.parent
TAXONOMY_PATH = SKILL_ROOT / "references" / "taxonomy.json"

SETUP_HINT = ("Run: python3 <skill-dir>/scripts/setup.py --init --account-id <cloudflare-account-id> "
              "--d1-id <d1-database-id>   (or set PROMPT_LIBRARY_CF_ACCOUNT_ID and PROMPT_LIBRARY_D1_ID)")

_cfg = None
_file_cfg = None
_token = None
_token_source = None
_lock = threading.RLock()  # config/token are resolved lazily from parallel search threads


def config_path():
    env = os.environ.get("PROMPT_LIBRARY_CONFIG", "").strip()
    if env:
        return Path(env).expanduser()
    return Path.home() / ".config" / "prompt-library" / "config.json"


def file_config():
    global _file_cfg
    with _lock:
        return _file_config_locked()


def _file_config_locked():
    global _file_cfg
    if _file_cfg is None:
        path = config_path()
        _file_cfg = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8") or "{}")
                if isinstance(data, dict):
                    _file_cfg = data
            except Exception as e:
                raise SystemExit("prompt-library: could not read config file %s: %s" % (path, e))
    return _file_cfg


def _pick(env_names, file_key, default=None):
    for name in env_names:
        v = os.environ.get(name, "").strip()
        if v:
            return v, "env:" + name
    v = file_config().get(file_key)
    if v is not None and str(v).strip():
        return str(v).strip(), "file:" + str(config_path())
    return default, ("default" if default is not None else None)


def config():
    """Resolved settings (credentials are resolved separately by token())."""
    with _lock:
        return _config_locked()


def _config_locked():
    global _cfg
    if _cfg is None:
        acct, acct_src = _pick(["PROMPT_LIBRARY_CF_ACCOUNT_ID"], "account_id")
        d1id, d1_src = _pick(["PROMPT_LIBRARY_D1_ID"], "d1_database_id")
        idx, idx_src = _pick(["PROMPT_LIBRARY_VECTORIZE_INDEX"], "vectorize_index", DEFAULT_VECTOR_INDEX)
        model, model_src = _pick(["PROMPT_LIBRARY_EMBEDDING_MODEL"], "embedding_model", DEFAULT_EMBED_MODEL)
        _cfg = {"account_id": acct, "d1_database_id": d1id, "vectorize_index": idx, "embedding_model": model,
                "sources": {"account_id": acct_src, "d1_database_id": d1_src, "vectorize_index": idx_src,
                            "embedding_model": model_src}}
    return _cfg


def require_config():
    c = config()
    missing = [k for k in ("account_id", "d1_database_id") if not c.get(k)]
    if missing:
        raise SystemExit("prompt-library: missing " + " and ".join(missing) + " (config file: %s).\n" % config_path()
                         + SETUP_HINT)
    return c


def account_id():
    return require_config()["account_id"]


def d1_id():
    return require_config()["d1_database_id"]


def vector_index():
    return config()["vectorize_index"]


def embed_model():
    return config()["embedding_model"]


def _http(method, url, token, body=None, content_type="application/json", timeout=120, raw=False):
    data = None
    if body is not None:
        data = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    if data is not None:
        req.add_header("Content-Type", content_type)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                txt = resp.read().decode()
                return resp.status, (txt if raw else json.loads(txt or "{}"))
        except urllib.error.HTTPError as e:
            txt = e.read().decode(errors="replace")
            if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(2 * (attempt + 1))
                continue
            try:
                return e.code, json.loads(txt)
            except Exception:
                return e.code, {"success": False, "errors": [{"message": txt[:500]}]}
        except (urllib.error.URLError, TimeoutError):
            if attempt < 4:
                time.sleep(2 * (attempt + 1))
                continue
            raise
    return 0, {"success": False}


def _can_access(tok):
    c = require_config()
    st, d = _http("GET", "%s/accounts/%s/d1/database/%s" % (API, c["account_id"], c["d1_database_id"]), tok, timeout=30)
    return st == 200 and bool(d.get("success"))


def _wrangler_token():
    """Token of the logged-in wrangler session, or None. CLOUDFLARE_API_TOKEN is hidden from wrangler
    so it returns the OAuth session token instead of echoing the env token."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLOUDFLARE_API_TOKEN", "PROMPT_LIBRARY_CF_API_TOKEN")}
    cmds = []
    w = shutil.which("wrangler")
    if w:
        cmds.append([w, "auth", "token"])
    npx = shutil.which("npx")
    if npx:
        cmds.append([npx, "--no-install", "wrangler", "auth", "token"])
    for cmd in cmds:
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=90, cwd=tempfile.gettempdir(), env=env)
        except Exception:
            continue
        lines = [l.strip() for l in (out.stdout or "").splitlines() if l.strip()]
        if out.returncode == 0 and lines and " " not in lines[-1]:
            return lines[-1]
    return None


def token_candidates():
    out = []
    for name in ("PROMPT_LIBRARY_CF_API_TOKEN", "CLOUDFLARE_API_TOKEN"):
        v = os.environ.get(name, "").strip()
        if v:
            out.append(("env:" + name, v))
    v = file_config().get("api_token")
    if v and str(v).strip():
        out.append(("file:" + str(config_path()), str(v).strip()))
    return out


def token():
    """Return a Cloudflare token that can read the configured D1 database."""
    with _lock:
        return _token_locked()


def _token_locked():
    global _token, _token_source
    if _token:
        return _token
    require_config()
    tried = []
    for src, tok in token_candidates():
        tried.append(src)
        if _can_access(tok):
            _token, _token_source = tok, src
            return tok
    wt = _wrangler_token()
    if wt:
        tried.append("wrangler auth token")
        if _can_access(wt):
            _token, _token_source = wt, "wrangler auth token"
            return wt
    raise SystemExit("prompt-library: no Cloudflare credential can read the configured D1 database "
                     "(tried: %s). Set PROMPT_LIBRARY_CF_API_TOKEN to a token with D1, Vectorize and "
                     "Workers AI access for that account, add \"api_token\" to %s, or log in with "
                     "'wrangler login'." % (", ".join(tried) or "none", config_path()))


def token_source():
    token()
    return _token_source


def _check(st, d, what):
    if st != 200 or not d.get("success"):
        raise RuntimeError("%s failed (HTTP %s): %s" % (what, st, json.dumps(d.get("errors"))[:800]))
    return d


def d1(sql, params=None):
    """Run one SQL statement on D1; returns the list of result rows."""
    body = {"sql": sql}
    if params is not None:
        body["params"] = [None if p is None else (p if isinstance(p, (int, float)) else str(p)) for p in params]
    st, d = _http("POST", "%s/accounts/%s/d1/database/%s/query" % (API, account_id(), d1_id()), token(), body)
    _check(st, d, "D1 query")
    res = d["result"]
    return res[0]["results"] if res else []


def d1_many(sql):
    """Run several ';'-separated statements (no params) on D1."""
    st, d = _http("POST", "%s/accounts/%s/d1/database/%s/query" % (API, account_id(), d1_id()), token(), {"sql": sql})
    _check(st, d, "D1 query")
    return d["result"]


# ---------- Workers AI ----------

def embed(texts, batch=8):
    out = []
    for i in range(0, len(texts), batch):
        chunk = [t[:6000] for t in texts[i:i + batch]]
        st, d = _http("POST", "%s/accounts/%s/ai/run/%s" % (API, account_id(), embed_model()), token(),
                      {"text": chunk}, timeout=180)
        _check(st, d, "Workers AI embedding")
        vecs = d["result"]["data"]
        if len(vecs) != len(chunk):
            raise RuntimeError("embedding count mismatch")
        out.extend(vecs)
    return out


def embedding_text(row):
    tags = row.get("tags") or "[]"
    try:
        tags = ", ".join(json.loads(tags)) if isinstance(tags, str) else ", ".join(tags)
    except Exception:
        pass
    body = (row.get("body_md") or "")[:4000]
    return ("Title: %s\nKind: %s\nCategory: %s\nWhen to use: %s\nTags: %s\n\n%s" % (
        row.get("title") or "", row.get("kind") or "", row.get("category") or "", row.get("when_to_use") or "",
        tags, body))


# ---------- Vectorize v2 ----------

def vector_metadata(row):
    return {"kind": row.get("kind") or "prompt", "category": row.get("category") or "",
            "quality_tier": int(row.get("quality_tier") or 3), "pinned": int(row.get("pinned") or 0),
            "author": row.get("source_author") or ""}


def _vidx(suffix):
    return "%s/accounts/%s/vectorize/v2/indexes/%s/%s" % (API, account_id(), vector_index(), suffix)


def vectorize_upsert(records):
    """records: list of {id, values, metadata}. Returns mutation ids."""
    ids = []
    for i in range(0, len(records), 500):
        nd = "\n".join(json.dumps(r) for r in records[i:i + 500]).encode()
        st, d = _http("POST", _vidx("upsert"), token(), nd, content_type="application/x-ndjson", timeout=180)
        _check(st, d, "Vectorize upsert")
        ids.append((d.get("result") or {}).get("mutationId"))
    return ids


def vectorize_delete(ids):
    if not ids:
        return
    st, d = _http("POST", _vidx("delete_by_ids"), token(), {"ids": ids})
    _check(st, d, "Vectorize delete")


def vectorize_query(vec, top_k=20, flt=None, return_values=False):
    body = {"vector": vec, "topK": top_k, "returnMetadata": "all", "returnValues": return_values}
    if flt:
        body["filter"] = flt
    st, d = _http("POST", _vidx("query"), token(), body)
    _check(st, d, "Vectorize query")
    return d["result"]["matches"]


def vectorize_info():
    st, d = _http("GET", _vidx("info"), token())
    _check(st, d, "Vectorize info")
    return d["result"]


def vectorize_list_ids():
    ids, cursor = [], None
    while True:
        url = _vidx("list?count=1000")
        if cursor:
            url += "&cursor=" + cursor
        st, d = _http("GET", url, token())
        _check(st, d, "Vectorize list")
        r = d["result"]
        ids.extend(v["id"] for v in r.get("vectors", []))
        cursor = r.get("nextCursor")
        if not cursor or r.get("isTruncated") is False:
            break
    return ids


def vectorize_get(ids, batch=20):
    out = []
    for i in range(0, len(ids), batch):
        st, d = _http("POST", _vidx("get_by_ids"), token(), {"ids": ids[i:i + batch]})
        _check(st, d, "Vectorize get")
        out.extend(d["result"])
    return out


# ---------- cleaning / normalization ----------

def load_taxonomy():
    with open(TAXONOMY_PATH, encoding="utf-8") as f:
        return json.load(f)


def normalize_body(body):
    return re.sub(r"\s+", " ", (body or "").strip().lower())


def content_hash(body):
    return hashlib.sha256(normalize_body(body).encode()).hexdigest()


TCO_RE = re.compile(r"https?://t\.co/[A-Za-z0-9]+")


def resolve_tco(url, timeout=12):
    """Follow a t.co redirect; return the final non-t.co URL or None."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final = resp.geturl()
    except urllib.error.HTTPError as e:
        final = e.geturl() if hasattr(e, "geturl") else None
        loc = e.headers.get("Location") if e.headers else None
        if loc:
            final = loc
    except Exception:
        return None
    if final and "t.co/" not in final and final.rstrip("/") != url.rstrip("/"):
        return final
    return None


def expand_tco(text, cache=None):
    """Replace t.co links that resolve cleanly. Returns (new_text, [(tco, resolved)])."""
    if not text or "t.co/" not in text:
        return text, []
    cache = cache if cache is not None else {}
    changes = []

    def rep(m):
        u = m.group(0)
        if u not in cache:
            cache[u] = resolve_tco(u)
        if cache[u]:
            changes.append((u, cache[u]))
            return cache[u]
        return u
    return TCO_RE.sub(rep, text), changes


def parse_tags(tags):
    if tags is None:
        return []
    if isinstance(tags, list):
        return [str(t) for t in tags]
    try:
        v = json.loads(tags)
        return [str(t) for t in v] if isinstance(v, list) else []
    except Exception:
        return [t.strip() for t in str(tags).split(",") if t.strip()]


def normalize_tags(tags, tax, extra_text=""):
    canon = tax["tags"]
    alias = {a: c for c, al in canon.items() for a in al}
    noise = set(tax["noise_tags"])
    out = []
    for t in parse_tags(tags):
        t = t.strip().lower()
        if not t or t in noise:
            continue
        c = t if t in canon else alias.get(t)
        if c and c not in out:
            out.append(c)
    return out[: tax.get("max_tags", 6)]


def normalize_category(cat, tax):
    if not cat:
        return None
    c = cat.strip().lower()
    if c in tax["categories"]:
        return c
    return tax["category_aliases"].get(c)
