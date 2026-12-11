"""One parameter registry (audit D1). Each model module owns one Registry, kept under the name PARAMS so every reader
(master --sync, update_master, the gates, run_phase6) is unchanged:

    PARAMS = Registry("well_pair")
    param = PARAMS.param

param(name, value, unit, basis, confidence) records the value with its unit, basis and confidence (stated, derived or
assumed; anything else raises) and returns the value. A Registry is a dict of name -> {value, unit, basis, confidence}.
"""

CONFIDENCE = ("stated", "derived", "assumed")


class Registry(dict):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def param(self, name, value, unit, basis, conf):
        if conf not in CONFIDENCE:
            raise ValueError(f"{self.owner}.{name}: confidence {conf!r} is not one of {CONFIDENCE}")
        self[name] = {"value": value, "unit": unit, "basis": basis, "confidence": conf}
        return value
