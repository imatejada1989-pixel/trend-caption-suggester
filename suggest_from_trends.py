"""Trend Caption Suggester: offline trend-to-caption drafts.

Reads local trend JSON (one file per platform), runs a stdlib merge/rank,
writes per-channel caption, title and series suggestions, and stops.
Nothing is published or scheduled. A live trend scan is refused.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from caption_guard import (  # noqa: E402
    CaptionBlocked,
    guard_text,
    shape_problems,
)

MERGE_SCRIPT = ROOT / "doomscroll_merge.py"

ACCOUNTS = {
    "channel_a": {"platform": "instagram",
                  "series_pool": ("Stay or Crash", "Open-World Test")},
    "channel_b": {"platform": "tiktok",
                  "series_pool": ("Stay or Crash", "Open-World Test")},
    "channel_c": {"platform": "youtube",
                  "series_pool": ("Stay or Crash", "Open-World Test")},
    "channel_d": {"platform": "youtube",
                  "series_pool": ("Wait for the Face", "Replay This")},
    "channel_e": {"platform": "instagram",
                  "series_pool": ("Scene Cuts",)},
    "channel_f": {"platform": "tiktok",
                  "series_pool": ("Scene Cuts",)},
}

HASHTAGS = {
    "channel_a": "#GTA6 #GTAVI #Reels #GTA6Clips #ViceCity #Leonida #PS5 #CreatorMoments",
    "channel_b": "#GTA6 #fyp #GTA6Clips #ViceCity",
    "channel_c": "#GTA6 #Shorts #PS5 #GTA6Clips #ViceCity",
    "channel_d": "#GTA6 #Shorts #GTA6Reactions #CreatorClips #ViceCity #PS5",
    "channel_e": "#GTA6 #GTAVI #Reels #SceneClips #Leonida #ViceCityVibes #ClipArchive #GrandTheftAuto6",
    "channel_f": "#GTA6 #SceneClips #ViceCity #Leonida",
}

CRASH_WORDS = re.compile(
    r"\b(crash|crashes|chase|shootout|robbery|gunfight|wreck|lost it|"
    r"walked away|stay or leave|fight|spin out)\b",
    re.I,
)
WORLD_WORDS = re.compile(
    r"\b(open world|map|explore|exploring|grind|first look|streets|vice city walk)\b",
    re.I,
)
FACE_WORDS = re.compile(r"\b(reaction|face|look away|wasn't ready|lost it)\b", re.I)
REPLAY_WORDS = re.compile(r"\b(replay|rewind|blink|watch again|slow[- ]mo)\b", re.I)

CREATORS = (
    "Nova Plays", "Pixel Pilot", "Retro Riley", "Combo Casey", "Arcade Ari",
    "Joystick Jo",
)

# Patterns are split so this file never contains a raw credential name or host.
SECRET_PATTERNS = (
    re.compile("TREG" + "_TOKEN", re.I),
    re.compile(r"\$file:", re.I),
    re.compile("/" + "workspace/"),
    re.compile("/" + "home/"),
    re.compile("/" + "Users/"),
    re.compile(r"phc_[A-Za-z0-9]+"),
    re.compile(r"Bearer\s+\S+", re.I),
    re.compile(r"sk[-_]live[-_]", re.I),
)

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{1,30}$")


def _load_merge():
    path = MERGE_SCRIPT
    spec = importlib.util.spec_from_file_location("doomscroll_merge", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load merge script")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pick_series(text: str, account: str) -> str:
    pool = ACCOUNTS[account]["series_pool"]
    if pool == ("Scene Cuts",):
        return "Scene Cuts"
    if "Replay This" in pool and REPLAY_WORDS.search(text):
        return "Replay This"
    if "Wait for the Face" in pool and FACE_WORDS.search(text):
        return "Wait for the Face"
    if "Stay or Crash" in pool and CRASH_WORDS.search(text):
        return "Stay or Crash"
    if "Open-World Test" in pool and WORLD_WORDS.search(text):
        return "Open-World Test"
    return pool[0]


def pick_creator(item: dict[str, Any]) -> str:
    text = item.get("text") or ""
    for name in CREATORS:
        if re.search(rf"\b{re.escape(name)}\b", text, re.I):
            return name
    author = item.get("author")
    if isinstance(author, str) and author.strip() and _IDENT_RE.match(author.strip().lstrip("@")):
        handle = author.strip().lstrip("@")
        return handle
    return "this creator"


def _hook_from_title(title: str) -> str:
    stem = title.replace(" | GTA 6", "")
    return stem if stem[-1:] in ".?!" else stem + "."


def judge_ranked(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply the skill's judge step: drop engagement bait; keep HN/PH as intel, not clip picks."""
    bait_re = re.compile(
        r"giveaway|free download|comment\s+ai|my course|token shill",
        re.I,
    )
    intel_sources = {"hn", "hackernews", "producthunt", "product_hunt"}
    clips: list[dict[str, Any]] = []
    intel: list[dict[str, Any]] = []
    bait: list[dict[str, Any]] = []
    for item in items:
        text = item.get("text") or ""
        if bait_re.search(text):
            bait.append(item)
        elif (item.get("source") or "") in intel_sources:
            intel.append(item)
        else:
            clips.append(item)
    return clips, intel, bait


def _hook_and_engage(account: str, creator: str, series: str) -> tuple[str, str, str | None]:
    title = None
    if account == "channel_a":
        if series == "Open-World Test":
            hook, engage = f"{creator} vs the open world.", "Would you keep exploring, or turn back?"
        else:
            hook, engage = f"{creator}: would you stay or leave?", "Stay or leave — what would you do?"
    elif account == "channel_b":
        if series == "Open-World Test":
            hook, engage = f"{creator} vs the open world", "Would you keep exploring, or turn back?"
        else:
            hook, engage = f"{creator}, would you stay or leave?", "What would you do in that moment?"
    elif account == "channel_c":
        if series == "Open-World Test":
            title = f"{creator} vs the open world | GTA 6"
        else:
            title = f"{creator}: would you stay or leave? | GTA 6"
        hook, engage = _hook_from_title(title), "Would you stay, or walk away?"
    elif account == "channel_d":
        if series == "Replay This":
            title = f"Replay this {creator} moment | GTA 6"
            hook, engage = f"Replay this {creator} moment.", "Blink and you miss it — would you rewind?"
        else:
            title = f"Don't look away from {creator} | GTA 6"
            hook, engage = f"Don't look away from {creator}.", "Watch the face at the end, then tell me if you saw it coming."
    elif account == "channel_e":
        hook, engage = f"Scene cut: {creator} in Vice City", "Would you send this to a friend, or keep it?"
    else:  # channel_f
        hook, engage = f"Scene cut: {creator} in Vice City", "Would you send this to a friend, or keep it?"
    return hook, engage, title


def build_caption(account: str, creator: str, series: str) -> dict[str, Any]:
    hook, engage, title = _hook_and_engage(account, creator, series)
    tags = HASHTAGS[account]
    summary = f"{hook}\n{engage}\n{tags}"
    platform = ACCOUNTS[account]["platform"]
    fields: dict[str, str | None] = {"summary": summary}
    if title is not None:
        fields["title"] = title
    record: dict[str, Any] = {
        "account": account,
        "platform": platform,
        "series": series,
        "summary": summary,
        "title": title,
        "hashtags": tags,
        "guard": "pass",
        "shape": [],
        "violations": [],
    }
    try:
        guard_text(fields, account=account, context="trend_caption_suggest")
    except CaptionBlocked as exc:
        record["guard"] = "blocked"
        record["violations"] = exc.violations
        return record
    for field_name, text in fields.items():
        if text:
            for pat in SECRET_PATTERNS:
                if pat.search(text):
                    record["guard"] = "blocked"
                    record["violations"] = [{"field": field_name, "rule": "secret_pattern", "match": pat.pattern}]
                    return record
    problems = shape_problems(platform, summary, title)
    record["shape"] = problems
    return record


def parse_source_args(pairs: list[str]) -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    for raw in pairs:
        if "=" not in raw:
            raise SystemExit(f"source must be SOURCE=FILE, got {raw!r}")
        src, path = raw.split("=", 1)
        p = Path(path)
        if not p.is_file():
            raise SystemExit(f"missing source file: {p}")
        out.append((src, p))
    return out


def run_merge(sources: list[tuple[str, Path]], *, since: str, seen: Path | None, top: int) -> dict[str, Any]:
    merge = _load_merge()
    now = datetime.now(tz=ET).timestamp()
    # Use the extracted main() against copies so a --seen file in fixtures is not mutated
    # in place; call the functions directly for a structured result.
    m = re.fullmatch(r"(\d+)([hdw])", since)
    if not m:
        raise SystemExit("--since takes 6h, 2d or 1w")
    span = int(m.group(1)) * {"h": 3600, "d": 86400, "w": 604800}[m.group(2)]
    items: list[dict[str, Any]] = []
    old = 0
    for src, path in sources:
        doc = json.loads(path.read_text(encoding="utf-8"))
        for row in merge.rows(doc):
            item = merge.item(src, row, now)
            created = item["created"]
            if created and now - created > span:
                old += 1
            elif item["text"] or item["url"]:
                items.append(item)
    feed = merge.rank(items, span, now)
    dupes = len(items) - len(feed)
    shown_before = 0
    seen_set: set[str] = set()
    if seen is not None and seen.exists():
        try:
            raw = json.loads(seen.read_text(encoding="utf-8"))
            seen_set = set(raw) if isinstance(raw, list) else set()
        except (OSError, ValueError):
            seen_set = set()

        def key(x: dict[str, Any]) -> str:
            return x["url"] or x["text"][:80]

        shown_before = sum(key(x) in seen_set for x in feed)
        feed = [x for x in feed if key(x) not in seen_set]
    counts: dict[str, int] = {}
    for x in feed:
        counts[x["source"]] = counts.get(x["source"], 0) + 1
    return {
        "since": since,
        "top": top,
        "now_et": datetime.now(tz=ET).isoformat(),
        "ranked": feed[:top],
        "counts": counts,
        "dropped_old": old,
        "dropped_duplicates": dupes,
        "dropped_seen": shown_before,
        "seen_keys_loaded": len(seen_set),
    }


def suggestions_from_ranked(ranked: list[dict[str, Any]], *, topic: str, window: str, coverage: dict[str, Any]) -> dict[str, Any]:
    clips, intel, bait = judge_ranked(ranked)
    coverage = {
        **coverage,
        "clip_picks": len(clips),
        "intel_only": len(intel),
        "dropped_bait": len(bait),
    }
    suggestions: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    for i, item in enumerate(clips, start=1):
        creator = pick_creator(item)
        text = item.get("text") or ""
        per_account: dict[str, Any] = {}
        series_by_account: dict[str, str] = {}
        story_blocked = False
        for account in ACCOUNTS:
            series = pick_series(text, account)
            series_by_account[account] = series
            cap = build_caption(account, creator, series)
            per_account[account] = cap
            if cap["guard"] != "pass":
                story_blocked = True
                blocked.append({"story_index": i, "account": account, "violations": cap["violations"]})
        suggestions.append({
            "story_index": i,
            "creator": creator,
            "story": (text[:180] or item.get("url") or "untitled trend"),
            "url": item.get("url") or "",
            "platform": item.get("source"),
            "score": item.get("score"),
            "engagement": {k: item.get(k) for k in ("views", "likes", "comments", "shares")},
            "series_by_account": series_by_account,
            "captions": per_account,
            "needs_approval": True,
            "ready_for_review": not story_blocked,
        })
    return {
        "generated_at_et": datetime.now(tz=ET).strftime("%Y-%m-%d %-I:%M %p ET"),
        "timezone": "America/New_York",
        "topic": topic,
        "window": window,
        "source": "local sample or saved trend-search JSON, not a live scan",
        "live_scan": False,
        "coverage": coverage,
        "ranked_count": len(ranked),
        "clip_pick_count": len(clips),
        "suggestions": suggestions,
        "blocked": blocked,
        "intel": [{"text": x.get("text"), "url": x.get("url"), "source": x.get("source"), "score": x.get("score")} for x in intel],
        "dropped_bait": [{"text": x.get("text"), "url": x.get("url"), "source": x.get("source")} for x in bait],
        "needs_approval": True,
        "not_done": [
            "no scheduling-tool writes",
            "no publish or schedule",
            "no live trend scan",
            "no account sign-up",
            "no render-pipeline changes",
        ],
    }


def render_markdown(doc: dict[str, Any]) -> str:
    cov = doc["coverage"]
    lines = [
        f"# Trend caption suggestions (staged, not published)",
        "",
        f"Generated {doc['generated_at_et']}. Offline dry run only. Nothing was posted or scheduled.",
        "",
        f"Topic: **{doc['topic']}** · window **{doc['window']}** · {doc.get('clip_pick_count', doc['ranked_count'])} clip picks"
        + f" from {doc['ranked_count']} merged posts.",
        "",
        "Coverage: "
        + ", ".join(f"{k} {v}" for k, v in sorted((cov.get('counts') or {}).items()))
        + f"; dropped {cov.get('dropped_old', 0)} older, {cov.get('dropped_duplicates', 0)} duplicates, {cov.get('dropped_seen', 0)} already seen.",
        "",
        "Every caption below needs human approval before anyone applies it to a scheduled post.",
        "",
    ]
    for s in doc["suggestions"]:
        flag = "ready for review" if s["ready_for_review"] else "held by caption_guard"
        lines.append(f"## Story {s['story_index']}: {s['creator']} ({flag})")
        lines.append("")
        lines.append(s["story"])
        if s["url"]:
            lines.append(f"Link: {s['url']} · {s['platform']} · score {s['score']}")
        lines.append("")
        for account, cap in s["captions"].items():
            status = cap["guard"]
            lines.append(f"- **{account}** ({cap['platform']}, {cap['series']}) — guard: {status}")
            if cap.get("title"):
                lines.append(f"  - Title: {cap['title']}")
            hook = (cap.get("summary") or "").split("\n")[0]
            lines.append(f"  - Hook: {hook}")
        lines.append("")
    intel = doc.get("intel") or []
    if intel:
        lines.append("## Intel only (not a clip pick)")
        lines.append("")
        for row in intel:
            lines.append(f"- {row.get('text')} · {row.get('source')} · {row.get('url')}")
        lines.append("")
    bait = doc.get("dropped_bait") or []
    if bait:
        lines.append("## Dropped as engagement bait")
        lines.append("")
        for row in bait:
            lines.append(f"- {row.get('text')} · {row.get('url')}")
        lines.append("")
    if doc["blocked"]:
        lines.append("## Held by caption_guard")
        lines.append("")
        for b in doc["blocked"]:
            lines.append(f"- Story {b['story_index']} / {b['account']}: {b['violations']}")
        lines.append("")
    lines.append("No live trend scan was started. A live scan would need an external trend service account and credits.")
    lines.append("")
    return "\n".join(lines)


def refuse_live(flag: bool) -> None:
    if flag:
        raise SystemExit(
            "Stopped: a live trend scan needs an external trend service account, a login, and credits. "
            "No sign-up, no network call, and no spend was made."
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write per-channel caption suggestions from local trend files.")
    parser.add_argument("--topic", default="GTA 6")
    parser.add_argument("--since", default="24h")
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--seen", type=Path, default=None, help="JSON list of already-shown URLs/text keys")
    parser.add_argument("--source", action="append", default=[], help="SOURCE=FILE (repeatable)")
    parser.add_argument("--out", type=Path, default=ROOT / "dry_run" / "suggestions.json")
    parser.add_argument("--live", action="store_true", help="refused: would require an external trend service account")
    args = parser.parse_args(argv)
    refuse_live(args.live)
    if not args.source:
        raise SystemExit("pass one or more --source PLATFORM=FILE")
    sources = parse_source_args(args.source)
    coverage = run_merge(sources, since=args.since, seen=args.seen, top=args.top)
    doc = suggestions_from_ranked(
        coverage["ranked"], topic=args.topic, window=args.since, coverage=coverage
    )
    out = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out.with_suffix(".md")
    md.write_text(render_markdown(doc), encoding="utf-8")
    print(f"wrote {out}")
    print(f"wrote {md}")
    print(f"{len(doc['suggestions'])} suggestions, {len(doc['blocked'])} caption_guard holds, nothing published")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
