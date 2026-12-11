"""Shared report, verdict and exit code for the gate tests.

    g = Gate("Well pair tests", ROOT / "out" / "test_well_pair.md", expects=["F-7"])
    g.check(name, ok, detail)                    # plain check
    g.check(name, ok, detail, known=["F-7"])     # a failure explained by known findings
    sys.exit(g.finish())

Verdict: PASS, "PASS with known findings" (every failure is explained by
pf/known_findings.py) or FAIL. Exit code 0 for the first two, 1 for FAIL.
`expects` lists the known findings this gate should reproduce; one that no
longer shows up is a FAIL too, so a fixed finding cannot stay on the list.
"""
from pathlib import Path


class Gate:
    def __init__(self, title, report, expects=(), echo=False):
        self.path = Path(report)
        self.lines = [f"# {title}", ""]
        self.n_fail = self.n_known = 0
        self.expects, self.seen = list(expects), set()
        self.echo = echo                          # print each line as it is added (long gates)

    def _add(self, line):
        self.lines.append(line)
        if self.echo:
            print(line, flush=True)

    def check(self, name, ok, detail, known=()):
        """Record one check. `known`: finding ids that explain it if it fails (empty: a failure is a real FAIL)."""
        if ok:
            self._add(f"- **PASS** {name}: {detail}")
        elif known:
            self.n_known += 1
            self.seen.update(known)
            self._add(f"- **FAIL (known)** {name}: {detail} (known finding {', '.join(known)})")
        else:
            self.n_fail += 1
            self._add(f"- **FAIL** {name}: {detail}")
        return bool(ok)

    def finish(self, note=None, trailing_newline=False):
        """Write the report, print it (unless echoed), return the exit code."""
        for f in (f for f in self.expects if f not in self.seen):
            self.n_fail += 1
            self._add(f"- **FAIL** known finding {f} no longer reproduces: update out/decision_log.md and pf/known_findings.py")
        verdict = "FAIL" if self.n_fail else ("PASS with known findings" if self.n_known else "PASS")
        if note is None:
            note = f"{self.n_known} check(s) fail only on findings already in the decision log" if self.n_known else ""
        self.lines += ["", f"**{verdict}**" + (f" ({note})" if note else "")]
        text = "\n".join(self.lines) + ("\n" if trailing_newline else "")
        self.path.write_text(text, encoding="utf-8")
        print(self.lines[-1] if self.echo else text)
        return 1 if self.n_fail else 0
