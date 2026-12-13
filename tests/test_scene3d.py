"""3D picture of the plant on the operator station (pf/scene3d.py, tools/build_scene3d.py): a display, checked against the model."""
import http.client
import json
import math
import threading
from pathlib import Path

import pandas as pd
import pytest
from pf import exercise_live as live
from pf import ic_normal as icn
from pf import master, scene3d
from pf.steam_section import N_OTSG, P
from tools import build_scene3d as b3

ROOT = Path(__file__).resolve().parent.parent
GLB = b3.OUT / "steam.glb"
MODELS = list(scene3d.MODELS)
PICTURE = {"SCN-101": "steam", "SCN-102": "well", "SCN-103": "oil", "SCN-104": "oil", "SCN-105": "soft", "SCN-106": "glycol"}
needs_ic = pytest.mark.skipif(not icn.IC_FILE.exists(), reason="no stored normal state: python pf/ic_normal.py")
needs_glb = pytest.mark.skipif(not GLB.exists(), reason="no 3D model: python tools/build_scene3d.py")


def items(model="steam"):
    return {it["tag"]: it for it in scene3d.layout(model)}


def workbook_tags():
    wb = master.wb(ROOT / "register" / "SAGD_DYN_Master.xlsx")
    first = {r[0] for sheet in ("INP_Equipment", "INP_Instruments", "INP_Wells") for r in wb[sheet].iter_rows(values_only=True) if r[0]}
    wells = {v for r in wb["INP_Wells"].iter_rows(values_only=True) for v in r[4:7]}
    final = " ".join(str(v) for sheet in ("INP_Instruments", "INP_SIF_Elements") for r in wb[sheet].iter_rows(values_only=True) for v in r if v)
    return first | wells, final


def test_every_tag_is_a_workbook_tag():
    a = ROOT / "docs" / "analysis"
    loops, vessels, sifs = pd.read_csv(a / "control_loops.csv"), pd.read_csv(a / "vessels_and_tanks.csv"), (a / "sif_list.csv").read_text(encoding="utf-8")
    known = set(loops["Equipment"]) | set(loops["Loop tag"]) | set(vessels["Tag"])
    tags = list(items())
    assert len(tags) == 2 * N_OTSG + 9 and len(set(tags)) == len(tags)
    for t in tags:
        assert t in known or t in sifs or t.startswith("FI-561"), t                  # the pad flow indicators are checked with the session below


def test_every_picture_uses_workbook_tags():
    known, final = workbook_tags()
    tags = [t for m in MODELS for t in items(m)]
    assert len(tags) == len(set(tags)) == sum(len(scene3d.layout(m)) for m in MODELS)
    for t in tags:
        assert t in known or (t.startswith("XV-") and t in final), t
    assert set(scene3d.ALARM_ITEM.values()) <= set(tags) and set(scene3d.ALARM_ITEM) <= known and set(scene3d.VIEW) == set(MODELS)


@pytest.mark.parametrize("model", MODELS)
def test_no_two_items_stand_in_each_other(model):
    its = [it for it in scene3d.layout(model) if not it.get("through")]                # the steam chamber is around the wells
    assert len(its) == len(scene3d.layout(model)) - (model == "well")
    for i, a in enumerate(its):
        for b in its[i + 1:]:
            for pa in a["parts"]:
                for pb in b["parts"]:
                    (alo, ahi), (blo, bhi) = scene3d.extent(pa), scene3d.extent(pb)
                    assert any(ahi[k] <= blo[k] + 1e-9 or bhi[k] <= alo[k] + 1e-9 for k in range(3)), (a["tag"], b["tag"])
    assert model == "well" or all(scene3d.extent(p)[0][2] >= 0 for it in its for p in it["parts"])      # nothing below grade but the wells


def test_vessels_have_the_size_of_the_model():
    """Hand: separator 4.0 ft x 10 ft = 1.22 x 3.05 m, 0.785 x 1.2^2 x 1.2 x 690 = 0.94 t per 100 %; drum 4.3 ft x 18.7 ft = 1.31 x 5.7 m, 0.785 x 1.3^2 x 3.0 x 887 = 3.5 t."""
    for tag, d, h, span, rho, hand_d, hand_h, hand_kg in (("V-5304", "sep_diameter", "sep_height", "span_sep", 690.0, 1.22, 3.05, 940.0),
                                                           ("V-5701", "fd_diameter", "fd_height", "span_fd", 887.0, 1.31, 5.7, 3500.0)):
        it = items()[tag]
        lo, hi = scene3d.extent(it["parts"][0])
        assert hi[0] - lo[0] == pytest.approx(P[d]) == pytest.approx(hand_d, rel=0.01) and hi[2] - lo[2] == pytest.approx(P[h]) == pytest.approx(hand_h, rel=0.01)
        kg = scene3d.liquid_kg(it, rho)
        assert kg == pytest.approx(P[span], rel=0.05) and kg == pytest.approx(hand_kg, rel=0.05)
        lv = it["level"]
        assert lo[2] < lv["at"][2] and lv["at"][2] + lv["h"] < hi[2] and lv["d"] < P[d]         # the liquid is inside the shell
    lo, hi = scene3d.extent(items()["PIC-5601"]["parts"][0])                                    # header NPS 28 x 50 m, pad lines NPS 10: outside diameter over the model's bore
    assert hi[0] - lo[0] == pytest.approx(P["header_length"]) and hi[2] - lo[2] == pytest.approx(scene3d.HEADER_OD)
    assert P["header_id"] < scene3d.HEADER_OD < 1.15 * P["header_id"]
    assert P["line_id"] < scene3d.LINE_OD < 1.15 * P["line_id"]


@needs_ic
def test_scene_follows_the_plant():
    s = live.Session(trip_at=0, thread=False)
    s.advance(60)
    sc = s.state()["scene"]
    by = {i["tag"]: i for i in sc["items"]}
    assert sc["model"] == "steam" and list(by) == list(items()) and {t for t in by if t.startswith("FI-561")} <= set(s.ctx["inst"])
    assert {i["state"] for i in sc["items"]} == {"RUNNING", "NORMAL", "OPEN"} and not any(i["alarm"] for i in sc["items"])
    assert by["V-5701"]["level"] == pytest.approx(50, abs=2) and by["V-5104"]["level"] == pytest.approx(50, abs=2) and by["H-5101"]["level"] is None
    tiles = {u["name"] for u in s.state()["tiles"]}
    assert {i["tile"] for i in sc["items"]} - {None} == tiles and by["V-5304"]["tile"] == by["H-5301"]["tile"] == "OTSG-3"
    assert float(by["PIC-5601"]["text"].split()[0].replace(",", "")) == pytest.approx(s.p.rows[-1]["P_hdr_kPag"], abs=0.5)
    before = pd.DataFrame(s.p.rows)
    s.command(dict(cmd="trip", unit=3))
    s.advance(20 * 60)
    s.alarms()
    by = {i["tag"]: i for i in s.state()["scene"]["items"]}
    assert by["H-5301"]["state"] == "TRIPPED" and by["H-5201"]["state"] == "RUNNING" and by["H-5301"]["text"] == "0 t/h steam"
    active = {a["tag"] for a in s.alarm_list if a["active"]}
    assert "PIC-5601" in active and by["PIC-5601"]["alarm"] and {t for t, i in by.items() if i["alarm"]} == {scene3d.ALARM_ITEM[a] for a in active if a in scene3d.ALARM_ITEM}
    assert by["V-5304"]["level"] == min(100.0, round(s.p.rows[-1]["lvl_sep3_pct"], 1))
    # the picture reads and changes nothing: the same run without ever asking for the state
    ref = live.Session(trip_at=0, thread=False)
    ref.advance(60)
    ref.command(dict(cmd="trip", unit=3))
    ref.advance(20 * 60)
    assert pd.DataFrame(s.p.rows).equals(pd.DataFrame(ref.p.rows)) and len(before) < len(s.p.rows)


@needs_ic
def test_sizes_of_the_other_pictures_are_the_models():
    """Hand: FWKO 427 m3/h x 20 min = 142 m3, treater 129 m3/h x 25 min = 54 m3, bed 5,700 / 24 / 16 = 14.8 m3, chamber 3.0 + 7.5 = 10.5 m,
    off-spec tank 0.785 x 13^2 x 11.3 = 1,500 m3, expansion drum 0.785 x 2.8^2 x 6.5 = 40 m3."""
    s = live.Session(trip_at=0, thread=False, scenario="SCN-105")
    o, w, sz = s.p.oil.A, s.p.field.wells[3], scene3d.SIZE

    def vol(d, length):
        return math.pi / 4 * d ** 2 * length
    for got, model, hand in ((vol(*sz["fwko"]), o.V_f, 142.0), (vol(*sz["treater"]), o.q_oil_out * o.tau_t / 3600, 54.0), (vol(*sz["bed"][:2]), s.p.wac["C"].bed_m3, 14.8),
                             (sz["chamber"][2], w.h0 + w.Hh, 10.5), (vol(*sz["slop"]), 1500.0, 1500.0), (vol(*sz["expansion"]), 40.0, 40.0)):
        assert got == pytest.approx(model, rel=0.02)
        assert got == pytest.approx(hand, rel=0.02)
    water = items("oil")["V-2201A"]["level"]["parts"][0]
    assert scene3d.volume(water) == pytest.approx(o.V_span, rel=0.05)                # 100 % of LIC-2202A, 140 m3


def picture(s):
    s.alarms()
    return {i["tag"]: i for i in s.state()["scene"]["items"]}


ACTS = {                                                 # what is done at T+45 min, and the items that must show it
    "SCN-102": ([dict(cmd="esp_restart", hz=36)], {"P-1304": "RUNNING", "XV-1384": "OPEN"}),
    "SCN-103": ([dict(cmd="dose", pct=142)], {"PK-2602": "TO SALES"}),
    "SCN-104": ([dict(cmd="grid", kv=18), dict(cmd="divert")], {"PK-2602": "DIVERTED", "XV-2604": "DIVERTED to T-2701"}),
    "SCN-105": ([dict(cmd="bed_in", bed="D"), dict(cmd="bed_out", bed="C"), dict(cmd="bed_regen", bed="C")],
                {"V-4401C": "REGENERATION", "V-4401D": "IN SERVICE", "PK-4402": "REGENERATION of bed C"}),
    "SCN-106": ([dict(cmd="heater", sp=75), dict(cmd="bypass_on")], {"E-6504": "ON", "EA-6503A": "SECTION BYPASSED", "EA-6503B": "RUNNING"}),
}


@needs_ic
@pytest.mark.parametrize("sid", list(ACTS))
def test_other_pictures_follow_their_scenario(sid):
    s, ref = (live.Session(trip_at=0, thread=False, scenario=sid) for _ in range(2))
    s.advance(60)
    by, sc = picture(s), s.state()["scene"]
    assert sc["model"] == PICTURE[sid] and list(by) == list(items(PICTURE[sid])) and not any(i["alarm"] for i in by.values())
    assert {i["tile"] for i in by.values()} - {None} <= {u["name"] for u in s.state()["tiles"]}
    acts, want = ACTS[sid]
    s.command(dict(cmd="event"))
    s.advance(45 * 60)
    by, row = picture(s), s.p.rows[-1]
    active = {a["tag"] for a in s.alarm_list if a["active"]}
    assert {t for t, i in by.items() if i["alarm"]} == {scene3d.ALARM_ITEM[a] for a in active if scene3d.ALARM_ITEM.get(a) in by}
    if sid == "SCN-102":
        assert by["P-1304"]["state"] == "ESP TRIPPED" and by["XV-1384"]["state"] == "CLOSED by SIF-1384" and by["WP-1304"]["state"] == "STEAM SHORT CIRCUIT"
        assert by["WP-1304"]["level"] == pytest.approx(100 * row["wp1304_pool_depth_m"] / 10.5, abs=0.1) and by["PRD-1304"]["alarm"]
    if sid in ("SCN-103", "SCN-104"):
        assert by["V-2201A"]["level"] == pytest.approx(row["oil_lic_pct_A"], abs=0.1)
        assert by["V-2301B"]["alarm"] == (sid == "SCN-104")
    if sid == "SCN-105":
        assert by["V-4401C"]["alarm"] and by["V-4401C"]["level"] == 100.0 and by["V-4401A"]["level"] is None and by["V-4401D"]["state"] == "STANDBY"
    if sid == "SCN-106":
        assert by["E-6504"]["state"] == "OFF" and float(by["TI-6001"]["text"].split()[0]) == pytest.approx(row["gly_T_ambient_C"], abs=0.06)
    for c in acts:
        assert not s.command(dict(c)).startswith("Refused"), c
    s.advance(60)
    assert {t: picture(s)[t]["state"] for t in want} == want
    # the picture reads and changes nothing
    ref.advance(60)
    ref.command(dict(cmd="event"))
    ref.advance(45 * 60)
    for c in acts:
        ref.command(dict(c))
    ref.advance(60)
    assert pd.DataFrame(s.p.rows).equals(pd.DataFrame(ref.p.rows))


@needs_ic
def test_files_over_http_and_nothing_else(tmp_path, monkeypatch):
    base = tmp_path / "scene3d"
    (base / "vendor").mkdir(parents=True)
    (base / "steam.glb").write_bytes(b"glTF-bytes")
    (base / "vendor" / "three.module.min.js").write_text("export {};", encoding="utf-8")
    (base / "notes.txt").write_text("no", encoding="utf-8")
    (tmp_path / "rt.json").write_text("{}", encoding="utf-8")
    (tmp_path / "other.js").write_text("no", encoding="utf-8")
    monkeypatch.setattr(live, "SCENE3D", base)
    s = live.Session(trip_at=0, thread=False)
    srv = live.serve(s, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(path):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        c.request("GET", path)                               # the path as written: no client-side tidying of ".."
        r = c.getresponse()
        return r.status, r.getheader("Content-Type"), r.read()
    try:
        assert get("/scene3d/steam.glb") == (200, "model/gltf-binary", b"glTF-bytes")
        assert get("/scene3d/vendor/three.module.min.js") == (200, "text/javascript; charset=utf-8", b"export {};")
        for bad in ("/scene3d/notes.txt", "/scene3d/missing.glb", "/scene3d/../rt.json", "/scene3d/%2e%2e/rt.json", "/scene3d/..%5cother.js",
                    "/scene3d/../other.js", "/scene3d/vendor/../../other.js", "/scene3d/", "/scene3d"):
            assert get(bad)[0] == 404, bad
        st = json.loads(get("/state?since=0&epoch=-1")[2])
        assert st["scene"]["model"] == "steam" and len(st["scene"]["items"]) == len(items())
        page = get("/")[2].decode("utf-8")
        assert 'id="scenecard" hidden' in page and "https://" not in page.split("<script")[-1]        # hidden until its files have come; nothing from the internet
    finally:
        srv.shutdown()


@needs_glb
def test_model_file_is_the_layout(monkeypatch, capsys):
    nodes = b3.glb_nodes(GLB)
    assert set(nodes) == set(items()) | {t + "_level" for t, it in items().items() if it.get("level")}
    assert b3.check("steam", GLB)
    lo, hi, at = nodes["V-5701_level"]                       # liquid node: from 0 at its origin up to the level range, the page scales it
    assert lo[1] == pytest.approx(0, abs=1e-6) and hi[1] == pytest.approx(scene3d.RANGE["fd"]) and at[1] == pytest.approx(items()["V-5701"]["level"]["at"][2])
    assert math.pi / 4 * (hi[0] - lo[0]) ** 2 * hi[1] * 887.0 == pytest.approx(P["span_fd"], rel=0.05)
    # a file that is not the layout is found: a taller stack, a wider drum
    monkeypatch.setitem(scene3d.ASSUMED, "stack_h", scene3d.ASSUMED["stack_h"] + 1.0)
    assert not b3.check("steam", GLB) and "H-5101 z" in capsys.readouterr().out
    monkeypatch.undo()
    monkeypatch.setitem(P, "fd_diameter", 1.5)
    assert not b3.check("steam", GLB)


def test_three_js_is_pinned_and_local():
    assert b3.THREE.startswith("https://cdn.jsdelivr.net/npm/three@0.") and all(len(sha) == 64 for _, sha in b3.VENDOR.values())
    page = live.PAGE.read_text(encoding="utf-8")
    assert '"three": "/scene3d/vendor/three.module.min.js"' in page and "cdn." not in page
    for name in b3.VENDOR:
        assert name == "three.module.min.js" or f"/scene3d/vendor/{name}" in page or name == "utils/BufferGeometryUtils.js"      # the last is loaded by GLTFLoader
    assert "out/scene3d/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


@needs_glb
@pytest.mark.parametrize("model", MODELS)
def test_every_model_file_is_its_layout(model, monkeypatch):
    glb = b3.OUT / f"{model}.glb"
    assert glb.exists(), "python tools/build_scene3d.py"
    assert set(b3.glb_nodes(glb)) == scene3d.nodes(model) and b3.check(model, glb)
    if model in ("oil", "glycol"):                           # a layout changed after the build is found
        monkeypatch.setitem(scene3d.SIZE, *(("treater", (3.4, 7.6)) if model == "oil" else ("expansion", (3.0, 6.5))))
        assert not b3.check(model, glb)
