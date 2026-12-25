"""caption_guard: checks every suggested caption and title before it is written.

Rules: no clip numbers, sequence numbers, timestamps or file references in any
caption or title; no profanity, slurs or wording likely to trip platform
moderation; per-platform hashtag caps and YouTube title shape.

Extracted from the caption guard used by the original project, keeping only the
text checks the suggester calls (find_violations, moderation_problems,
guard_text, shape_problems). The blocked-caption log and the post-payload
checks are not included, so this module never writes a file.
"""
from __future__ import annotations

import re

USER_PATTERN = re.compile(r"clip\s*#?\d+|#\d+\b|\(\s*#?\d+\s*\)", re.I)

RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("user_pattern", USER_PATTERN),
    ("clip_number", re.compile(r"\bclip\s*[#.:\-]?\s*\d+", re.I)),
    ("clip_glued", re.compile(r"clip\d+", re.I)),
    ("hash_number", re.compile(r"(?<![A-Za-z0-9_])#\s?\d+\b")),
    ("paren_number", re.compile(r"\(\s*#?\d+\s*\)")),
    ("episode", re.compile(r"\b(?:ep|episode)\.?\s*#?\d+\b", re.I)),
    ("part", re.compile(r"\b(?:part|pt)\.?\s*#?\d+\b", re.I)),
    ("volume", re.compile(r"\b(?:vol|volume)\.?\s*#?\d+\b", re.I)),
    ("split", re.compile(r"\bsplit\s*#?\d+\b", re.I)),
    ("ranking", re.compile(r"\b(?:top\s*\d+|no\.\s*\d+|number\s+\d+|nr\.?\s*\d+)\b", re.I)),
    ("timestamp_name", re.compile(r"\b\d{1,3}h\d{1,2}m\d{1,2}s\b", re.I)),
    ("vod_timestamp", re.compile(r"\b(?:vod|stream|video|clip)?\s*(?:mark|timestamp|time\s*stamp|timecode)\b\s*[:\-@]?\s*\d{1,3}:\d{2}(?::\d{2})?", re.I)),
    ("clock_timestamp", re.compile(r"(?<![\d:])\d{1,3}:\d{2}:\d{2}(?![\d:])")),
    ("at_timestamp", re.compile(r"\b(?:at|@)\s*\d{1,3}:\d{2}(?::\d{2})?\s*(?:in|into|of|on)\b", re.I)),
    # Stream-position phrases: "59 min into the stream", "3h 19m in",
    # "Timestamp: 28 min into the VOD", "At 25 min into the stream", "Found 21 min into the stream".
    ("min_into", re.compile(r"\b\d{1,3}\s*(?:m|min|mins|minutes?)\s+(?:in|into)\b", re.I)),
    ("hm_in", re.compile(r"\b\d{1,2}\s*h(?:rs?|ours?)?\s*\d{1,2}\s*m(?:in|ins|inutes?)?\s+(?:in|into)\b", re.I)),
    ("into_stream", re.compile(r"\binto\s+(?:the\s+|his\s+|her\s+|their\s+)?(?:live\s*)?(?:stream|vod|broadcast|livestream)\b", re.I)),
    ("timestamp_label", re.compile(r"\btime\s*-?\s*stamp\s*:", re.I)),
    ("file_extension", re.compile(r"\.(?:mp4|mov|m4v|webm|mkv|avi|png|jpe?g|gif|json|csv)\b", re.I)),
    ("file_token", re.compile(r"\$file:", re.I)),
    ("workspace_path", re.compile("/" + "workspace/|/" + "home/|/" + "Users/|/cursor/stores/", re.I)),
    ("file_url", re.compile(r"files\.lead" r"connectorhq\.com|\bfile/[0-9a-f]{20,}", re.I)),
)

# Per-platform hashtag caps: YouTube 3-8, Instagram 5-10, TikTok 3-6.
HASHTAG_CAPS: dict[str, tuple[int, int]] = {
    "youtube": (3, 8),
    "instagram": (5, 10),
    "tiktok": (3, 6),
}
YT_TITLE_MAX = 69  # "under 70 characters"

_HASHTAG = re.compile(r"(?<![A-Za-z0-9_])#[A-Za-z][A-Za-z0-9_]*")


class CaptionBlocked(ValueError):
    """A caption, title or post text broke the hard constraint. Never send it."""

    def __init__(self, message: str, violations: list[dict[str, str]]):
        super().__init__(message)
        self.violations = violations


def find_violations(text: str | None) -> list[dict[str, str]]:
    """Every rule that matches text. Empty list means clean."""
    if text is None:
        return []
    out: list[dict[str, str]] = []
    for name, pat in RULES:
        for m in pat.finditer(text):
            out.append({"rule": name, "match": m.group(0)})
    return out


def is_clean(text: str | None) -> bool:
    return not find_violations(text)


def hashtags(text: str) -> list[str]:
    return _HASHTAG.findall(text or "")


def shape_problems(platform: str, summary: str, title: str | None = None) -> list[str]:
    """Viral-shape checks: a hook line exists, hashtag count within cap, YT title shape."""
    problems: list[str] = []
    if not summary or not summary.strip():
        return ["empty summary"]
    lines = [ln for ln in summary.split("\n")]
    body = [ln for ln in lines if ln.strip() and not ln.strip().startswith("#")]
    if len(body) < 2:
        problems.append("needs a hook line plus an engagement line")
    elif len(body[0].strip()) < 8:
        problems.append("hook line too short")
    tags = hashtags(summary)
    lo, hi = HASHTAG_CAPS[platform]
    if not lo <= len(tags) <= hi:
        problems.append(f"{len(tags)} hashtags, {platform} wants {lo}-{hi}")
    if len({t.lower() for t in tags}) != len(tags):
        problems.append("duplicate hashtags")
    if lines and lines[-1].strip() and not lines[-1].strip().startswith("#"):
        problems.append("hashtags must be the last line")
    if platform == "youtube":
        if not title or not title.strip():
            problems.append("youtube title missing")
        else:
            if len(title) > YT_TITLE_MAX:
                problems.append(f"youtube title {len(title)} chars, max {YT_TITLE_MAX}")
            if not title.rstrip().endswith("| GTA 6"):
                problems.append("youtube title must end with '| GTA 6'")
    return problems


def guard_text(fields: dict[str, str | None], *, post_id: str = "", account: str = "",
               context: str = "") -> None:
    """Raise CaptionBlocked if any named field is empty, has numbers, file references, or flag-prone wording."""
    violations: list[dict[str, str]] = []
    for name, text in fields.items():
        if text is None:
            continue
        if name in ("summary", "title") and not text.strip():
            violations.append({"field": name, "rule": "empty", "match": ""})
        for v in find_violations(text):
            violations.append({"field": name, **v})
        for m in moderation_problems(text):
            violations.append({"field": name, "rule": "moderation", "match": m})
    if violations:
        raise CaptionBlocked(f"blocked caption {post_id or ''}: {violations[:4]}", violations)


MODERATION_WORDS = frozenset({
    # profanity
    "shit", "shits", "shitty", "bullshit", "fuck", "fucking", "fucked", "fucker",
    "fucks", "bitch", "bitches", "asshole", "assholes", "ass", "bastard",
    "bastards", "crap", "piss", "pissed", "dick", "dicks", "cock", "cocks",
    "pussy", "slut", "sluts", "whore", "whores", "cunt", "cunts",
    "motherfucker", "motherfuckers",
    # slurs
    "nigger", "niggers", "nigga", "niggas", "fag", "fags", "faggot", "faggots",
    "retard", "retarded", "retards", "tranny",
    # crime / weapon words likely to trip platform filters
    "gun", "guns", "pistol", "pistols", "smg", "rifle", "rifles", "shotgun",
    "shotguns", "rob", "robs", "robbed", "robbing", "robbery", "robber",
    "robbers", "steal", "steals", "stole", "stolen", "stealing", "jacking",
    "carjack", "carjacking", "carjacked", "murder", "murdered", "murdering",
    "murderer", "shoot",
})

MODERATION_PHRASES = (
    "dumping rounds",
    "dump rounds",
    "dumped rounds",
    "gun out",
    "opens fire",
    "open fire",
    "opening fire",
    "opened fire",
)

# Phrases that may contain a flagged token but are acceptable scene names.
MODERATION_ALLOWED_PHRASES = (
    "shooting range",
)

_MOD_WORD_RE = re.compile(r"[A-Za-z']+")


def _mask_allowed_moderation_phrases(text: str) -> str:
    masked = text
    for phrase in MODERATION_ALLOWED_PHRASES:
        masked = re.sub(re.escape(phrase), lambda m: " " * len(m.group(0)), masked, flags=re.I)
    return masked


def moderation_problems(text: str | None) -> list[str]:
    """Flag profanity, slurs, and wording likely to trip platform moderation.

    Returns human-readable matches. An empty list means the text is clear.
    """
    if text is None or not str(text).strip():
        return []
    raw = str(text)
    masked = _mask_allowed_moderation_phrases(raw)
    problems: list[str] = []
    low = masked.lower()
    for phrase in MODERATION_PHRASES:
        if phrase in low:
            problems.append(f"moderation phrase: {phrase}")
    seen = set()
    for m in _MOD_WORD_RE.finditer(masked):
        word = m.group(0).lower().strip("'")
        if word in MODERATION_WORDS and word not in seen:
            seen.add(word)
            problems.append(f"moderation word: {word}")
    return problems


