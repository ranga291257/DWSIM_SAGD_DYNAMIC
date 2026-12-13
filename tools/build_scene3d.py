"""Build the 3D picture of the plant for the operator station: out/scene3d/<model>.glb, with Blender, no window.

  python tools/build_scene3d.py                 all five pictures; also fetches the three.js files the page needs, once
  python tools/build_scene3d.py --model oil     one of them (steam, well, oil, soft, glycol)
  python tools/build_scene3d.py --no-fetch      models only
  BLENDER=<path to blender.exe>                 if Blender is not on the path or in Program Files

The layout comes from pf/scene3d.py (schematic, not the site layout). This file runs twice: first with the project's
Python (writes the layout as JSON, starts Blender, checks the result), then inside Blender (makes the meshes, exports).
Nothing written here is in git (out/scene3d/). three.js is pinned by version and SHA-256; the page loads it from this
machine only, never from the internet.
"""
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "scene3d"
SEGMENTS = 48

THREE = "https://cdn.jsdelivr.net/npm/three@0.170.0/"
VENDOR = {                                               # file under out/scene3d/vendor/ -> (path in the package, SHA-256)
    "three.module.min.js": ("build/three.module.min.js", "08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7"),
    "loaders/GLTFLoader.js": ("examples/jsm/loaders/GLTFLoader.js", "45139faddd5aaf48ed2d62203d976e5cbd703db1a592de40527f9f6cf58abd44"),
    "utils/BufferGeometryUtils.js": ("examples/jsm/utils/BufferGeometryUtils.js", "c25b7930e570e9ec56173cd3b866ec8d2e10016630db3937efb439daf1cedbf6"),
    "controls/OrbitControls.js": ("examples/jsm/controls/OrbitControls.js", "80efaadea4f8a636a65fb0bd08bfef62f3d93a0bb94e2e7500f23176c5c07f4e"),
}


# ---------------------------------------------------------------------- inside Blender
def in_blender(src, dest):
    import bmesh
    import bpy
    from mathutils import Matrix, Vector

    def add(bm, part):
        at = Matrix.Translation(part["at"])
        if part["kind"] == "box":
            bmesh.ops.create_cube(bm, size=1.0, matrix=at @ Matrix.Diagonal((*part["size"], 1.0)))
        elif part["kind"] == "prism":                    # upside-down triangle along x
            dx, dy, dz = (v / 2 for v in part["size"])
            a, b = ([bm.verts.new(at @ Vector(v)) for v in ((x, 0.0, -dz), (x, dy, dz), (x, -dy, dz))] for x in (-dx, dx))
            for face in (a[::-1], b, (a[0], a[1], b[1], b[0]), (a[1], a[2], b[2], b[1]), (a[2], a[0], b[0], b[2])):
                bm.faces.new(face)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        else:
            d, length = part["size"]
            turn = {"x": Matrix.Rotation(math.pi / 2, 4, "Y"), "y": Matrix.Rotation(math.pi / 2, 4, "X"), "z": Matrix.Identity(4)}[part["axis"]]
            bmesh.ops.create_cone(bm, cap_ends=True, segments=SEGMENTS, radius1=d / 2, radius2=d / 2, depth=length, matrix=at @ turn)

    def obj(name, parts):
        bm = bmesh.new()
        for p in parts:
            add(bm, p)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        return o

    bpy.ops.wm.read_factory_settings(use_empty=True)
    for it in json.loads(Path(src).read_text(encoding="utf-8")):
        o = obj(it["tag"], it["parts"])
        lv = it.get("level")
        if lv and "parts" in lv:                         # full, its origin at 0 %: the page cuts it at the level
            c = obj(it["tag"] + "_fill", lv["parts"])
            c.parent, c.location = o, lv["at"]
        elif lv:                                         # the liquid at 100 %, its origin at 0 %: the page scales it in z
            c = obj(it["tag"] + "_level", [dict(kind="cyl", at=(0.0, 0.0, lv["h"] / 2), size=(lv["d"], abs(lv["h"])), axis="z")])
            c.parent, c.location = o, lv["at"]
    bpy.ops.export_scene.gltf(filepath=str(dest), export_format="GLB", export_materials="NONE", export_animations=False)


# ---------------------------------------------------------------------- with the project's Python
def find_blender():
    import os
    import shutil
    cands = [os.environ.get("BLENDER"), shutil.which("blender")]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if base:
            cands += sorted((str(p) for p in Path(base).glob("Blender Foundation/Blender */blender.exe")), reverse=True)
    return next((c for c in cands if c and Path(c).is_file()), None)


def fetch():
    """The pinned three.js files, once. A file with the wrong hash is not kept."""
    import hashlib
    import urllib.request
    for name, (path, sha) in VENDOR.items():
        f = OUT / "vendor" / name
        if f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == sha:
            continue
        data = urllib.request.urlopen(urllib.request.Request(THREE + path, headers={"User-Agent": "python-urllib"}), timeout=60).read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(f"FAIL three.js {name}: SHA-256 is not the pinned one; nothing written")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        print(f"fetched {name} ({len(data) / 1e3:.0f} kB)")


def glb_nodes(path):
    """Node name -> (lowest corner, highest corner, translation) as stored in the file: y is up, z is minus the layout's y."""
    import struct
    raw = Path(path).read_bytes()
    magic, _version, _length, n, kind = struct.unpack_from("<4sIIII", raw, 0)
    if magic != b"glTF" or kind != 0x4E4F534A:
        raise ValueError(f"{path} is not a GLB file")
    g = json.loads(raw[20:20 + n])
    out = {}
    for node in g["nodes"]:
        if "mesh" in node:
            acc = g["accessors"][g["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
            out[node["name"]] = (acc["min"], acc["max"], node.get("translation", [0.0, 0.0, 0.0]))
    return out


def check(model, glb):
    """The file against the layout and the model: every node there, vessel sizes, liquid at 100 % against the level span."""
    from pf import scene3d
    from pf.steam_section import P
    nodes, rows, bad = glb_nodes(glb), [], []

    def line(what, got, want, unit, tol):
        ok = abs(got / want - 1) <= tol
        rows.append(f"| {what} | {got:.4g} | {want:.4g} | {unit} | {got / want:.3f} | {'OK' if ok else 'FAIL'} |")
        if not ok:
            bad.append(what)

    items = scene3d.layout(model)
    want = scene3d.nodes(model)
    if set(nodes) != want:
        bad.append(f"nodes differ: missing {sorted(want - set(nodes))}, extra {sorted(set(nodes) - want)}")
    for it in items:
        if it["tag"] not in nodes:
            continue
        lo, hi, _ = nodes[it["tag"]]
        los, his = zip(*(scene3d.extent(p) for p in it["parts"]))
        for k, (a, name) in enumerate(((0, "x"), (2, "z"), (1, "y"))):          # file axis k holds layout axis a
            w_lo, w_hi = min(v[a] for v in los), max(v[a] for v in his)
            g_lo, g_hi = (lo[k], hi[k]) if a != 1 else (-hi[k], -lo[k])
            if abs(g_lo - w_lo) > 0.01 or abs(g_hi - w_hi) > 0.01:
                bad.append(f"{it['tag']} {name}: file {g_lo:.2f} to {g_hi:.2f} m, layout {w_lo:.2f} to {w_hi:.2f} m")
    if model == "steam" and "V-5104" in nodes and "V-5701" in nodes:
        by = {it["tag"]: it for it in items}
        for tag, d, h, span, rho, hand in (("V-5104", "sep_diameter", "sep_height", "span_sep", 690.0, "0.785 x 1.2^2 x 1.2 x 690 = 0.94 t"),
                                           ("V-5701", "fd_diameter", "fd_height", "span_fd", 887.0, "0.785 x 1.3^2 x 3.0 x 887 = 3.5 t")):
            lo, hi, _ = nodes[tag]
            line(f"{tag} diameter in the file, against the model", hi[0] - lo[0], P[d], "m", 0.01)
            line(f"{tag} height in the file, against the model", hi[1] - lo[1], P[h], "m", 0.01)
            llo, lhi, at = nodes[tag + "_level"]
            line(f"{tag} liquid drawn at 100 %, against the level span (hand: {hand})",
                 math.pi / 4 * (lhi[0] - llo[0]) ** 2 * (lhi[1] - llo[1]) * rho, P[span], "kg", 0.10)
            line(f"{tag} height of the 0 % level, against the layout", at[1], by[tag]["level"]["at"][2], "m", 0.01)

    def size(tag):                                       # of a node, in layout axes
        lo, hi, _ = nodes[tag]
        return hi[0] - lo[0], hi[2] - lo[2], hi[1] - lo[1]
    if model == "well" and not bad:
        from pf.well_pair import WellPair
        w = WellPair()
        line("WP-1304_fill height, against pool depth plus head of the model (hand: 3.0 + 7.5 = 10.5 m)", size("WP-1304_fill")[2], w.h0 + w.Hh, "m", 0.01)
    if model == "oil" and not bad:
        from pf.oil_treating import Train
        t, (dt, lt), (ds, hs) = Train(), scene3d.SIZE["treater"], scene3d.SIZE["slop"]
        lf, df, _ = size("V-2201A_fill")
        line("V-2201A water at 100 %, against the interface span (hand: 0.785 x 3.6^2 x 13.4 = 136 m3)", math.pi / 4 * df ** 2 * lf, t.V_span, "m3", 0.05)
        line("V-2201A shell, against the FWKO volume of the model (hand: 427 m3/h x 20 min = 142 m3)", scene3d.volume(items[0]["parts"][0]), t.V_f, "m3", 0.02)
        line("V-2301A shell, against the treater residence of the model (hand: 129 m3/h x 25 min = 54 m3)", math.pi / 4 * dt ** 2 * lt, t.q_oil_out * t.res_trt / 60, "m3", 0.02)
        line("T-2701, against the workbook (hand: 0.785 x 13^2 x 11.3 = 1,500 m3)", math.pi / 4 * size("T-2701")[0] ** 2 * size("T-2701")[2], 1500.0, "m3", 0.01)
        line("T-2701 drawn size, against the layout", size("T-2701")[0] * size("T-2701")[2], ds * hs, "m2", 0.01)
    if model == "soft" and not bad:
        from pf.water_utilities import WacBed
        d, _, h = size("V-4401C_level")
        line("V-4401C resin drawn at 100 %, against the bed volume of the model (hand: 5,700 / 24 / 16 = 14.8 m3)", math.pi / 4 * (d / scene3d.LIQUID) ** 2 * h, WacBed().bed_m3, "m3", 0.02)
    if model == "glycol" and not bad:
        line("V-6501 shell, against the workbook (hand: 0.785 x 2.8^2 x 6.5 = 40 m3)", scene3d.volume(next(it for it in items if it["tag"] == "V-6501")["parts"][0]), 40.0, "m3", 0.01)
    print("\n".join(["| Check | File | Expected | Unit | Ratio | Verdict |", "|---|---|---|---|---|---|", *rows]))
    for b in bad:
        print("FAIL", b)
    return not bad


def build(blender, model):
    import subprocess
    from pf import scene3d
    src, glb = OUT / f"{model}.json", OUT / f"{model}.glb"
    src.write_text(json.dumps(scene3d.layout(model)), encoding="utf-8")
    glb.unlink(missing_ok=True)
    p = subprocess.run([blender, "--background", "--factory-startup", "--python", str(Path(__file__).resolve()), "--", str(src), str(glb)],
                       capture_output=True, text=True)
    if p.returncode != 0 or not glb.is_file():
        print((p.stdout + p.stderr)[-2000:])
        print(f"FAIL 3D model {model}: Blender did not write {glb.name}")
        return False
    return True


def report(model):
    glb = OUT / f"{model}.glb"
    ok = check(model, glb)
    print(f"{'ok' if ok else 'FAIL'} 3D model {model}: {glb.relative_to(ROOT).as_posix()}, {glb.stat().st_size / 1e3:.0f} kB, {len(glb_nodes(glb))} nodes")
    return ok


def main():
    import argparse
    sys.path.insert(0, str(ROOT))
    from pf import scene3d
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", nargs="*", default=list(scene3d.MODELS), choices=list(scene3d.MODELS))
    ap.add_argument("--no-fetch", action="store_true", help="do not fetch the three.js files")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not a.no_fetch:
        fetch()
    blender = find_blender()
    if not blender:
        print("SKIPPED 3D model: Blender not found (put it on the path or set BLENDER to blender.exe)")
        return 0
    with ThreadPoolExecutor() as ex:                     # one Blender per model, all at once
        built = list(ex.map(lambda m: build(blender, m), a.model))
    return 1 if [m for m, ok in zip(a.model, built, strict=True) if not (ok and report(m))] else 0


if __name__ == "__main__":
    if "bpy" in sys.modules or any(Path(x).name.lower().startswith("blender") for x in sys.argv[:1]):
        in_blender(*sys.argv[sys.argv.index("--") + 1:])
    else:
        sys.exit(main())
