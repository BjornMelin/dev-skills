#!/usr/bin/env python3
"""Configure and verify the prompt library skill (Cloudflare D1 + Vectorize v2).

  python3 scripts/setup.py --init --account-id <cloudflare-account-id> --d1-id <d1-database-id> \
      [--vectorize-index prompt-library-idx] [--api-token <token>]
      Writes $PROMPT_LIBRARY_CONFIG or ~/.config/prompt-library/config.json with 0600 permissions.
      An existing api_token is kept unless --api-token is given.

  python3 scripts/setup.py --check
      Read-only: resolves configuration and credentials, prints the D1 row count and
      Vectorize v2 index info. Writes nothing.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import promptlib as p  # noqa: E402


def write_config(a):
    path = p.config_path()
    data = {}
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8") or "{}")
            if isinstance(old, dict):
                data = old
        except Exception:
            data = {}
    data["account_id"] = a.account_id.strip()
    data["d1_database_id"] = a.d1_id.strip()
    data["vectorize_index"] = (a.vectorize_index or data.get("vectorize_index") or p.DEFAULT_VECTOR_INDEX).strip()
    if a.api_token:
        data["api_token"] = a.api_token.strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.chmod(str(tmp), 0o600)
    os.replace(str(tmp), str(path))
    os.chmod(str(path), 0o600)
    print("wrote %s (mode %s)" % (path, oct(path.stat().st_mode & 0o777)))
    print("  account_id=%s  d1_database_id=%s  vectorize_index=%s  api_token=%s" % (
        data["account_id"], data["d1_database_id"], data["vectorize_index"], "set" if data.get("api_token") else "not set"))


def check():
    c = p.require_config()
    src = c["sources"]
    print("config file: %s%s" % (p.config_path(), "" if p.config_path().is_file() else " (not present)"))
    print("account_id:      %s  [%s]" % (c["account_id"], src["account_id"]))
    print("d1_database_id:  %s  [%s]" % (c["d1_database_id"], src["d1_database_id"]))
    print("vectorize_index: %s  [%s]" % (c["vectorize_index"], src["vectorize_index"]))
    print("embedding_model: %s  [%s]" % (c["embedding_model"], src["embedding_model"]))
    ok = True
    try:
        print("credential:      %s" % p.token_source())
    except SystemExit as e:
        print(e)
        return 1
    try:
        rows = p.d1("SELECT COUNT(*) AS n FROM prompts")[0]["n"]
        print("D1: OK, prompts rows = %s" % rows)
    except Exception as e:
        ok = False
        print("D1: FAILED: %s" % e)
    try:
        info = p.vectorize_info()
        print("Vectorize: OK, index %s vectors = %s, dimensions = %s" % (
            c["vectorize_index"], info.get("vectorCount"), info.get("dimensions")))
    except Exception as e:
        ok = False
        print("Vectorize: FAILED: %s" % e)
    try:
        tax = p.load_taxonomy()
        print("taxonomy: OK, %d categories (%s)" % (len(tax["categories"]), p.TAXONOMY_PATH.name))
    except Exception as e:
        ok = False
        print("taxonomy: FAILED: %s" % e)
    print("check:", "OK" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--init", action="store_true", help="write the user config file")
    ap.add_argument("--check", action="store_true", help="verify D1 + Vectorize connectivity (read-only)")
    ap.add_argument("--account-id")
    ap.add_argument("--d1-id")
    ap.add_argument("--vectorize-index")
    ap.add_argument("--api-token")
    a = ap.parse_args()
    if not (a.init or a.check):
        ap.error("pass --init and/or --check")
    if a.init:
        if not (a.account_id and a.d1_id):
            ap.error("--init requires --account-id and --d1-id")
        write_config(a)
    if a.check:
        sys.exit(check())


if __name__ == "__main__":
    main()
