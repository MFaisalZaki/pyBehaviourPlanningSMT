import z3

from collections import defaultdict
from behaviour_planning_smt.bss.features.base import DimensionConstructorSMT, parse_declarations_file

class Resources(DimensionConstructorSMT):
    def __init__(self, name, task, additional_information):
        # parse the additional information from the provided file.
        additional_information = parse_resource_file(additional_information)
        self.resources_list = defaultdict(dict)
        # For every resource list all of its action names.
        for r in [r['name'] for k, r in additional_information.items()]:
            self.resources_list[r] = task.encoder.actions_that_uses_resource(r)
            if len(self.resources_list[r]) == 0: del self.resources_list[r]

        super().__init__(name, task, additional_information)

class ResourceCountSMT(Resources):
    def __init__(self, task, additional_information):
        super().__init__('ru', task, additional_information)

    def __encode__(self, encoder):

        self.resoruces_count = z3.Int(self.name, ctx=encoder.ctx)
        self.var = self.resoruces_count
        
        resoruce_count_vars = []
        for resource, actions in self.resources_list.items():
            # Now create two real variables.
            resource_used_z3_var = z3.Int(f'ru-{resource}', ctx=encoder.ctx) 
            # Add the constraints.
            self.formula.append(resource_used_z3_var == z3.If(z3.Or(actions), \
                                                        z3.IntVal(1, ctx=encoder.ctx), z3.IntVal(0, ctx=encoder.ctx), \
                                                        ctx=encoder.ctx))
            resoruce_count_vars.append(resource_used_z3_var)

        self.formula.append(self.resoruces_count == z3.Sum(resoruce_count_vars))

    def expr(self, model):
        retvalue = None
        retvalue = model.evaluate(self.var, model_completion = True)
        self.var_domain.add(str(retvalue))
        return self.var == retvalue

def parse_resource_file(inputfile):
    return parse_declarations_file(inputfile, 'resource')
