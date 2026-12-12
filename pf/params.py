"""One parameter registry (audit D1). Each model module owns one Registry, kept under the name PARAMS so every reader
(master --sync, update_master, the gates, run_phase6) is unchanged:

    PARAMS = Registry("well_pair")
    param = PARAMS.param

param(name, value, unit, basis, confidence) records the value with its unit, basis and confidence (stated, derived or
assumed; anything else raises) and returns the value. A Registry is a dict of name -> {value, unit, basis, confidence}.

OVERRIDES (name -> value) replaces a parameter's value for a study (pf/sensitivity.py). It is empty in every normal
run; set it in a fresh process before the model modules are imported (steam_section reads its parameters at import).
"""

CONFIDENCE = ("stated", "derived", "assumed")
OVERRIDES = {}


class Registry(dict):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def param(self, name, value, unit, basis, conf):
        if conf not in CONFIDENCE:
            raise ValueError(f"{self.owner}.{name}: confidence {conf!r} is not one of {CONFIDENCE}")
        if name in OVERRIDES:
            value = OVERRIDES[name]
        self[name] = {"value": value, "unit": unit, "basis": basis, "confidence": conf}
        return value
