"""Loading IC-NORMAL on a cold day must not leave a dip in the glycol temperatures (decision D-68)."""
import pytest

from pf import ic_normal as icn
from pf.plant import CoupledPlant, scn000_ambient
from pf.run_historian import IC_LEAD_S

pytestmark = pytest.mark.skipif(not icn.IC_FILE.exists(), reason="needs out/work/ic_normal.pkl")


@pytest.mark.parametrize("hour", [3.1, 6.0, 18.5])
def test_no_glycol_dip_after_load(hour):
    p = CoupledPlant(ambient=scn000_ambient, drift=False)
    p.t = hour * 3600.0
    icn.load(p, icn.IC_FILE.read_bytes())
    icn.settle_weather(p)
    assert p.t == hour * 3600.0
    g, ts = p.glycol, []
    for k in range(int(IC_LEAD_S)):                 # the glycol loop alone: nothing else in the plant depends on it
        g.Tamb = scn000_ambient(p.t + k)
        g.step(1.0)
        ts.append(g.Ts)
    assert min(ts) > 39.5 and max(ts) < 40.5
