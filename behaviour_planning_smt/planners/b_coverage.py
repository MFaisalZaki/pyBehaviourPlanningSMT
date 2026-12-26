"""The Behaviour Coverage planner."""

from __future__ import annotations

from behaviour_planning_smt.planners.base import DiversePlanner, Search


class BCoveragePlanner(DiversePlanner):
    """Maximises B-Coverage: one plan per distinct behaviour, as many as `k`.

    Behaviours are collected from the shortest plan length up to the cost bound,
    so each is met first at the least cost that admits it and its plan is a
    cheapest one.
    """

    indicator = 'B-Coverage'

    def _select(self, search: Search, shortest: int, horizon: int) -> None:
        for cost in range(shortest, horizon + 1):
            while len(search.plans) < search.k:
                model = search.find_new(search.program.at_most(cost))
                if model is None:
                    break
                search.take(model)
