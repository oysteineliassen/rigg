"""Musklene på 3D-figuren: hver muskel er en form tegnet på en utbrettet del av kroppen.

Kroppen er brettet ut som en sylinder i fem deler (overkropp, overarm, underarm, lår, legg). Vannrett er vinkelen
rundt delen i grader (0 = forsiden, 90 = utsiden, 180 = baksiden, -90 = innsiden), loddrett er høyden i meter for
overkroppen og avstanden langs beinet for resten (0 = øverste ledd, -1 = nederste). Bare venstre side er tegnet;
høyre er speilet. lag() gir kartene rigg3d.py legger på huden.
"""
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, gaussian_filter1d, map_coordinates

# (gruppe i appen, del, dybde i mm, fiberretning, hjørnene). Fiberretning: None = langs muskelen, ellers punktet
# fibrene samles i (festet).
MUSCLES = {
    # --- overkroppen
    "bryst": ("CHEST", "torso", 7, (66, .705), [(3, .745), (15, .768), (32, .775), (46, .768), (56, .745), (64, .71), (62, .67),
                                              (54, .628), (46, .590), (34, .578), (20, .584), (8, .598), (3, .63)]),
    "mage1": ("ABS", "torso", 4.5, None, [(3, .570), (16, .566), (29, .556), (31, .535), (28, .524), (3, .528)]),
    "mage2": ("ABS", "torso", 4.5, None, [(3, .521), (29, .516), (32, .495), (30, .468), (3, .470)]),
    "mage3": ("ABS", "torso", 4.5, None, [(3, .462), (30, .460), (32, .435), (30, .405), (3, .407)]),
    "mage4": ("ABS", "torso", 3.0, None, [(3, .399), (30, .397), (31, .35), (26, .28), (14, .20), (3, .18)]),
    "skraa": ("ABS", "torso", 3.0, (20, .20), [(37, .30), (36, .42), (37, .50), (45, .525), (56, .515), (68, .488), (80, .455), (98, .43),
                                       (112, .39), (112, .355), (95, .345), (75, .335), (55, .31)]),
    "sag1": (None, "torso", 3.5, None, [(50, .612), (56, .628), (74, .600), (72, .582), (60, .590)]),
    "sag2": (None, "torso", 3.5, None, [(50, .582), (57, .592), (76, .566), (74, .548), (60, .558)]),
    "sag3": (None, "torso", 3.5, None, [(50, .552), (57, .562), (77, .533), (75, .516), (60, .526)]),
    "lat": ("BACK", "torso", 5, (92, .66), [(80, .60), (79, .55), (82, .505), (95, .47), (115, .445), (135, .415), (152, .39), (163, .405),
                                          (168, .46), (165, .52), (152, .575), (135, .605), (118, .632), (104, .65), (92, .635)]),
    "skulderblad": ("BACK", "torso", 4, (104, .72), [(109, .70), (110, .665), (122, .645), (138, .622), (152, .598), (160, .625),
                                                    (157, .68), (146, .715), (130, .738), (116, .735)]),
    "trapes": ("BACK", "torso", 5, (100, .80), [(176, .90), (160, .88), (140, .862), (118, .848), (95, .838), (80, .832), (84, .815),
                                               (100, .795), (118, .770), (136, .752), (152, .728), (162, .69), (166, .62), (172, .54),
                                               (176, .50)]),
    "ryggstrekker": ("BACK", "torso", 6, None, [(177, .49), (170, .46), (163, .405), (150, .385), (141, .34), (143, .29), (156, .25), (177, .25)]),
    # --- overarmen
    "skulder_fram": ("SHOULDERS", "ua", 5, (58, -.56), [(-26, .12), (-30, -.05), (-20, -.20), (5, -.33), (32, -.45), (52, -.52), (50, -.25), (44, .0),
                                                       (34, .16), (5, .20)]),
    "skulder_midt": ("SHOULDERS", "ua", 5, (64, -.60), [(39, .17), (49, .0), (55, -.25), (58, -.53), (70, -.55), (84, -.46), (96, -.2), (96, .0),
                                                       (88, .16), (65, .21)]),
    "skulder_bak": ("SHOULDERS", "ua", 5, (76, -.58), [(94, .16), (101, .0), (101, -.2), (90, -.45), (102, -.44), (126, -.31), (150, -.16),
                                                      (166, -.02), (160, .10), (125, .17)]),
    "biceps": ("BICEPS", "ua", 6, None, [(-70, -.30), (-20, -.28), (12, -.38), (26, -.47), (20, -.62), (0, -.74), (-32, -.86), (-52, -.88),
                                         (-80, -.76), (-98, -.58), (-95, -.40)]),
    "brachialis": ("BICEPS", "ua", 3, None, [(38, -.50), (60, -.58), (58, -.72), (35, -.88), (5, -.92), (0, -.84), (22, -.68)]),
    "triceps_ut": ("TRICEPS", "ua", 5, None, [(78, -.56), (98, -.49), (122, -.38), (146, -.26), (152, -.45), (144, -.64), (122, -.78),
                                              (92, -.80), (72, -.70)]),
    "triceps_lang": ("TRICEPS", "ua", 5, None, [(156, -.28), (180, -.20), (212, -.28), (238, -.44), (234, -.64), (212, -.78), (188, -.76),
                                                (165, -.66), (158, -.48)]),
    # --- underarmen
    "underarm1": (None, "fa", 3.5, None, [(-170, .0), (-135, .0), (-122, -.25), (-132, -.55), (-150, -.85), (-162, -.6), (-172, -.3)]),
    "underarm2": (None, "fa", 3.5, None, [(-116, -.02), (-80, -.02), (-68, -.25), (-80, -.6), (-100, -.9), (-116, -.6), (-118, -.3)]),
    "underarm3": (None, "fa", 3.5, None, [(-62, -.03), (-25, -.02), (-12, -.25), (-28, -.6), (-50, -.88), (-64, -.55), (-62, -.25)]),
    "underarm4": (None, "fa", 4.5, None, [(-5, .06), (35, .10), (52, -.15), (42, -.45), (18, -.8), (-2, -.62), (-8, -.25)]),
    "underarm5": (None, "fa", 4.0, None, [(60, .02), (100, .02), (112, -.25), (98, -.6), (72, -.85), (55, -.6), (58, -.2)]),
    "underarm6": (None, "fa", 3.5, None, [(120, .0), (165, .0), (176, -.3), (165, -.6), (135, -.88), (118, -.6), (120, -.25)]),
    # --- låret
    "laar_rett": ("QUADS", "th", 5, None, [(-12, .02), (24, .02), (32, -.25), (29, -.52), (14, -.76), (2, -.81), (-9, -.76), (-19, -.52), (-22, -.25)]),
    "laar_ytre": ("QUADS", "th", 5, None, [(32, .02), (72, .02), (90, -.3), (88, -.6), (66, -.82), (34, -.88), (20, -.81), (34, -.56), (38, -.28)]),
    "laar_indre": ("QUADS", "th", 6, None, [(-27, -.38), (-24, -.56), (-14, -.78), (-14, -.89), (-32, -.95), (-55, -.90), (-62, -.77), (-50, -.56)]),
    "adduktor": (None, "th", 3.5, None, [(-28, .0), (-28, -.32), (-52, -.52), (-67, -.74), (-84, -.88), (-104, -.72), (-108, -.4), (-95, -.1)]),
    "bakside_ytre": ("GLUTES_HAMS", "th", 5, None, [(102, -.1), (150, -.08), (174, -.12), (174, -.42), (160, -.68), (134, -.92), (116, -.94),
                                                   (104, -.65), (98, -.35)]),
    "bakside_indre": ("GLUTES_HAMS", "th", 5, None, [(180, -.12), (225, -.12), (244, -.42), (240, -.76), (226, -.96), (207, -.93),
                                                    (194, -.70), (181, -.44)]),
    # --- leggen
    "legg_ytre": ("CALVES", "sh", 5, None, [(116, -.05), (150, -.02), (177, -.05), (177, -.25), (172, -.37), (152, -.42), (124, -.38), (108, -.22)]),
    "legg_indre": ("CALVES", "sh", 6, None, [(183, -.05), (215, -.02), (244, -.06), (260, -.2), (252, -.36), (224, -.47), (198, -.45), (184, -.32)]),
    "flyndre_ytre": ("CALVES", "sh", 3, None, [(98, -.32), (118, -.43), (150, -.48), (176, -.44), (174, -.62), (150, -.72), (120, -.64), (100, -.5)]),
    "flyndre_indre": ("CALVES", "sh", 3, None, [(185, -.50), (222, -.53), (248, -.44), (264, -.36), (264, -.5), (235, -.68), (205, -.74), (186, -.66)]),
    "skinnebein": (None, "sh", 4, None, [(10, -.07), (38, -.10), (47, -.32), (36, -.58), (16, -.78), (8, -.55), (6, -.25)]),
    "leggside": (None, "sh", 3, None, [(54, -.08), (90, -.12), (94, -.45), (88, -.72), (72, -.76), (54, -.5), (52, -.25)]),
}
# mm per grad (omkretsen) og mm per enhet loddrett, for hver del.
SCALE = {"torso": (2.6, 1000), "ua": (1.0, 289), "fa": (.72, 312), "th": (1.5, 487), "sh": (.95, 482)}
# Så mye (mm) musklene vokser ut over det som er tegnet, så naboer møtes i en fure i stedet for et flatt bånd.
GROW = {"mag": 1.0, "sag": 1.0, "bry": 1.6, "laa": 4.6, "add": 4.0, "bak": 4.2, "leg": 3.5, "fly": 3.5, "lat": 4.0, "tra": 4.0,
        "sku": 3.4, "ryg": 3.0}
RNG = np.random.default_rng(3)


def _round(pts, steps=3):
    """Runder av hjørnene (Chaikin)."""
    p = np.array(pts, float)
    for _ in range(steps):
        q = np.roll(p, -1, 0)
        p = np.stack([p * .75 + q * .25, p * .25 + q * .75], 1).reshape(-1, 2)
    return p


def _noise1d(n=4096, sigma=1.0):
    a = gaussian_filter1d(RNG.standard_normal(n), sigma, mode="wrap")
    return a / np.abs(a).max()


STRIPE = _noise1d(4096, 2.2)


def _muscle(u, v, part, fiber, pts):
    """For punktene (u grader, v): avstand inn fra kanten i mm (negativ utenfor), og fiberstripene (-1..1)."""
    su, sv = SCALE[part]
    p = _round(pts) * [su, sv]
    lo, hi = p.min(0) - 12, p.max(0) + 12
    K = 2  # piksler per mm
    size = np.ceil((hi - lo) * K).astype(int) + 1
    im = Image.new("L", tuple(size), 0)
    ImageDraw.Draw(im).polygon([tuple(q) for q in (p - lo) * K], fill=1)
    a = np.array(im, bool)
    sd = (distance_transform_edt(a) - distance_transform_edt(~a)) / K
    out = np.full(len(u), -99.0)
    s = np.zeros(len(u))
    for off in (0, 360):
        U, Vv = (u + off) * su, v * sv
        m = (U > lo[0]) & (U < hi[0]) & (Vv > lo[1]) & (Vv < hi[1])
        if not m.any():
            continue
        x, y = (U[m] - lo[0]) * K, (Vv[m] - lo[1]) * K
        out[m] = map_coordinates(sd, [y, x], order=1, mode="nearest")
        if fiber is None:
            # Langs muskelen: hvor man er mellom venstre og høyre kant i samme høyde, så fibrene samles mot endene.
            rows = [np.nonzero(r)[0] for r in a]
            L = np.array([r[0] if len(r) else np.nan for r in rows])
            R = np.array([r[-1] if len(r) else np.nan for r in rows])
            idx = np.arange(len(rows)); ok = ~np.isnan(L)
            L, R = (gaussian_filter1d(np.interp(idx, idx[ok], e[ok]), 6 * K) for e in (L, R))
            yi = np.clip(y, 0, len(rows) - 1)
            l, r = np.interp(yi, idx, L), np.interp(yi, idx, R)
            w = np.nanmax(R - L) / K
            q = (x - l) / np.maximum(r - l, 8 * K) * w * 1.1       # mm på det bredeste
        else:
            f = np.array(fiber, float) * [su, sv]
            d = np.stack([U[m] - f[0], Vv[m] - f[1]], 1)
            q = np.arctan2(d[:, 1], d[:, 0]) * np.hypot(*(p - f).T).max() * .6
        s[m] = .7 * np.interp((q * 1.6) % 4096, np.arange(4096), STRIPE) + .3 * np.interp((q * 5) % 4096, np.arange(4096), STRIPE)
    return out, s


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _charts(pos, w, J):
    """(del -> (u, v, vekt)) for hudpunktene, speilet til venstre side."""
    X = pos.copy()
    X[:, 0] = np.abs(X[:, 0])
    out = {}
    body = 1 - smooth(w["upperarm"] + w["lowerarm"] + w["hand"], .45, .75)
    out["torso"] = (np.degrees(np.arctan2(X[:, 0], -X[:, 1])), X[:, 2],
                    body * (1 - smooth(w["thigh"], .5, .9)) * (1 - smooth(w["head"], .1, .5)))
    for part, a, b, mask in (("ua", "upperarm01.L", "lowerarm01.L", smooth(w["upperarm"], .3, .6)),
                             ("fa", "lowerarm01.L", "wrist.L", smooth(w["lowerarm"], .3, .7)),
                             ("th", "upperleg01.L", "lowerleg01.L", smooth(w["thigh"], .3, .7)),
                             ("sh", "lowerleg01.L", "foot.L", smooth(w["shin"], .3, .7))):
        A, B = J[a + "____head"], J[b + "____head"]
        ax = B - A
        L = np.linalg.norm(ax)
        ax = ax / L
        f = np.array([0, -1., 0])
        f = f - ax * f.dot(ax)
        f /= np.linalg.norm(f)
        o = np.cross(ax, f)
        o = o if o[0] > 0 else -o
        d = X - A
        t = d.dot(ax)
        p = d - np.outer(t, ax)
        out[part] = (np.degrees(np.arctan2(p.dot(o), p.dot(f))), -t / L, mask)
    return out


def lag(pos, nor, w, J):
    """Kart per hudpunkt: høyde (mm), hver muskelgruppe (0..1), fibre (-1..1), shorts (0..1) og avstand til shortskantene."""
    n = len(pos)
    F = np.zeros(n)
    M = {}
    ch = _charts(pos, w, J)
    best = np.zeros(n)
    owner = np.full(n, -1)
    edge = {}
    for i, (name, (grp, part, depth, fiber, pts)) in enumerate(MUSCLES.items()):
        u, v, mask = ch[part]
        sd, st = _muscle(u, v, part, fiber, pts)
        sd += GROW.get(name[:3], 2.6)
        r = max(sd.max(), 1)
        dome = 1 - (1 - np.clip(sd / min(r, 22), 0, 1)) ** 2.2
        h = depth * dome * mask
        F = np.where(h > best, st * smooth(sd, 0, 5) * mask, F)
        owner = np.where(h > best, i, owner)
        best = np.maximum(best, h)
        edge[i] = (grp, smooth(sd, 0, 1.8) * mask)
    H = best
    # Hvert punkt hører til én muskel (den som buler mest der), så fargen ikke renner over på naboen.
    for i, (grp, a) in edge.items():
        if grp:
            M[grp] = np.where(owner == i, a, M.get(grp, np.zeros(n)))
    # Shortsen: fra livet til litt ned på låret, med linning og fald.
    t_th = -ch["th"][1]
    x, y, z = np.abs(pos[:, 0]), pos[:, 1], pos[:, 2]
    waist = .300 + .012 * np.cos(np.radians(ch["torso"][0]) * 2) * -1
    leg = np.minimum((.30 - t_th) * 487, 400)            # mm til kanten nederst
    up = (waist - z) * 1000                             # mm til kanten øverst
    arm = w["arm"] > .5
    sd = np.where(arm | (z < -.05), -99, np.minimum(np.where(z < .16, leg, 400), up))
    # Setemuskelen vises gjennom shortsen.
    e = ((x - .088) / .080) ** 2 + ((z - .125) / .115) ** 2
    M["SETE"] = smooth(1 - e, 0, .12) * smooth(nor[:, 1], .1, .4) * (~arm)
    # Kort hår: over en hårfeste-linje rundt hodet (grader fra ansiktet -> høyde), og øyebryn.
    phi = np.degrees(np.arctan2(x, -(y + .03)))
    line = np.interp(phi, [0, 15, 30, 42, 52, 58, 62, 66, 73, 77, 92, 97, 108, 128, 180],
                     [1.078, 1.080, 1.074, 1.060, 1.040, 1.015, .985, .974, .974, .990, .985, .972, .955, .936, .930])
    grain = np.sin(phi * 9.1 + z * 700) * np.sin(phi * 5.3 - z * 1100)
    hair = smooth((z - line) * 1000 + grain * 1.2, -1.5, 3.0) * smooth(w["head"], .2, .5)
    hair *= 1 - smooth(x, .0775, .080) * (z < 1.006) * (phi > 66) * (phi < 108)     # ikke på øret
    curve = 1.0105 + .0045 * np.sin(np.clip((x - .012) / .042, 0, 1) * np.pi * .8)
    brow = smooth(3.2 - np.abs(z - curve) * 1000 - np.clip(x * 1000 - 34, 0, 99) * .09, 0, 1.2) * smooth(x, .011, .015) * (1 - smooth(x, .050, .055)) \
        * (y < -.09) * smooth(w["head"], .2, .5)
    return dict(H=H, F=F, M=M, shorts=sd, hair=np.maximum(hair, brow * .85), grain=grain)
