"""Planning for a diversity indicator: B-Coverage, B-MaxSum and top-k.

The planners of the other tutorials collect distinct behaviours. The two here
select plans for an indicator while they plan: as many behaviours as possible, or
behaviours as far apart as possible. The task has two rovers and is classical.
"""

import os

from unified_planning.io import PDDLReader

from behaviour_planning_smt import BCoveragePlanner, BehaviourSpace, BMaxSumPlanner

TASK = os.path.join(os.path.dirname(__file__), 'pddls', 'classical-rovers')
task = PDDLReader().parse_problem(os.path.join(TASK, 'domain.pddl'), os.path.join(TASK, 'p03.pddl'))

# The order in which the goals are achieved, and how many of the rovers are used.
model = ['go', ('ru', os.path.join(TASK, 'resources.txt'))]

for name, planner in (
        ('B-Coverage', BCoveragePlanner(BehaviourSpace(task, model, quality_bound=1.2))),
        ('B-MaxSum', BMaxSumPlanner(BehaviourSpace(task, model, quality_bound=1.2))),
        ('top-k', BCoveragePlanner(BehaviourSpace(task, [], quality_bound=1.2)))):
    result = planner.plan(k=4, timeout=300)
    print(f'\n{name}: {result.status}; shortest plan {result.optimal_length}, cost bound {result.horizon}')
    for plan in result.plans:
        print(f'  {plan.cost} actions  {plan.plan.behaviour_str}')
