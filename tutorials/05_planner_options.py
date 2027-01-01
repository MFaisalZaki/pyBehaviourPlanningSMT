"""
Tutorial 5: Controlling the horizon.

Before it can encode anything, the planner needs a formula length. By default it
finds one by solving the task once and taking the optimal plan's length. That
first solve can be the slowest part of a run, and horizon_length lets you skip
it or override what it produced.

Run with: python tutorials/05_planner_options.py
"""

import os
from unified_planning.io import PDDLReader
from behaviour_planning_smt.fbi.planner import ForbiddenBehaviorSMTPlanner

pddls_dir   = os.path.join(os.path.dirname(__file__), 'pddls', 'numeric-rovers')
domainfile  = os.path.join(pddls_dir, 'domain.pddl')
problemfile = os.path.join(pddls_dir, 'pfile1.pddl')

task = PDDLReader().parse_problem(domainfile, problemfile)
dims = [['go', {}]]

# 1. The default: solve the task first to infer the optimal plan length. The
#    formula length is that value scaled by cb's quality bound, or by 1.0 when
#    there is no cb dimension.
planner = ForbiddenBehaviorSMTPlanner(task, dims)
plans   = planner.plan(2)
print(f'[default] inferred length: {planner.behaviour_space.optimal_plan_length}, '
      f'plan lengths: {[len(p.actions) for p in plans]}')

# 2. horizon_length skips that solve and uses the value you give. Nothing checks
#    it against the task: too short and the goal is unreachable and you get no
#    plans back, too long and the formula is bigger than it needs to be.
planner = ForbiddenBehaviorSMTPlanner(task, dims, horizon_length=12)
plans   = planner.plan(2)
print(f'[horizon_length=12] length: {planner.behaviour_space.optimal_plan_length}, '
      f'plan lengths: {[len(p.actions) for p in plans]}')
