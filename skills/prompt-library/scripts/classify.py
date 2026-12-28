#!/usr/bin/env python3
"""Deterministic classification + normalization rules shared by the migration and ingest CLI."""
import json, re
from pathlib import Path
import promptlib as pl

# Locked taxonomy shipped with this skill (references/taxonomy.json), resolved relative to this file.
TAXONOMY_PATH = Path(__file__).resolve().parent.parent / "references" / "taxonomy.json"

VISUAL_TAGS = {"video", "imagegen", "motion-design", "video-analysis"}
DATA_TAGS = {"spreadsheets", "analytics"}

KIND_LABEL = {"prompt": "prompt", "snippet": "short reusable instruction", "persona": "agent-team persona setup",
              "checklist": "checklist", "reference": "link/reference pointer"}
CAT_LABEL = {"coding": "coding", "agent-ops": "agent setup and operations", "design-ui": "design and UI",
             "writing": "writing", "research": "research", "product-strategy": "product, marketing and strategy",
             "prompt-engineering": "prompting technique", "visual-media": "image/video/visual media",
             "data-ml": "data and ML", "productivity": "productivity and planning", "personas": "agent personas",
             "reference": "reference"}


def classify_category(row, tags_norm, kind, tax):
    old = (row.get("category") or "").strip().lower()
    raw_tags = set(pl.parse_tags(row.get("tags")))
    title = (row.get("title") or "").lower()
    if kind == "persona" or "roster" in raw_tags or "agent-team" in raw_tags:
        return "personas"
    if kind == "reference":
        return "reference"
    if raw_tags & VISUAL_TAGS or re.search(r"\b(imagegen|midjourney|launch film|motion design)\b", title):
        return "visual-media"
    if raw_tags & DATA_TAGS:
        return "data-ml"
    if old == "experimental":
        if raw_tags & {"delusional", "ambition", "rageprompt", "short-prompt"}:
            return "prompt-engineering"
        return "coding"
    c = pl.normalize_category(old, tax)
    return c or "productivity"


def is_reference(row):
    body = (row.get("body_md") or "").strip()
    stripped = re.sub(r"https?://\S+", "", body).strip()
    if re.search(r"https?://", body) and len(stripped) < 80:
        return True
    return False


def classify_kind(row):
    raw_tags = set(pl.parse_tags(row.get("tags")))
    body = (row.get("body_md") or "").strip()
    title = (row.get("title") or "").lower()
    if "roster" in raw_tags or "agent-team" in raw_tags:
        return "persona"
    if is_reference(row):
        return "reference"
    bullets = len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)]|\[[ x]\])\s+", body))
    if ("checklist" in raw_tags or "checklist" in title) and bullets >= 3:
        return "checklist"
    if len(body) < 220:
        return "snippet"
    return "prompt"


def structured(body):
    return bool(re.search(r"(?m)^\s*(?:#{1,6}\s|[-*•]\s|\d+[.)]\s)", body)) or body.count("\n") >= 6


def quality_tier(row, kind):
    body = (row.get("body_md") or "").strip()
    n = len(body)
    if (row.get("id") or "").startswith("bjorn-"):
        return 5
    if kind == "reference" or n < 80:
        return 1
    if kind == "persona":
        return 2
    if n < 220:
        return 2
    if n >= 600 and structured(body):
        return 4
    if n >= 1500:
        return 4
    return 3


TOOL_PATTERNS = [
    ("claude-code", r"claude[ -]?code|\bclaude\b|\bopus\b|\bsonnet\b|\bhaiku\b|\bfable\b|anthropic|claude\.md"),
    ("codex", r"\bcodex\b|\bgpt-?\d|\bastra\b|openai"),
    ("cursor", r"\bcursor\b"),
    ("chatgpt", r"chatgpt"),
    ("grok", r"grok"),
    ("gemini", r"gemini"),
    ("image", r"imagegen|midjourney|nano banana|image gen|dall-?e|flux"),
    ("video", r"\bveo\b|\bsora\b|video gen|blender|three\.js"),
]


def target_tools(row, category):
    text = " ".join([row.get("title") or "", row.get("body_md") or "", row.get("tags") or "", row.get("notes") or "",
                     row.get("source_author") or ""]).lower()
    tools = [t for t, pat in TOOL_PATTERNS if re.search(pat, text)]
    if category == "visual-media" and not ({"image", "video"} & set(tools)):
        tools.append("video" if "video" in text else "image")
    return tools or ["generic"]


def when_to_use(title, kind, category, tags_norm):
    t = (title or "").strip().rstrip(".")
    label = KIND_LABEL.get(kind, "prompt")
    cat = CAT_LABEL.get(category, category)
    extra = [x for x in tags_norm if x.replace("-", " ") not in t.lower()][:3]
    s = f"Use this {label} when you want to: {t}. Topic: {cat}"
    if extra:
        s += "; tags: " + ", ".join(extra)
    return s + "."
