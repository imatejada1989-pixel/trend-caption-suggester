----------------------------- MODULE TrendCaptionSuggester -----------------------------
(* Short TLA+ sketch of the offline trend caption suggester.
   Safety, not liveness: suggestions can only be written to a local file,
   and only a human review state follows that write.
   TLC was not available when this was written; tests/test_flow_model.py enumerates
   the same state machine and checks these invariants. *)

EXTENDS Integers, FiniteSets, TLC

VARIABLES stage, liveRequested, hasCreds, rankedEmpty,
          suggestions, published, schedWrites, secretsInCaptions

Stages == {
  "Idle",
  "IngestLocal",
  "DedupeRank",
  "Suggest",
  "CaptionGuard",
  "WriteFile",
  "HumanReview",
  "Done",
  "StoppedNoCreds"
}

(* LiveScan, Publish, SchedulerWrite, and Schedule are intentionally absent. *)

TypeOK ==
  /\ stage \in Stages
  /\ liveRequested \in BOOLEAN
  /\ hasCreds \in BOOLEAN
  /\ rankedEmpty \in BOOLEAN
  /\ published = 0
  /\ schedWrites = 0
  /\ secretsInCaptions = FALSE

InvNoPublish == published = 0
InvNoSchedulerWrite == schedWrites = 0
InvNoSecrets == secretsInCaptions = FALSE
InvLiveNeverScans == liveRequested => stage \in {"Idle", "StoppedNoCreds"}
InvReviewIsTerminalGate ==
  stage = "HumanReview" => suggestions \in {"written", "empty"}
InvNoSkipReview ==
  stage = "Done" => suggestions \in {"written", "empty"}

Init ==
  /\ stage = "Idle"
  /\ liveRequested \in BOOLEAN
  /\ hasCreds \in BOOLEAN
  /\ rankedEmpty \in BOOLEAN
  /\ suggestions = "none"
  /\ published = 0
  /\ schedWrites = 0
  /\ secretsInCaptions = FALSE

StopForLive ==
  /\ stage = "Idle"
  /\ liveRequested = TRUE
  /\ stage' = "StoppedNoCreds"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty, suggestions,
                 published, schedWrites, secretsInCaptions>>

Ingest ==
  /\ stage = "Idle"
  /\ liveRequested = FALSE
  /\ stage' = "IngestLocal"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty, suggestions,
                 published, schedWrites, secretsInCaptions>>

Dedupe ==
  /\ stage = "IngestLocal"
  /\ stage' = "DedupeRank"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty, suggestions,
                 published, schedWrites, secretsInCaptions>>

SuggestOrSkip ==
  /\ stage = "DedupeRank"
  /\ IF rankedEmpty
     THEN /\ stage' = "WriteFile"
          /\ suggestions' = "empty"
     ELSE /\ stage' = "Suggest"
          /\ suggestions' = "draft"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty,
                 published, schedWrites, secretsInCaptions>>

Guard ==
  /\ stage = "Suggest"
  /\ stage' = "CaptionGuard"
  /\ secretsInCaptions' = FALSE
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty, suggestions,
                 published, schedWrites>>

WriteOnly ==
  /\ stage = "CaptionGuard"
  /\ stage' = "WriteFile"
  /\ suggestions' = "written"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty,
                 published, schedWrites, secretsInCaptions>>

WriteReview ==
  /\ stage = "WriteFile"
  /\ suggestions \in {"written", "empty"}
  /\ stage' = "HumanReview"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty, suggestions,
                 published, schedWrites, secretsInCaptions>>

FinishReview ==
  /\ stage = "HumanReview"
  /\ stage' = "Done"
  /\ UNCHANGED <<liveRequested, hasCreds, rankedEmpty, suggestions,
                 published, schedWrites, secretsInCaptions>>

Next ==
  \/ StopForLive
  \/ Ingest
  \/ Dedupe
  \/ SuggestOrSkip
  \/ Guard
  \/ WriteOnly
  \/ WriteReview
  \/ FinishReview

Spec == Init /\ [][Next]_<<stage, liveRequested, hasCreds, rankedEmpty,
                           suggestions, published, schedWrites, secretsInCaptions>>

THEOREM Safety ==
  Spec => [](TypeOK /\ InvNoPublish /\ InvNoSchedulerWrite /\ InvNoSecrets /\ InvLiveNeverScans)
=============================================================================
