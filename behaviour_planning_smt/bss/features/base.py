from pathlib import Path

from behaviour_spaces.dimensions.declarations import parse_declarations

def parse_declarations_file(inputfile, keyword):
    """!
    Reads a file of (:keyword NAME MIN MAX STEP) lines into a map from names to
    their name, min, max and delta. No file means no declarations.
    """
    return parse_declarations([Path(inputfile).read_text()] if inputfile else [], keyword)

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
