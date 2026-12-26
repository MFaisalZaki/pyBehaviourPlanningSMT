# Diversity indicators in the SMT planner: design

**Why.** The ASP behaviour planner (pyBehaviourPlanningASP at 5583339) plans for
B-Coverage and B-MaxSum, has a top-k version, and is evaluated with up-lab. The
SMT planner should do the same, so that the two can be compared like for like.

**Goals.** Planners for B-Coverage, B-MaxSum and top-k with the ASP planners'
rules; one deadline for a whole call; an up-lab engine and evaluation of SMT, ASP
and Forbid Iterative in one experiment; property-based tests.

**Non-goals.** Scoring plan sets here (Behaviour Spaces does it, in up-lab's
stage). B-MaxSum over `uv`, `fn`, `cb`: ASP defines no dissimilarity for them.
Numeric and oversubscription tasks in the new planners; `ForbiddenBehaviorSMTPlanner`
keeps serving them.

**Constraints from the user.** Third-party libraries instead of duplicated
functions; as much as possible inside the solver; cvc5 instead of z3 if better;
property-based tests, not unit test cases.

## Semantics (those of the ASP planner)

* Plans are sequential and unit-cost, and stop when the goal first holds. The
  bound is `floor(shortest length * quality_bound)`.
* `go`: each conjunctive goal atom's rank, the number of goals achieved strictly
  before it. Dissimilarity: the fraction of goals whose rank differs.
* `ru`: the number of listed objects among the plan's action arguments.
  Dissimilarity: difference in counts over `max(1, n - 1)`, at most 1.
* The model's dissimilarity is the mean over the features. No feature: top-k.
* B-Coverage: one cheapest plan per new behaviour, shortest lengths first.
* B-MaxSum: a shortest plan, then greedily the new behaviour with the largest sum
  of dissimilarities to the chosen ones, then its cheapest plan.
* Fewer behaviours than k: one further plan per behaviour per round.
* An add and a delete of the same fact by one action: the add wins.

The previous `go` merged "at the same time" with "later" and ignored what holds
initially; the previous `ru` matched object names as substrings (`truck1` in
`truck10`). Both are corrected in the old planner too, so its behaviour counts
can differ from earlier results.

## Approaches

**Solver.** Measured on this encoding, whole workload (deepening to the shortest
length, then up to 10 behaviours), 40 s of solver time:

| task | z3 QF_FD | cvc5 (`decision=internal`) |
|---|---|---|
| blocks 8-0 | 9.9 s | 12.2 s |
| depot 2 | 11.9 s | 21.1 s |
| driverlog 7 | 21.1 s, 10 behaviours | 40 s limit, 2 behaviours |
| satellite 3 | 2.1 s | 5.0 s |
| zenotravel 5 | 13.4 s | 27.1 s |

One run each. On single fresh queries cvc5 was sometimes faster (depot 2 unsat:
3.0 s against 4.0-4.6 s), but not on the incremental workload the planner has,
and it has no cardinality constraints. **Chosen: z3**, with its finite-domain
solver (`QF_FD`), about twice as fast as z3's default on four of the five tasks
compared at the shortest length.

**B-MaxSum objective.** `z3.Optimize` with soft constraints, or a loop that asks
for a better plan until there is none. Equal gains on four tasks, the loop 2 to 7
times faster (0.1/0.7, 0.4/1.2, 0.8/4.9, 3.4/8.2 s), and it has a plan at any
time. **Chosen: the loop.**

**Structure.** Extending `BehaviourSpaceSMT`, whose formula is built for one
length found by another planner, or a new behaviour space beside it. **Chosen:
the new one**: one incremental solver finds the shortest length and then selects
and fills, keeping what it has learned.

## What is reused

pyPMT's sequential encoder (transition and frame axioms); Unified Planning's
compilers and Fast Downward's grounder; Behaviour Spaces' declaration parser
(replacing two copies here); up-lab's `objects_of_kinds`; the ASP repository's
`eval/run.py`, instance list and Forbid Iterative engine, at a pinned commit.
