"""The Behaviour MaxSum planner."""

from __future__ import annotations

import z3

from behaviour_planning_smt.features.base import Terms
from behaviour_planning_smt.planners.base import DiversePlanner, Search, TimedOut


def _total(terms: Terms, model: z3.ModelRef) -> int:
    return sum(weight for literal, weight in terms if z3.is_true(model.eval(literal, model_completion=True)))


class BMaxSumPlanner(DiversePlanner):
    """Greedy B-MaxSum selection carried out by the planner itself.

    The first plan is a shortest one. Each further plan shows a new behaviour,
    adds the most to B-MaxSum among all plans within the cost bound, and is a
    cheapest such plan. The gain is a pseudo-Boolean sum in the solver, which is
    asked for a better plan until there is none.
    """

    indicator = 'B-MaxSum'

    def _select(self, search: Search, shortest: int, horizon: int) -> None:
        while len(search.plans) < search.k:
            chosen = [plan.behaviour for plan in search.plans]
            terms = self.space.model.similarity(chosen)
            model, proven = self._best(search, terms, shortest)
            if model is None:
                return
            search.take(model)
            gain = self.space.model.gain(len(chosen), _total(terms, model))
            search.logs.append(f'Plan {len(search.plans)}: marginal B-MaxSum gain {gain}'
                               + ('.' if proven else ', the best found in time.'))
            if not proven:
                raise TimedOut

    def _best(self, search: Search, terms: Terms, shortest: int) -> tuple[z3.ModelRef | None, bool]:
        """The model of a new behaviour with the least similarity to the chosen
        ones and then the least cost, and whether the search for it was
        completed. When the deadline passes, the best model so far."""
        solver, program = search.program.solver, search.program
        best = None
        solver.push()
        try:
            while True:
                model = search.find_new() if terms else search.find_new(program.at_most(shortest))
                if model is None:
                    break
                best = model
                similarity = _total(terms, best)
                if similarity == 0:
                    break
                solver.add(z3.PbLe(terms, similarity - 1))
            solver.pop()
            solver.push()
            if best is None:
                return None, True
            if terms:
                solver.add(z3.PbLe(terms, _total(terms, best)))
                for cost in range(shortest, len(program.read(best)[1])):
                    cheaper = search.find_new(program.at_most(cost))
                    if cheaper is not None:
                        return cheaper, True
            return best, True
        except TimedOut:
            if best is None:
                raise
            return best, False
        finally:
            solver.pop()
