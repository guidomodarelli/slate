----------------------------- MODULE review_gate -----------------------------
EXTENDS Naturals, Sequences

\* Each level abstracts a result checked against the actual recording, not a rating.
Levels == {"missing", "unlinked", "mismatch", "backed"}
MaxOpenings == 3
VARIABLES route, evidence, selection, current, outcome
vars == <<route, evidence, selection, current, outcome>>
Selections == IF Len(evidence) = 1 THEN {"unexplored", "ready"}
              ELSE {"unexplored", "sameFamily", "sameMotive", "ready"}

Init ==
    /\ route \in {"save", "replace", "hook"}
    /\ \E count \in 1..MaxOpenings :
          /\ route = "hook" => count > 1
          /\ evidence = [index \in 1..count |-> "missing"]
    /\ current = FALSE
    /\ selection = "unexplored"
    /\ outcome = "draft"

Review ==
    /\ evidence' \in [DOMAIN evidence -> Levels]
    /\ selection' \in Selections
    /\ current' = TRUE
    /\ UNCHANGED <<route, outcome>>

\* A change to even one word, shot or alternative closing expires the review.
Edit ==
    /\ current
    /\ current' = FALSE
    /\ UNCHANGED <<route, evidence, selection, outcome>>

AddHook ==
    /\ Len(evidence) < MaxOpenings
    /\ route' = "hook"
    /\ evidence' = Append(evidence, "missing")
    /\ selection' = "unexplored"
    /\ current' = FALSE
    /\ UNCHANGED outcome

Backed == \A index \in DOMAIN evidence : evidence[index] = "backed"
CanWrite == current /\ Backed /\ selection = "ready"
Submit ==
    /\ outcome' = IF CanWrite THEN "written" ELSE "refused"
    /\ UNCHANGED <<route, evidence, selection, current>>

Next ==
    \/ /\ outcome = "draft"
       /\ (Review \/ Edit \/ AddHook \/ Submit)
    \/ /\ outcome # "draft"
       /\ UNCHANGED vars

NoStaleWrite == outcome = "written" => current
EveryOpening == outcome = "written" =>
                \A index \in DOMAIN evidence : evidence[index] \notin {"missing", "unlinked", "mismatch"}
CatalogCovered == outcome = "written" => selection # "unexplored"
Varied == outcome = "written" => selection \notin {"sameFamily", "sameMotive"}
CompleteCanPass == outcome = "refused" =>
                   ~current \/ selection # "ready" \/ \E index \in DOMAIN evidence : evidence[index] # "backed"

\* Negative controls selected only in temporary TLC configurations.
SkipHook == route = "hook" \/ (current /\ Backed /\ selection = "ready")
IgnoreEdit == Backed /\ selection = "ready"
OnlyFirst == current /\ evidence[1] = "backed" /\ selection = "ready"
SkipCatalog == current /\ Backed /\ selection \in {"unexplored", "ready"}
SkipVariety == current /\ Backed /\ selection # "unexplored"
=============================================================================
