"""Enumerate the suggester state machine and check the TLA-style safety invariants.

This is a stand-in model check because TLC was not available.
The TLA+ sketch in flow.tla states the same properties.
"""
from __future__ import annotations

import itertools
import unittest

STAGES = (
    "Idle",
    "IngestLocal",
    "DedupeRank",
    "Suggest",
    "CaptionGuard",
    "WriteFile",
    "HumanReview",
    "Done",
    "StoppedNoCreds",
)

# These stages must not exist in the implementation.
FORBIDDEN_STAGES = ("LiveScan", "Publish", "SchedulerWrite", "Schedule", "Delete")


def successors(stage: str, *, live_requested: bool, has_creds: bool, empty_ranked: bool) -> list[str]:
    if stage == "Idle":
        if live_requested:
            return ["StoppedNoCreds"]  # creds would still require approval; we never take LiveScan
        return ["IngestLocal"]
    if stage == "IngestLocal":
        return ["DedupeRank"]
    if stage == "DedupeRank":
        return ["Suggest"] if not empty_ranked else ["WriteFile"]
    if stage == "Suggest":
        return ["CaptionGuard"]
    if stage == "CaptionGuard":
        return ["WriteFile"]
    if stage == "WriteFile":
        return ["HumanReview"]
    if stage == "HumanReview":
        return ["Done"]
    if stage in {"Done", "StoppedNoCreds"}:
        return []
    raise AssertionError(f"unknown stage {stage}")


def reachable() -> set[tuple]:
    """Every reachable (stage, live, creds, empty) from Idle, all flag combinations."""
    seen = set()
    for live, creds, empty in itertools.product((False, True), repeat=3):
        stack = [("Idle", live, creds, empty)]
        while stack:
            state = stack.pop()
            if state in seen:
                continue
            seen.add(state)
            stage, live_r, has_c, empty_r = state
            for nxt in successors(stage, live_requested=live_r, has_creds=has_c, empty_ranked=empty_r):
                stack.append((nxt, live_r, has_c, empty_r))
    return seen


class FlowInvariants(unittest.TestCase):
    def test_forbidden_stages_unreachable(self):
        stages = {s[0] for s in reachable()}
        for bad in FORBIDDEN_STAGES:
            self.assertNotIn(bad, stages)
        self.assertTrue(stages <= set(STAGES))

    def test_live_request_never_scans(self):
        live_states = {s for s in reachable() if s[1] is True}
        self.assertTrue(live_states)
        self.assertTrue(all(s[0] in {"Idle", "StoppedNoCreds"} for s in live_states))
        # Even if creds are imagined present, we still stop.
        with_creds = {s for s in live_states if s[2] is True}
        self.assertTrue(with_creds)
        self.assertTrue(all(s[0] != "IngestLocal" for s in with_creds))

    def test_human_review_is_the_only_exit_after_write(self):
        after_write = set()
        for stage, live, creds, empty in reachable():
            if stage == "WriteFile":
                after_write.update(successors(stage, live_requested=live, has_creds=creds, empty_ranked=empty))
        self.assertEqual(after_write, {"HumanReview"})

    def test_no_edge_to_publish(self):
        for stage, live, creds, empty in reachable():
            nxt = successors(stage, live_requested=live, has_creds=creds, empty_ranked=empty)
            self.assertNotIn("Publish", nxt)
            self.assertNotIn("SchedulerWrite", nxt)
            self.assertNotIn("LiveScan", nxt)


if __name__ == "__main__":
    unittest.main()
