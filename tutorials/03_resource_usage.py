"""
Tutorial 3: The resource usage feature.

'ru' counts how many distinct resources a plan uses, so it tells apart plans
that solve the same task with different amounts of the fleet. That only means
something when the task has several resources to choose between, so this
tutorial uses the classical rovers instance 3, which has two rovers.

It is a feature of BehaviourSpace, for classical tasks, and goes with the
planners of tutorial 7 rather than with ForbiddenBehaviorSMTPlanner.

Run with: python tutorials/03_resource_usage.py
"""

import os
from unified_planning.io import PDDLReader
from behaviour_planning_smt import BCoveragePlanner, BehaviourSpace

pddls_dir     = os.path.join(os.path.dirname(__file__), 'pddls', 'classical-rovers')
domainfile    = os.path.join(pddls_dir, 'domain.pddl')
problemfile   = os.path.join(pddls_dir, 'p03.pddl')
resourcesfile = os.path.join(pddls_dir, 'resources.txt')

# The resources file lists one resource per line:
#
#   (:resource rover0 0 100 5)
#   (:resource rover1 0 100 5)
#
# NAME is an object of the task, and a plan uses it when one of its actions
# takes it as an argument. Only the name is read: the three numbers are required
# by the parser but never used. A list of names, ['rover0', 'rover1'], does too.

task = PDDLReader().parse_problem(domainfile, problemfile)

# A quality bound above 1.0 is what makes this feature interesting. Shortest
# plans tend to agree on how many rovers to use, so allowing plans of up to 1.5x
# the shortest length leaves room for a plan that spreads the work differently.
space  = BehaviourSpace(task, [('ru', resourcesfile)], quality_bound=1.5)
result = BCoveragePlanner(space).plan(k=4)
print(f'Shortest plan length: {result.optimal_length}')
print(f'Got {len(result)} plans.\n')

# The planner returns a repeated value only once there is no unseen behaviour
# left to offer, which is why asking for 4 plans yields repeats here.
for i, plan in enumerate(result):
    print(f"Plan {i+1}: {plan.cost} actions | rovers used: {plan.behaviour['ru']}")
