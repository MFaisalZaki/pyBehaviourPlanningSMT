"""What the diversity planners share: the result, the shortest plan length, the
plan set held in the solver, and the fill phase once every behaviour is held."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

import z3

from behaviour_planning_smt.behaviour_space import BehaviourSpace
from behaviour_planning_smt.diversity_model import BehaviourPlan
from behaviour_planning_smt.task import TIMEOUT, Deadline, Program

# Outcomes of a planning call.
COMPLETE = 'complete'        # k plans returned
EXHAUSTED = 'exhausted'      # fewer than k plans exist within the cost bound
UNSOLVABLE = 'unsolvable'    # no plan at all up to max_horizon
TIMED_OUT = 'timeout'        # the deadline passed; the plans found so far are returned

OnPlan = Callable[[BehaviourPlan], None]


@dataclass
class DiversePlanningResult:
    """The plan set of a planning call and how it came about."""

    indicator: str
    plans: list[BehaviourPlan]
    status: str
    optimal_length: int | None = None
    horizon: int | None = None
    logs: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.plans)

    def __iter__(self):
        return iter(self.plans)


class TimedOut(Exception):
    """The deadline passed during a solve."""


class Search:
    """One planning call: its solver, its deadline and the plans found so far."""

    def __init__(self, space: BehaviourSpace, k: int, deadline: Deadline, on_plan: OnPlan | None) -> None:
        self.space = space
        self.k = k
        self.plans: list[BehaviourPlan] = []
        self.logs: list[str] = []
        self._deadline = deadline
        self._on_plan = on_plan
        if deadline.passed():
            raise TimedOut
        self.program = Program(space.task)
        # Assumed while plans of new behaviours are wanted, dropped for the fill.
        self._new = z3.Bool('new_behaviour', self.program.ctx)
        self._behaviours: list[z3.BoolRef] = []

    def solve(self, *assumptions: z3.BoolRef) -> z3.ModelRef | None:
        """A model within the program's length, or None when there is none."""
        outcome, model = self.program.solve(self._deadline, *assumptions)
        if outcome == TIMEOUT:
            raise TimedOut
        return model

    def shortest(self, max_horizon: int) -> int | None:
        """Deepen the program to the length of a shortest plan, or None when no
        plan has at most `max_horizon` actions."""
        while self.solve(self.program.reached(self.program.length)) is None:
            if self.program.length >= max_horizon:
                return None
            self._extend()
        return self.program.length

    def _extend(self) -> None:
        if self._deadline.passed():
            raise TimedOut
        self.program.extend()

    def fix_horizon(self, horizon: int) -> None:
        """Deepen the program to the cost bound and state the behaviour space there."""
        while self.program.length < horizon:
            self._extend()
        self.program.solver.add(self.program.reached(horizon))
        self.space.model.encode(self.program)

    def find_new(self, *assumptions: z3.BoolRef) -> z3.ModelRef | None:
        """A model of a behaviour not held yet."""
        return self.solve(self._new, *assumptions)

    def take(self, model: z3.ModelRef) -> BehaviourPlan:
        """The model's plan joins the plan set and is not found again; nor is
        its behaviour by :meth:`find_new`."""
        plan = self.space.read(self.program, model)
        solver = self.program.solver
        false = z3.BoolVal(False, self.program.ctx)
        solver.add(z3.Or(false, *(z3.Not(variable) for variable in plan.variables)))
        if len(self._behaviours) == len(self.plans) and all(plan.behaviour != p.behaviour for p in self.plans):
            literals = self.space.model.literals(plan.behaviour)
            held = z3.Bool(f'behaviour_{len(self._behaviours)}', self.program.ctx)
            solver.add(held == z3.And(z3.Not(false), *literals))
            solver.add(z3.Implies(self._new, z3.Not(held)))
            self._behaviours.append(held)
        self.plans.append(plan)
        if self._on_plan is not None:
            self._on_plan(plan)
        return plan

    def fill(self) -> None:
        """One further plan per held behaviour and round, until there are k plans
        or none is left."""
        open_ = list(self._behaviours)
        while open_ and len(self.plans) < self.k:
            for behaviour in tuple(open_):
                model = self.solve(behaviour)
                if model is None:
                    open_.remove(behaviour)
                    continue
                self.take(model)
                if len(self.plans) >= self.k:
                    return


class DiversePlanner(ABC):
    """Base of the diversity planners.

    `plan(k)` returns up to `k` plans within the space's cost bound, chosen for
    the subclass's indicator. When the bound admits fewer behaviours than `k`,
    every further round adds one new plan per held behaviour. `timeout` is in
    seconds and for the whole call. `on_plan` is called with every plan as soon
    as it is found, so a caller that is stopped still has those.
    """

    indicator: str = ''

    def __init__(self, space: BehaviourSpace) -> None:
        self.space = space

    def plan(self, k: int, timeout: float | None = None, max_horizon: int = 1000,
             on_plan: OnPlan | None = None) -> DiversePlanningResult:
        if k < 1:
            raise ValueError(f'The number of plans must be positive, got {k}.')
        result = DiversePlanningResult(self.indicator, [], TIMED_OUT)
        try:
            search = Search(self.space, k, Deadline(timeout), on_plan)
            result.plans, result.logs = search.plans, search.logs
            result.status = self._run(search, result, max_horizon)
        except TimedOut:
            result.logs.append(f'Timed out with {len(result)} plans.')
        return result

    def _run(self, search: Search, result: DiversePlanningResult, max_horizon: int) -> str:
        shortest = search.shortest(max_horizon)
        if shortest is None:
            search.logs.append(f'No plan of up to {max_horizon} actions.')
            return UNSOLVABLE
        result.optimal_length, result.horizon = shortest, self.space.horizon_bound(shortest)
        search.logs.append(f'Shortest plan has {shortest} actions; cost bound {result.horizon}.')
        search.fix_horizon(result.horizon)
        self._select(search, shortest, result.horizon)
        search.logs.append(f'{len(search.plans)} distinct behaviours selected.')
        search.fill()
        return COMPLETE if len(search.plans) >= search.k else EXHAUSTED

    @abstractmethod
    def _select(self, search: Search, shortest: int, horizon: int) -> None:
        """Take up to k plans of distinct behaviours."""
