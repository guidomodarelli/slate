----------------------------- MODULE review_gate -----------------------------
EXTENDS Naturals, Sequences

\* Each level abstracts a result checked against the actual recording, not a rating.
Levels == {"missing", "unlinked", "mismatch", "backed"}
MaxOpenings == 3
VARIABLES route, evidence, current, outcome
vars == <<route, evidence, current, outcome>>

Init ==
    /\ route \in {"save", "replace", "hook"}
    /\ \E count \in 1..MaxOpenings :
          /\ route = "hook" => count > 1
          /\ evidence = [index \in 1..count |-> "missing"]
    /\ current = FALSE
    /\ outcome = "draft"

Review ==
    /\ evidence' \in [DOMAIN evidence -> Levels]
    /\ current' = TRUE
    /\ UNCHANGED <<route, outcome>>

\* A change to even one word, shot or alternative closing expires the review.
Edit ==
    /\ current
    /\ current' = FALSE
    /\ UNCHANGED <<route, evidence, outcome>>

AddHook ==
    /\ Len(evidence) < MaxOpenings
    /\ route' = "hook"
    /\ evidence' = Append(evidence, "missing")
    /\ current' = FALSE
    /\ UNCHANGED outcome

CanWrite == current /\ \A index \in DOMAIN evidence : evidence[index] = "backed"
Submit ==
    /\ outcome' = IF CanWrite THEN "written" ELSE "refused"
    /\ UNCHANGED <<route, evidence, current>>

Next ==
    \/ /\ outcome = "draft"
       /\ (Review \/ Edit \/ AddHook \/ Submit)
    \/ /\ outcome # "draft"
       /\ UNCHANGED vars

NoStaleWrite == outcome = "written" => current
EveryOpening == outcome = "written" =>
                \A index \in DOMAIN evidence : evidence[index] \notin {"missing", "unlinked", "mismatch"}
CompleteCanPass == outcome = "refused" =>
                   ~current \/ \E index \in DOMAIN evidence : evidence[index] # "backed"

\* Negative controls selected only in temporary TLC configurations.
SkipHook == route = "hook" \/ (current /\ \A index \in DOMAIN evidence : evidence[index] = "backed")
IgnoreEdit == \A index \in DOMAIN evidence : evidence[index] = "backed"
OnlyFirst == current /\ evidence[1] = "backed"
=============================================================================
