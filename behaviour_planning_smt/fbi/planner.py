import time

import z3
from behaviour_planning_smt.bss.behaviour_space import BehaviourSpaceSMT
from behaviour_planning_smt.planners import COMPLETE, EXHAUSTED, TIMED_OUT

# Fewer than k plans, and z3 gave up on a check: there may be more.
STOPPED = 'stopped'

class ForbiddenBehaviorSMTPlanner:
    def __init__(self, task, features, **args):
        self.solver_timeout     = 300000
        self.solver_memorylimit = 16000
        self.plan_set           = set()
        self.behaviour_space    = BehaviourSpaceSMT(task, features, **args)
        self.ctx                = self.behaviour_space.encoder.ctx

    def __behaviour_generator__(self, planset):
        behaviours_list = [plan.behaviour_expr for plan in planset if plan.behaviour_expr is not None]
        assumptions     = []
        if len(behaviours_list) > 0: assumptions.append(z3.Not(z3.Or(behaviours_list), ctx=self.ctx))
        return self.behaviour_space.check(assumptions, self.solver_timeout, self.solver_memorylimit)

    def __plan_generator__(self, planset):
        assumptions     = []
        behaviours_list = [plan.behaviour_expr for plan in planset if plan.behaviour_expr is not None]
        plans_list      = [z3.And(plan.z3_actions_vars) for plan in planset if plan.z3_actions_vars is not None]
        if len(behaviours_list) > 0: assumptions.append(z3.Or(behaviours_list))
        if len(plans_list) > 0:      assumptions.append(z3.Not(z3.Or(plans_list), ctx=self.ctx))
        return self.behaviour_space.check(assumptions, self.solver_timeout, self.solver_memorylimit)

    def plan(self, k, timeout=None, on_plan=None):
        """!
        Up to k plans: one per behaviour while there are new ones, then further
        plans of the behaviours found.

        @param timeout: seconds after which the plans found so far are returned.
        @param on_plan: called with every plan when it is found.
        """
        deadline = None if timeout is None else time.monotonic() + timeout
        per_check = self.solver_timeout
        self.status = COMPLETE
        proven = True
        try:
            for generate in (self.__behaviour_generator__, self.__plan_generator__):
                while len(self.plan_set) < k:
                    if deadline is not None:
                        left = int(1000 * (deadline - time.monotonic()))
                        if left <= 0:
                            self.status = TIMED_OUT
                            return self.plan_set
                        self.solver_timeout = min(per_check, left)
                    plan = generate(self.plan_set)
                    if plan is None: break
                    self.plan_set.add(plan)
                    if on_plan is not None: on_plan(plan)
                proven = proven and self.behaviour_space.last_answer == z3.unsat
        finally:
            self.solver_timeout = per_check
        if len(self.plan_set) < k: self.status = EXHAUSTED if proven else STOPPED
        return self.plan_set
