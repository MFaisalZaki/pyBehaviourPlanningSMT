import z3
from unified_planning.shortcuts import PlanValidator


def validate(self):
    """!
    Validates plan (when one is found).

    @param domain: path to PDDL domain file.
    @param problem: path to PDDL problem file.

    @return plan: string containing plan if plan found is valid, None otherwise.
    """
    if self.plan is None or self.task is None:
        self.validation_fail_reason = "No plan or task provided." 
        return None
    if self.isvalid is not None: return self.isvalid
    
    with PlanValidator(name='sequential_plan_validator') as validator:
        validationresult = validator.validate(self.task, self.plan)
    self.validation_fail_reason = validationresult.reason
    self.isvalid = validationresult.status.value == 1 if validationresult else False

    return self.isvalid

def get_actions_vars(self, step):
    return list(map(lambda x: x[step], self.up_actions_to_z3.values()))

def disable_actions_at_t(self, t):
    return [z3.Not(z3.Or(self.get_actions_vars(t)), ctx=self.ctx)]
