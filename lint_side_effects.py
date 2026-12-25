"""Deterministic checks: the suggester must not post, call a scheduling tool, or go online.

Scans only the project's own Python modules (not tests, not docs).
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SCAN_FILES = (
    ROOT / "suggest_from_trends.py",
    ROOT / "caption_guard.py",
    ROOT / "lint_side_effects.py",
    ROOT / "fixtures" / "make_sample.py",
)

# Patterns that must never appear as runtime behavior in integration code.
# Mentions inside this file's PATTERN list are allowed only here, as data.
FORBIDDEN_IMPORTS = {
    "requests",
    "httpx",
    "urllib",
    "urllib.request",
    "urllib3",
    "socket",
    "subprocess",
    "http.client",
    "posthog",
    "aiohttp",
}

FORBIDDEN_NAME_FRAGMENTS = (
    "execute_operation",
    "create-post",
    "edit-post",
    "delete-post",
    "leadconnector",
    "instagram.post.create",
    "tweet.write",
    "TREG_TOKEN",
    "treg.to",
    "eu.i.posthog.com",
)

# Allowlisted because this linter itself has to name the bans.
ALLOW_IN = {ROOT / "lint_side_effects.py"}


def _iter_strings(node: ast.AST):
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            yield child.value, child.lineno


def check_file(path: Path) -> list[str]:
    issues: list[str] = []
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_IMPORTS or alias.name in FORBIDDEN_IMPORTS:
                    issues.append(f"{path.name}:{node.lineno}: forbidden import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.split(".")[0] in FORBIDDEN_IMPORTS or mod in FORBIDDEN_IMPORTS:
                issues.append(f"{path.name}:{node.lineno}: forbidden import from {mod}")
    if path in ALLOW_IN:
        return issues
    # In production modules, banned fragments may not appear even in strings
    # or comments, except a live-scan refusal that must not include a registrable URL.
    for frag in FORBIDDEN_NAME_FRAGMENTS:
        # comments and source text
        for i, line in enumerate(source.splitlines(), start=1):
            if frag in line:
                issues.append(f"{path.name}:{i}: forbidden fragment {frag!r}")
    return issues


def check_merge_has_no_network(merge_path: Path) -> list[str]:
    issues: list[str] = []
    if not merge_path.exists():
        return [f"missing extracted merge script: {merge_path}"]
    tree = ast.parse(merge_path.read_text(encoding="utf-8"), filename=str(merge_path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                names = [node.module or ""]
            for name in names:
                root = name.split(".")[0]
                if root not in {"json", "math", "re", "sys", "time", "datetime"}:
                    issues.append(f"{merge_path.name}:{node.lineno}: merge script import not stdlib-safe: {name}")
    text = merge_path.read_text(encoding="utf-8")
    for frag in ("requests", "httpx", "urllib", "socket", "subprocess", "treg.to", "execute_operation"):
        if re.search(rf"\b{re.escape(frag)}\b", text):
            issues.append(f"{merge_path.name}: forbidden fragment {frag!r} in merge script")
    return issues


def main() -> int:
    issues: list[str] = []
    for path in SCAN_FILES:
        if not path.exists():
            issues.append(f"missing {path}")
            continue
        issues.extend(check_file(path))
    merge = ROOT / "doomscroll_merge.py"
    if merge.exists():
        issues.extend(check_merge_has_no_network(merge))
    if issues:
        print("FAIL")
        for item in issues:
            print(item)
        return 1
    print(f"ok: {len(SCAN_FILES)} project files, no scheduling-tool / social-post / network calls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
