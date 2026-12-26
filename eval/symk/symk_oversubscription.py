"""SymK's top-k planner on an oversubscription task, as the Unified Planning
engine up-lab runs next to the SMT planner.

SymK does not know the utilities. It enumerates the cheapest plans that end with
at least one of the goals, as the SMT planner's plans do, within the same budget:
the quality bound times the length of a shortest plan for all goals. SymK needs
that goal: its translator turns a task without goals into an empty one.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import IO, Any

import unified_planning as up
from behaviour_planning_smt.bss.behaviour_space import plan_length
from unified_planning.engines.results import PlanGenerationResultStatus
from unified_planning.exceptions import UPUsageError
from unified_planning.plans import Plan
from unified_planning.shortcuts import AnytimePlanner, Or
from up_lab_worker.mixins import PlanSetGenerationResult, PlanSetPlannerMixin
from up_symk import SymKPDDLPlanner

NAME = 'symk-oversubscription'


class SymKOversubscription(up.engines.Engine, PlanSetPlannerMixin):
    """The k cheapest plans within the budget, without the empty one."""

    def __init__(self) -> None:
        up.engines.Engine.__init__(self)

    @property
    def name(self) -> str:
        return NAME

    @staticmethod
    def supported_kind() -> up.model.ProblemKind:
        kind = SymKPDDLPlanner.supported_kind()
        kind.set_quality_metrics('OVERSUBSCRIPTION')
        kind.set_oversubscription_kind('INT_NUMBERS_IN_OVERSUBSCRIPTION')
        return kind

    @staticmethod
    def supports(problem_kind: up.model.ProblemKind) -> bool:
        return problem_kind <= SymKOversubscription.supported_kind()

    def _get_plan_set(self, problem, k: int | None, quality_bound: float | None, diversity: Any,
                      timeout: float | None, output_stream: IO[str] | None,
                      on_plan: Callable[[Plan], None] | None) -> PlanSetGenerationResult:
        if k is None or diversity is not None:
            raise UPUsageError(f'{NAME} needs the number of plans k, and takes no diversity model.')
        if not problem.kind.has_oversubscription():
            raise UPUsageError(f'{NAME} plans for oversubscription tasks.')
        started = time.monotonic()
        length = plan_length(problem)
        if length is None:
            return PlanSetGenerationResult(PlanGenerationResultStatus.UNSOLVABLE_INCOMPLETELY, [], NAME)
        bound = int(length * (quality_bound or 1.0))
        (metric,) = problem.quality_metrics
        task = problem.clone()
        task.clear_quality_metrics()
        task.add_goal(Or(goal for goal, utility in metric.goals.items() if utility > 0))
        if timeout is not None:
            timeout = max(1.0, timeout - (time.monotonic() - started))
        plans: list[Plan] = []
        status = PlanGenerationResultStatus.SOLVED_SATISFICING
        # SymK's bound is exclusive, and one more plan is asked for because the empty
        # one is among them when a goal holds initially.
        # Without the last option it leaves out plans with an action that cannot matter
        # to the goals, which the SMT planner counts.
        options = {'plan_cost_bound': bound + 1, 'number_of_plans': k + 1,
                   'symk_translate_options': ['--keep-unimportant-variables', '--keep-no-ops'],
                   'symk_preprocess_options': ['--keep-unimportant-variables']}
        with AnytimePlanner(name='symk', params=options) as planner:
            for result in planner.get_solutions(task, timeout=timeout, output_stream=output_stream):
                if result.status == PlanGenerationResultStatus.TIMEOUT:
                    status = result.status
                elif (result.status == PlanGenerationResultStatus.INTERMEDIATE and result.plan.actions
                      and len(plans) < k):
                    plan = result.plan.replace_action_instances(
                        lambda step: up.plans.ActionInstance(problem.action(step.action.name), step.actual_parameters))
                    plans.append(plan)
                    if on_plan is not None:
                        on_plan(plan)
        if not plans and status != PlanGenerationResultStatus.TIMEOUT:
            status = PlanGenerationResultStatus.UNSOLVABLE_INCOMPLETELY
        return PlanSetGenerationResult(status, plans, NAME,
                                       metrics={'reference_length': str(length), 'cost_bound': str(bound)})
