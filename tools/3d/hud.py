"""Leser MakeHuman-kroppen og legger huden ut som et bilde (UV), så musklene kan tegnes på den i høy oppløsning.

Hvert punkt i UV-bildet får plass i hvilestilling, retning (normal) og hvilke ben huden følger. muskler.py
bruker dette til å lage fargekartene og høydekartet som rigg3d.py legger på kroppen.
"""
import json, os
import numpy as np

HERE = os.environ.get("MODELL") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "modell")


def _target(P, fn, w):
    a = np.loadtxt(os.path.join(HERE, fn), comments="#")
    P[a[:, 0].astype(int)] += a[:, 1:4] * w


# Hver muskelgruppe for seg. Over 1,0 forvrenger formen (særlig leggene), så bein og legger holdes innenfor.
LOCAL = {"upperarm-muscle": 1.3, "upperarm-shoulder-muscle": 1.3, "lowerarm-muscle": 1.0,
         "upperleg-muscle": 1.0, "lowerleg-muscle": 0.55, "torso-muscle-pectoral": 0.5, "torso-muscle-dorsi": 1.2}


def load():
    """(P, faces, uv, uvfaces, groups): punkter i meter (Z opp, -Y fram, figurens venstre er +X)."""
    P, vt, groups, group = [], [], {}, None
    for line in open(os.path.join(HERE, "base.obj")):
        if line.startswith("v "):
            P.append([float(c) for c in line.split()[1:4]])
        elif line.startswith("vt "):
            vt.append([float(c) for c in line.split()[1:3]])
        elif line.startswith("g "):
            group = line.split()[1]
        elif line.startswith("f "):
            ps = [p.split("/") for p in line.split()[1:]]
            groups.setdefault(group, []).append(([int(p[0]) - 1 for p in ps], [int(p[1]) - 1 for p in ps]))
    P, vt = np.array(P), np.array(vt)
    _target(P, "caucasian-male-young.target", 1.0)
    _target(P, "universal-male-young-maxmuscle-averageweight.target", 1.15)
    _target(P, "universal-male-young-maxmuscle-minweight.target", 0.45)
    for fn in sorted(os.listdir(os.path.join(HERE, "lokal"))):
        key = fn.replace("-incr.target", "")
        key = key[2:] if key[:2] in ("l-", "r-") else key
        _target(P, os.path.join("lokal", fn), LOCAL[key])
    _target(P, "male-young-averagemuscle-averageweight-maxheight.target", 0.25)
    # MakeHuman: Y opp, Z fram, desimeter -> Blender: Z opp, -Y fram, meter.
    P = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1) * 0.1
    return P, vt, groups


def skeleton(P):
    skel = json.load(open(os.path.join(HERE, "default.mhskel")))
    J = {n: P[idx].mean(0) for n, idx in skel["joints"].items()}
    weights = json.load(open(os.path.join(HERE, "default_weights.mhw")))["weights"]
    return skel, J, weights


PARTS = {"arm": ("upperarm", "lowerarm", "wrist", "finger", "metacarpal", "clavicle", "shoulder"),
         "upperarm": ("upperarm", "shoulder01"), "lowerarm": ("lowerarm",), "hand": ("wrist", "finger", "metacarpal"),
         "thigh": ("upperleg",), "shin": ("lowerleg",), "foot": ("foot", "toe"),
         "head": ("head", "neck02", "neck03", "eye", "jaw", "tongue", "oris", "levator", "orbicularis", "temporalis",
                  "special", "risorius", "oculi")}


def vertex_normals(P, tris):
    n = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, tris[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def texels(P, vt, faces, weights, res):
    """Ett sett verdier per hudpunkt i UV-bildet: (rad, kolonne, plass, normal, {del: vekt})."""
    tv, tt = [], []
    for v, t in faces:
        for a, b, c in ((0, 1, 2), (0, 2, 3)) if len(v) == 4 else ((0, 1, 2),):
            tv.append((v[a], v[b], v[c]))
            tt.append((t[a], t[b], t[c]))
    tv, tt = np.array(tv), np.array(tt)
    N = vertex_normals(P, tv)
    W = np.zeros((len(P), len(PARTS)))
    for bone, lst in weights.items():
        for k, pre in enumerate(PARTS.values()):
            if bone.startswith(pre):
                a = np.array(lst)
                np.add.at(W[:, k], a[:, 0].astype(int), a[:, 1])
    tri = np.full((res, res), -1, np.int32)
    bary = np.zeros((res, res, 3), np.float32)
    uv = vt * res
    for i, (a, b, c) in enumerate(uv[tt]):
        x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
        x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, res - 1), min(y1, res - 1)
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / d
        l2 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / d
        l3 = 1 - l1 - l2
        m = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
        yy, xx = np.nonzero(m)
        tri[y0 + yy, x0 + xx] = i
        bary[y0 + yy, x0 + xx] = np.stack([l1[m], l2[m], l3[m]], 1)
    r, c = np.nonzero(tri >= 0)
    t, w = tv[tri[r, c]], bary[r, c][:, :, None]
    pos, nor, prt = (P[t] * w).sum(1), (N[t] * w).sum(1), (W[t] * w).sum(1)
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
    return r, c, pos, nor, {k: prt[:, i] for i, k in enumerate(PARTS)}
