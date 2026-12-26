"""Forbid Iterative followed by a Behaviour Spaces selection, as the Unified
Planning engine up-lab runs next to the SMT behaviour planners.

The SMT planners plan for a diversity indicator; Forbid Iterative (FI) does
not know the diversity model, so this is the two-phase baseline: FI's top-k
planner generates a pool of the cheapest plans within the cost bound, and
``extract`` of
`Behaviour Spaces <https://github.com/MFaisalZaki/BehaviourSpaces4DiversityPlanning>`_
selects k of them for B-Coverage or B-MaxSum, under the diversity model the SMT
planners are given.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from math import floor
from typing import IO, Any

import unified_planning as up
from behaviour_spaces import BehaviourSpace, plan_cost
from unified_planning.engines.results import LogLevel, LogMessage, PlanGenerationResultStatus
from unified_planning.exceptions import UPUsageError
from unified_planning.plans import ActionInstance, Plan
from up_fi import FITopKPlanner
from up_lab_worker.mixins import PlanSetGenerationResult, PlanSetPlannerMixin
from up_lab_worker.stage.behaviour_spaces import objects_of_kinds

NAME = 'fi-behaviour-selection'

# The indicators, named as BehaviourPlannerSMT names them, and the selection
# rule of behaviour_spaces for each.
INDICATORS = {'B-Coverage': 'bcoverage', 'B-MaxSum': 'bmaxsum'}

# Outcomes, as the SMT planners report them.
COMPLETE = 'complete'        # k plans returned
EXHAUSTED = 'exhausted'      # fewer than k plans exist within the cost bound
UNSOLVABLE = 'unsolvable'
TIMED_OUT = 'timeout'        # FI ran out of time with fewer than k plans
STOPPED = 'stopped'          # FI ended with fewer than k plans and no proof that there are no more

# How the pool ended: it is every plan within the cost bound, it reached its
# size, FI ran out of time, or FI ended without saying that there are no more plans.
POOL_ALL, POOL_FULL, POOL_TIMED_OUT, POOL_STOPPED = 'all', 'full', 'timeout', 'stopped'


def diversity_model(features: Sequence[str], resources: Sequence[str]) -> list[tuple[str, Any]]:
    """The SMT planners' diversity model, in behaviour_spaces dimensions.

    ``go`` is ``go`` there too. The SMT planners' ``ru`` is the *number* of resources a plan
    uses, which behaviour_spaces calls ``rc`` (its own ``ru`` is the set of them);
    ``min-count`` makes the dissimilarity the difference in counts over
    ``max(1, n - 1)``, the scale of that feature. As in BehaviourPlannerSMT,
    ``ru`` is left out on a task without resources.
    """
    dimensions: list[tuple[str, Any]] = []
    for key in features:
        if key == 'go':
            dimensions.append(('go', None))
        elif key == 'ru':
            if resources:
                dimensions.append(('rc', {'resources': [f'(:resource {name} 0 1 1)' for name in resources],
                                          'min-count': min(1, len(resources) - 1)}))
        else:
            raise UPUsageError(f"Unknown feature {key!r}; known: ['go', 'ru'].")
    return dimensions


class FIBehaviourSelection(up.engines.Engine, PlanSetPlannerMixin):
    """FI's top-k planner, then a selection for one diversity indicator.

    :param indicator: ``'B-Coverage'`` or ``'B-MaxSum'``: what the k plans are
        selected for.
    :param features: the diversity model, by the SMT planners' keys: ``go``, ``ru``.
    :param resources: what ``ru`` counts: object names or ``{'kinds': [...]}``,
        as for BehaviourPlannerSMT.
    :param pool_factor: FI is asked for the ``pool_factor * k`` cheapest plans
        within the cost bound, to select from.
    :param pool_time: the share of the time limit FI may take. When it is used
        up, the selection is made from the plans FI has found by then.
    :param unit_cost: plan and select with every action costing 1, so that the
        cost bound is on the plan length, as it is for the SMT planners.
    :param fi: further parameters of ``up_fi.FITopKPlanner``.

    The cost bound is the request's ``quality_bound`` (1.0 when there is none),
    as a factor of the cheapest plan's cost.
    """

    def __init__(self, indicator: str = 'B-Coverage', features: Sequence[str] = ('go',),
                 resources: Sequence[str] | Mapping[str, Sequence[str]] | None = None,
                 pool_factor: int = 10, pool_time: float = 0.5, unit_cost: bool = True,
                 fi: Mapping[str, Any] | None = None) -> None:
        up.engines.Engine.__init__(self)
        if indicator not in INDICATORS:
            raise UPUsageError(f"Unknown indicator {indicator!r}; known: {sorted(INDICATORS)}.")
        if isinstance(resources, Mapping) and set(resources) != {'kinds'}:
            raise UPUsageError(f"Resources are object names or {{'kinds': [...]}}, got {dict(resources)}.")
        if pool_factor < 1 or not 0 < pool_time <= 1:
            raise UPUsageError("pool_factor must be at least 1 and pool_time in (0, 1].")
        self.indicator = indicator
        self.features = list(features)
        self.resources = resources or []
        self.pool_factor = pool_factor
        self.pool_time = pool_time
        self.unit_cost = unit_cost
        self.fi = dict(fi or {})

    @property
    def name(self) -> str:
        return NAME

    @staticmethod
    def supported_kind() -> up.model.ProblemKind:
        return FITopKPlanner.supported_kind()

    @staticmethod
    def supports(problem_kind: up.model.ProblemKind) -> bool:
        return problem_kind <= FIBehaviourSelection.supported_kind()

    def resource_names(self, problem) -> list[str]:
        """The objects of `problem` that the ``ru`` feature counts."""
        if isinstance(self.resources, Mapping):
            return objects_of_kinds(problem, self.resources['kinds'])
        return list(self.resources)

    def _get_plan_set(self, problem, k: int | None, quality_bound: float | None, diversity: Any,
                      timeout: float | None, output_stream: IO[str] | None,
                      on_plan: Callable[[Plan], None] | None) -> PlanSetGenerationResult:
        if k is None:
            raise UPUsageError(f"{NAME} needs the number of plans k.")
        if diversity is not None:
            raise UPUsageError(f"{NAME} takes its diversity model from the engine parameters, "
                               "not from the request.")
        quality_bound = quality_bound or 1.0
        task = problem
        if self.unit_cost and problem.quality_metrics:
            task = problem.clone()
            task.clear_quality_metrics()
        resources = self.resource_names(task)
        space = BehaviourSpace(task, diversity_model(self.features, resources))
        metrics = {'features': ','.join(f for f in self.features if f != 'ru' or resources)}

        pool_size = self.pool_factor * k
        started = time.monotonic()
        with FITopKPlanner(number_of_plans=pool_size, quality_bound=quality_bound, **self.fi) as planner:
            results = list(planner.get_solutions(
                task, timeout=None if timeout is None else timeout * self.pool_time,
                output_stream=output_stream))
        final = results[-1]
        pool = [r.plan for r in results if r.plan is not None]
        if final.status == PlanGenerationResultStatus.TIMEOUT:
            pool_outcome = POOL_TIMED_OUT
        elif len(pool) >= pool_size:
            pool_outcome = POOL_FULL
        else:
            pool_outcome = POOL_ALL if (final.metrics or {}).get('no_more_plans') == 'True' else POOL_STOPPED
        logs = [LogMessage(LogLevel.INFO, f'FI returned {len(pool)} of the {pool_size} plans asked for in '
                                          f'{time.monotonic() - started:.1f} s ({final.status.name}).')]
        if not pool:
            metrics['outcome'] = TIMED_OUT if pool_outcome == POOL_TIMED_OUT else UNSOLVABLE
            return PlanSetGenerationResult(final.status, [], NAME, metrics=metrics,
                                           log_messages=logs + list(final.log_messages or []))

        # FI returns the cheapest plans first.
        optimal = plan_cost(task, pool[0])
        selected = space.extract(pool, k, indicator=INDICATORS[self.indicator])
        if len(selected) >= k:
            outcome = COMPLETE
        else:
            outcome = {POOL_ALL: EXHAUSTED, POOL_TIMED_OUT: TIMED_OUT}.get(pool_outcome, STOPPED)
        metrics.update({
            'outcome': outcome,
            'behaviours': str(space.b_coverage(selected)),
            'pool': str(len(pool)),
            'pool_behaviours': str(space.b_coverage(pool)),
            'pool_outcome': pool_outcome,
            ('optimal_cost' if task.quality_metrics else 'optimal_length'): str(optimal),
            'cost_bound': str(floor(optimal * quality_bound)),
        })
        if task is not problem:   # the plans are of the unit-cost copy
            selected = [plan.replace_action_instances(
                lambda step: ActionInstance(problem.action(step.action.name), step.actual_parameters))
                for plan in selected]
        return PlanSetGenerationResult(
            PlanGenerationResultStatus.TIMEOUT if outcome == TIMED_OUT
            else PlanGenerationResultStatus.SOLVED_SATISFICING,
            selected, NAME, metrics=metrics, log_messages=logs,
            # fewer than k plans: the set is every plan within the cost bound
            complete=True if outcome == EXHAUSTED else None)
