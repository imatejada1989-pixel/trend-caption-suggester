"""Tests for the offline trend caption suggester."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MERGE_SCRIPT = ROOT / "doomscroll_merge.py"
from fixtures.make_sample import write_fixtures  # noqa: E402
from lint_side_effects import check_file, check_merge_has_no_network, SCAN_FILES  # noqa: E402
from suggest_from_trends import (  # noqa: E402
    build_caption,
    judge_ranked,
    main,
    pick_series,
    pick_creator,
    refuse_live,
    run_merge,
)


class MergeSelftest(unittest.TestCase):
    def test_bundled_merge_script_selftest_passes(self):
        path = MERGE_SCRIPT
        bundled = path.read_text(encoding="utf-8")
        self.assertIn("def rank(", bundled)
        self.assertIn('if __name__ == "__main__":', bundled)
        proc = subprocess.run(
            [sys.executable, str(path), "--selftest"],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("ok", proc.stdout.strip())


class MergeFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="trendfix_"))
        # write fixtures into a copy so parallel tests don't clash
        self.fix_dir = self.tmp / "fixtures"
        self.fix_dir.mkdir()
        # make_sample writes into its own HERE; call then copy
        originals = write_fixtures()
        self.paths = {}
        for name, src in originals.items():
            dest = self.fix_dir / src.name
            shutil.copy(src, dest)
            self.paths[name] = dest
        # work on a copy of seen so fixtures/seen.json is not the only copy
        self.seen_copy = self.tmp / "seen.json"
        shutil.copy(self.paths["seen"], self.seen_copy)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_drops_old_duplicates_and_seen(self):
        sources = [(k, self.paths[k]) for k in ("tiktok", "x", "youtube", "reddit", "hn")]
        result = run_merge(sources, since="24h", seen=self.seen_copy, top=20)
        urls = [x["url"] for x in result["ranked"]]
        self.assertGreater(result["dropped_old"], 0)
        self.assertGreater(result["dropped_duplicates"], 0)
        self.assertGreaterEqual(result["dropped_seen"], 1)
        self.assertFalse(any("video/999" in (u or "") for u in urls), "10-day-old tiktok should drop")
        # duplicate tiktok URL should appear at most once
        self.assertEqual(sum(1 for u in urls if u == "https://www.tiktok.com/@clips/video/1001"), 1)
        self.assertFalse(any("seen999" in (u or "") for u in urls))
        # cross-platform Nova Plays crash and other in-window stories remain
        texts = " ".join(x["text"] for x in result["ranked"])
        self.assertIn("Nova Plays", texts)
        self.assertIn("Pixel Pilot", texts)
        self.assertIn("Retro Riley", texts)


class CaptionsAndGuard(unittest.TestCase):
    def test_captions_pass_guard_and_shape(self):
        for account in (
            "channel_a", "channel_b", "channel_c",
            "channel_d", "channel_e", "channel_f",
        ):
            series = pick_series("Nova Plays crash in Vice City", account)
            cap = build_caption(account, "Nova Plays", series)
            self.assertEqual(cap["guard"], "pass", (account, cap))
            self.assertEqual(cap["shape"], [], (account, cap))
            self.assertNotIn("?.", (cap.get("summary") or "") + (cap.get("title") or ""))
            if account in ("channel_c", "channel_d"):
                self.assertTrue(cap["title"].endswith("| GTA 6"))
                self.assertLessEqual(len(cap["title"]), 69)

    def test_clip_number_is_blocked(self):
        # Force a bad creator label through the hook.
        cap = build_caption("channel_a", "Clip 146 star", "Stay or Crash")
        self.assertEqual(cap["guard"], "blocked")
        rules = {v["rule"] for v in cap["violations"]}
        self.assertTrue(rules & {"user_pattern", "clip_number", "clip_glued"})

    def test_series_mapping(self):
        self.assertEqual(pick_series("a brutal crash in vice city", "channel_a"), "Stay or Crash")
        self.assertEqual(pick_series("he keeps exploring the map", "channel_c"), "Open-World Test")
        self.assertEqual(pick_series("replay this getaway", "channel_d"), "Replay This")
        self.assertEqual(pick_series("watch the face", "channel_d"), "Wait for the Face")
        self.assertEqual(pick_series("anything at all", "channel_e"), "Scene Cuts")

    def test_creator_from_text(self):
        self.assertEqual(pick_creator({"text": "Wow Nova Plays popped off", "author": "other"}), "Nova Plays")

    def test_judge_drops_bait_and_keeps_hn_as_intel(self):
        clips, intel, bait = judge_ranked([
            {"text": "Nova Plays crash in Vice City", "source": "tiktok", "url": "u1"},
            {"text": "giveaway comment AI for my GTA 6 course free download", "source": "tiktok", "url": "u2"},
            {"text": "Show HN: a GTA 6 map explorer", "source": "hn", "url": "u3"},
        ])
        self.assertEqual([c["url"] for c in clips], ["u1"])
        self.assertEqual([c["url"] for c in bait], ["u2"])
        self.assertEqual([c["url"] for c in intel], ["u3"])


class DryRunAndRefusals(unittest.TestCase):
    def test_live_flag_exits(self):
        with self.assertRaises(SystemExit) as ctx:
            refuse_live(True)
        self.assertIn("Stopped", str(ctx.exception))
        with tempfile.TemporaryDirectory() as raw:
            out = Path(raw) / "suggestions.json"
            with self.assertRaises(SystemExit):
                main(["--live", "--source", "x=missing.json", "--out", str(out)])
            self.assertFalse(out.exists())

    def test_dry_run_writes_only_suggestion_files(self):
        write_fixtures()
        with tempfile.TemporaryDirectory() as raw:
            out = Path(raw) / "suggestions.json"
            seen_copy = Path(raw) / "seen.json"
            shutil.copy(ROOT / "fixtures" / "seen.json", seen_copy)
            argv = [
                "--topic", "GTA 6",
                "--since", "24h",
                "--seen", str(seen_copy),
                "--out", str(out),
                "--source", f"tiktok={ROOT / 'fixtures' / 'tiktok.json'}",
                "--source", f"x={ROOT / 'fixtures' / 'x.json'}",
                "--source", f"youtube={ROOT / 'fixtures' / 'youtube.json'}",
                "--source", f"reddit={ROOT / 'fixtures' / 'reddit.json'}",
                "--source", f"hn={ROOT / 'fixtures' / 'hn.json'}",
            ]
            self.assertEqual(main(argv), 0)
            self.assertTrue(out.exists())
            self.assertTrue(out.with_suffix(".md").exists())
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertFalse(doc["live_scan"])
            self.assertTrue(doc["needs_approval"])
            self.assertGreaterEqual(len(doc["suggestions"]), 1)
            self.assertTrue(doc.get("dropped_bait"))
            self.assertTrue(doc.get("intel"))
            joined = " ".join(s["story"] for s in doc["suggestions"]).lower()
            self.assertNotIn("giveaway", joined)
            self.assertIn("no scheduling-tool writes", doc["not_done"])
            for s in doc["suggestions"]:
                for cap in s["captions"].values():
                    blob = (cap.get("summary") or "") + (cap.get("title") or "")
                    self.assertNotIn("$file:", blob)
                    self.assertNotIn("/" + "workspace/", blob)
                    self.assertNotIn("TREG" + "_TOKEN", blob)
            # only the two suggestion files were created in the out dir
            names = sorted(p.name for p in Path(raw).iterdir() if p.name != "seen.json")
            self.assertEqual(names, ["suggestions.json", "suggestions.md"])


class SideEffectLint(unittest.TestCase):
    def test_integration_modules_have_no_forbidden_calls(self):
        issues = []
        for path in SCAN_FILES:
            issues.extend(check_file(path))
        issues.extend(check_merge_has_no_network(MERGE_SCRIPT))
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main()
