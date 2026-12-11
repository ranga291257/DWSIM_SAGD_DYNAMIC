"""Controllers shared by the steam section and the coupled plant (audit D2: the two copies were identical)."""


class PI:
    """Positional PI with conditional integration (anti-windup). e > 0 raises the output."""

    def __init__(self, kc, ti, u0, lo=0.0, hi=1.0):
        self.kc, self.ti, self.I, self.lo, self.hi, self.u = kc, ti, u0, lo, hi, u0

    def __call__(self, e, dt):
        out = self.I + self.kc * e
        sat = min(max(out, self.lo), self.hi)
        if out == sat or (out > self.hi and e < 0) or (out < self.lo and e > 0):
            self.I += self.kc / self.ti * e * dt
        self.u = min(max(self.I + self.kc * e, self.lo), self.hi)
        return self.u
