import z3

from behaviour_planning_smt.bss.features.landmark_predicate_ordering import LandmarkPredicatesOrderingSMT

class GoalPredicatesOrderingSMT(LandmarkPredicatesOrderingSMT):
    def __init__(self, task, additional_information):
        # The encoder lists the goal predicates from step 1 on. A goal that holds
        # initially is achieved before any action, so add step 0.
        encoder = task.encoder
        to_initial_state = [(steps[1], steps[0]) for steps in encoder.up_fluent_to_z3.values()]
        goals = {idx: [z3.substitute(steps[0], to_initial_state)] + steps for idx, steps in encoder.goal_predicates_vars.items()}
        super().__init__('go', task, {'landmark_vars_dict': goals})
