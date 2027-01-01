"""
Tutorial 1: Getting started.

Generates a set of diverse plans for the rovers task and prints the behaviour
that makes each of them different.

Run with: python tutorials/01_getting_started.py
"""

import os
from unified_planning.io import PDDLReader, PDDLWriter
from behaviour_planning_smt import BCoveragePlanner, BehaviourSpace

pddls_dir   = os.path.join(os.path.dirname(__file__), 'pddls', 'classical-rovers')
domainfile  = os.path.join(pddls_dir, 'domain.pddl')
problemfile = os.path.join(pddls_dir, 'p03.pddl')

task = PDDLReader().parse_problem(domainfile, problemfile)

k = 4   # the number of required plans.
q = 1.0 # the quality bound, 1.0 asks for shortest plans only.

# 1. Define the behaviour space. Two plans have the same behaviour when they
#    agree on every feature. 'go' is the order in which the goals are achieved.
space = BehaviourSpace(task, ['go'], quality_bound=q)

# 2. Run the planner. It returns *at most* k plans: one per behaviour and, once
#    there are no new behaviours, further plans of those it has. The status says
#    whether there were k.
result = BCoveragePlanner(space).plan(k)
print(f'Shortest plan length: {result.optimal_length}')
print(f'Asked for {k} plans, got {len(result)}: {result.status}.')

# 3. Inspect the behaviours. plan.plan is the Unified Planning plan, and has the
#    behaviour in a printable form as behaviour_str.
for i, plan in enumerate(result):
    print(f'\nPlan {i+1}: {plan.cost} actions')
    print(f'  behaviour: {plan.plan.behaviour_str}')

# 4. Dump the plans to disk, annotated with their cost and behaviour.
plans_dir = os.path.join(os.path.dirname(__file__), 'plans')
os.makedirs(plans_dir, exist_ok=True)
task_writer = PDDLWriter(task)
for i, plan in enumerate(result):
    plan_str  = task_writer.get_plan(plan.plan)
    plan_str += f';{plan.cost} cost (unit)'
    plan_str += f'\n;behaviour: {plan.plan.behaviour_str}\n'
    with open(os.path.join(plans_dir, f'plan_{i+1}.sas'), 'w') as f:
        f.write(plan_str)
print(f'\nWrote {len(result)} plans to {plans_dir}')
