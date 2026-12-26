from pathlib import Path

from behaviour_spaces.dimensions.declarations import parse_declarations

def parse_declarations_file(declarations, keyword):
    """!
    Reads (:keyword NAME MIN MAX STEP) lines, given as a file or a list of them,
    into a map from names to their name, min, max and delta. None means no
    declarations.
    """
    if isinstance(declarations, (str, Path)) and declarations:
        declarations = [Path(declarations).read_text()]
    return parse_declarations(declarations or [], keyword)

class DimensionConstructorSMT:
    def __init__(self, name, task, additional_information):
        self.name       = name
        self.task       = task
        self.encoder    = task.encoder
        self.addinfo    = additional_information
        self.var        = None
        self.var_domain = set()

        # generate the encodings
        self.formula = []
        self.__encode__(self.encoder)

    def __encode__(self, encoder):
        """!
        This function should return the encoding of the dimension.
        """
        raise NotImplementedError()
    
    def expr(self, model):
        """!
        This function should return the z3 expression of the dimension given the model.
        """
        raise NotImplementedError()
