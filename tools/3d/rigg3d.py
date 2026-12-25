"""Rigg 3D: øvelsesfigurer laget med MakeHuman-modellen (CC0) i Blender (Cycles).

Oppsett: ./hent_modell.sh (modellen), og Blender som Python-modul: python3.11 -m venv b3d && b3d/bin/pip install -r requirements.txt
Kjør:    b3d/bin/python rigg3d.py <øvelse> <ut-mappe> [bilder fra start til ytterstilling, 0 = tre stillbilder] [størrelse]
Sjekk:   SJEKK=1 b3d/bin/python rigg3d.py <øvelse> x   (måler om armene går inn i overkroppen)

Hver øvelse er en funksjon som setter figuren i stilling for s = 0..1 (start -> slutt) og sier hvor manualene
holdes. Rammeverket tar seg av kropp, muskelfarger (samme vekting som muskelkartet i appen), grep og lys.
Kroppen leses i hud.py, og musklene er tegnet i muskler.py.
        HOPP=1 ser etter ledd som hopper mellom bildene, og UTSNITT=1 foreslår kamerautsnittet.
De fleste øvelsene uten vektstang og benk ligger i flere_ovelser.py. Oppvarmingen ligger i oppvarming.py.
Nærbilde til kontroll: NAER="x,y,z,zoom[,vinkel]". Færre prøver (raskere, mer korn): PROVER=12.
Annen kameravinkel og -høyde: KAMERA=120 HOYDE=1.5.
"""
import math, os, re, sys
import bpy
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from scipy.ndimage import distance_transform_edt, gaussian_filter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hud, muskler

HERE = hud.HERE
TOOLS = os.path.dirname(os.path.abspath(__file__))
EX = sys.argv[1] if len(sys.argv) > 1 else "goblet_squat"
OUT = sys.argv[2] if len(sys.argv) > 2 else HERE
NFRAMES = int(sys.argv[3]) if len(sys.argv) > 3 else 0
SIZE = int(sys.argv[4]) if len(sys.argv) > 4 else 600


def ramp(x, a, b):
    return max(0.0, min(1.0, (x - a) / (b - a)))


# ======================================================================== KROPPEN
P0, UV, GROUPS = hud.load()
V = [Vector(p) for p in P0]
SKIN = GROUPS["body"]
EYES = GROUPS["helper-l-eye"] + GROUPS["helper-r-eye"]
faces = [v for v, _ in SKIN + EYES]
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
mesh = bpy.data.meshes.new("kropp")
mesh.from_pydata([tuple(v) for v in V], [], faces)
mesh.uv_layers.new(name="uv").data.foreach_set("uv", UV[[i for _, t in SKIN + EYES for i in t]].ravel())
mesh.polygons.foreach_set("material_index", [0] * len(SKIN) + [1] * len(EYES))
rest = mesh.attributes.new("hvile", "FLOAT_VECTOR", "POINT")
rest.data.foreach_set("vector", P0.astype(np.float32).ravel())
mesh.update()
body = bpy.data.objects.new("kropp", mesh)
bpy.context.scene.collection.objects.link(body)

skel, J, weights = hud.skeleton(P0)
J = {k: Vector(v) for k, v in J.items()}
wmap = {}
for bone, lst in weights.items():
    for vi, w in lst:
        wmap.setdefault(vi, {})[bone] = w


def bone_w(vi, *prefixes):
    return sum(w for b, w in wmap.get(vi, {}).items() if b.startswith(prefixes))


# ======================================================================== MUSKLER
# Kartene fra muskler.py, lagret mellom kjøringene (de er like for alle øvelsene).
RES = 2048


def skin_maps():
    src = max(os.path.getmtime(os.path.join(os.path.dirname(os.path.abspath(hud.__file__)), f)) for f in ("hud.py", "muskler.py"))
    fn = os.path.join(HERE, "kart.npz")
    if os.path.exists(fn) and os.path.getmtime(fn) > src:
        return dict(np.load(fn))
    r, c, pos, nor, w = hud.texels(P0, UV, GROUPS["body"], weights, RES)
    k = muskler.lag(pos, nor, w, {n: np.array(v) for n, v in J.items()})
    out = dict(r=r, c=c, H=k["H"], F=k["F"], shorts=k["shorts"], hair=k["hair"], grain=k["grain"], **{"M_" + g: a for g, a in k["M"].items()})
    out = {n: a if n in "rc" else a.astype(np.float32) for n, a in out.items()}
    np.savez(fn, **out)
    return out


# Muskelvektene leses rett fra appen, så figuren alltid får samme farger som muskelkartet der.
# >= 0,75 mye (rød), >= 0,4 middels (oransje).
def read_weights():
    src = open(os.path.join(TOOLS, "../../app/src/main/java/no/rigg/app/MuscleWeights.kt"), encoding="utf-8").read()
    return {e: {m: float(w) for m, w in re.findall(r"(\w+) to ([\d.]+)", ws)} for e, ws in re.findall(r'"(\w+)" to w\(([^)]*)\)', src)}


# Oppvarming som ikke er en øvelse i appen, og derfor ikke står i MuscleWeights.kt: musklene den varmer opp.
WARMUP_WEIGHTS = {
    "jumping_jack": {"SHOULDERS": 0.5, "CALVES": 0.5, "QUADS": 0.4, "GLUTES_HAMS": 0.4},
    "hip_hinge": {"GLUTES_HAMS": 1, "BACK": 0.5},
    "leg_swing": {"GLUTES_HAMS": 0.6, "QUADS": 0.5},
    "arm_circles": {"SHOULDERS": 1, "BACK": 0.3},
    "band_pull_apart": {"BACK": 1, "SHOULDERS": 0.6},
    "scap_squeeze": {"BACK": 1, "SHOULDERS": 0.3},
    "cat_cow": {"BACK": 1, "ABS": 0.5},
}
WEIGHTS = {**read_weights(), **WARMUP_WEIGHTS}


def uv_image(maps, a):
    """Verdier per hudpunkt -> UV-bilde. Fylles utover fra kantene, så skjøtene i UV-kartet ikke synes."""
    im = np.zeros((RES, RES) + a.shape[1:], np.float32)
    im[maps["r"], maps["c"]] = a
    return im[FILL[0], FILL[1]]


def paint():
    """(farge, høyde i meter, ruhet) som UV-bilder for øvelsen."""
    global FILL
    k = skin_maps()
    used = np.ones((RES, RES), bool)
    used[k["r"], k["c"]] = False
    FILL = distance_transform_edt(used, return_distances=False, return_indices=True)
    H, F = k["H"], k["F"]
    lin = lambda t, x, y: (1 - t)[:, None] * np.array(x) + t[:, None] * np.array(y)
    mye, middels = np.zeros(len(H)), np.zeros(len(H))
    for m, w in WEIGHTS[EX].items():
        for g in {"GLUTES_HAMS": ("GLUTES_HAMS", "SETE")}.get(m, (m,)):
            if w >= 0.75:
                mye = np.maximum(mye, k["M_" + g])
            elif w >= 0.4:
                middels = np.maximum(middels, k["M_" + g])
    # Søkkene mellom musklene: der høyden er lavere enn rundt.
    Hi = uv_image(k, H)
    groove = np.clip((gaussian_filter(Hi, 7) - Hi)[k["r"], k["c"]] / 1.6, 0, 1)
    f = np.clip(0.5 + 0.5 * F, 0, 1)
    col = np.tile([0.235, 0.232, 0.245], (len(H), 1)) * (1 + 0.16 * F)[:, None]
    fibre = np.where(H > 0.2, f, 0.5)
    col = lin(middels, 1, 0) * col + middels[:, None] * lin(fibre, (0.62, 0.17, 0.035), (0.92, 0.36, 0.08))
    col = lin(mye, 1, 0) * col + mye[:, None] * lin(fibre, (0.44, 0.022, 0.016), (0.80, 0.07, 0.04))
    col *= (1 - 0.6 * groove)[:, None]
    sd = k["shorts"]
    on = np.clip(sd / 1.2 + 0.5, 0, 1)
    cloth = np.tile([0.016, 0.016, 0.019], (len(H), 1))
    seam = np.exp(-((sd - 13) / 1.2) ** 2) + np.exp(-((sd - 1.5) / 1.5) ** 2)
    cloth *= (1 + 2.0 * seam)[:, None]
    # Setet arbeider under shortsen: muskelen skinner gjennom stoffet.
    glute = k["M_SETE"] * (WEIGHTS[EX].get("GLUTES_HAMS", 0) >= 0.4)
    tint = (0.40, 0.025, 0.018) if WEIGHTS[EX].get("GLUTES_HAMS", 0) >= 0.75 else (0.50, 0.14, 0.03)
    cloth = cloth * (1 - glute[:, None]) + glute[:, None] * np.array(tint) * 0.8
    col = col * (1 - on[:, None]) + cloth * on[:, None]
    hair = k["hair"]
    col = col * (1 - hair[:, None]) + hair[:, None] * np.array([0.016, 0.0145, 0.014]) * (1 + 0.15 * k["grain"])[:, None]
    h = H * (1 - on * 0.75) + F * 0.22 * (1 - on) + 1.6 * np.clip(sd / 1.5 + 0.5, 0, 1) - 0.7 * np.exp(-((sd - 13) / 1.0) ** 2) \
        + hair * (1.0 + 0.15 * k["grain"])
    rough = 0.5 + 0.35 * on - 0.04 * F + 0.25 * hair
    return uv_image(k, col), uv_image(k, h) / 1000, uv_image(k, rough)


# ======================================================================== SKJELETT
arm_data = bpy.data.armatures.new("skjelett")
arm = bpy.data.objects.new("skjelett", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
for name, b in skel["bones"].items():
    eb = arm_data.edit_bones.new(name)
    eb.head, eb.tail = J[b["head"]], J[b["tail"]]
    if (eb.tail - eb.head).length < 1e-4:
        eb.tail = eb.head + Vector((0, 0, 0.01))
for name, b in skel["bones"].items():
    if b["parent"]:
        arm_data.edit_bones[name].parent = arm_data.edit_bones[b["parent"]]
        arm_data.edit_bones[name].use_connect = False
bpy.ops.object.mode_set(mode="OBJECT")
# Deltamuskelen og toppen av overarmen skal følge overarmen, ikke skulderbladet. Med MakeHuman-vektene blir
# huden der liggende igjen når armen løftes over hodet, og skulderen krølles. Flytter derfor vekten fra
# skulderbladet/kragebeinet til overarmen gradvis utover fra skulderleddet.
DELT_A, DELT_B, DELT_K = (float(x) for x in os.environ.get("DELTVEKT", "-0.04,0.03,0.8").split(","))
for side in ("L", "R"):
    ua = skel["bones"][f"upperarm01.{side}"]
    h, d = J[ua["head"]], (J[ua["tail"]] - J[ua["head"]]).normalized()
    for vi, ws in wmap.items():
        g = ws.get(f"shoulder01.{side}", 0) + ws.get(f"clavicle.{side}", 0)
        k = DELT_K * ramp((V[vi] - h).dot(d), DELT_A, DELT_B)
        if g <= 0 or k <= 0:
            continue
        for b in (f"shoulder01.{side}", f"clavicle.{side}"):
            if b in ws:
                ws[b] *= 1 - k
        ws[f"upperarm01.{side}"] = ws.get(f"upperarm01.{side}", 0) + g * k
weights = {}
for vi, ws in wmap.items():
    for bone, w in ws.items():
        weights.setdefault(bone, []).append((vi, w))
for bone, lst in weights.items():
    vg = body.vertex_groups.new(name=bone)
    for vi, w in lst:
        vg.add([vi], w, "REPLACE")
mod = body.modifiers.new("skjelett", "ARMATURE")
mod.object = arm
mod.use_deform_preserve_volume = os.environ.get("DQ", "0") == "1"
DQLOK = os.environ.get("DQLOK", "1") == "1"
if DQLOK:
    # Volumbevarende deformasjon bare rundt skulderleddet (ellers sveller overkroppen): andre skjelett-modifier
    # i "multi"-modus som blandes inn etter en vertexgruppe.
    vg = body.vertex_groups.new(name="skulder_dq")
    for side in ("L", "R"):
        hz = J[skel["bones"][f"upperarm01.{side}"]["head"]].z
        sx = 1 if side == "L" else -1
        for vi in wmap:
            if V[vi].x * sx <= 0:
                continue
            w = ramp(bone_w(vi, f"clavicle.{side}", f"shoulder01.{side}", f"upperarm01.{side}"), 0.15, 0.5)
            w *= ramp(V[vi].z, hz - 0.11, hz - 0.05)
            if w > 0:
                vg.add([vi], w, "REPLACE")
    mod2 = body.modifiers.new("skjelett_dq", "ARMATURE")
    mod2.object = arm
    mod2.use_deform_preserve_volume = True
    mod2.use_multi_modifier = True
    mod2.vertex_group = "skulder_dq"
# Glatter ut krøllene ved skulderen (relativt til hvileformen, så detaljene beholdes).
CS = int(os.environ.get("CSMOOTH", 20))
if CS:
    vg = body.vertex_groups.new(name="skuldersmooth")
    for vi in wmap:
        w = min(1.0, 1.5 * bone_w(vi, "clavicle", "shoulder01", "upperarm01"))
        if w > 0:
            vg.add([vi], w, "REPLACE")
    cs = body.modifiers.new("skulderglatt", "CORRECTIVE_SMOOTH")
    cs.vertex_group = "skuldersmooth"
    cs.iterations = CS
    cs.smooth_type = "LENGTH_WEIGHTED"
    cs.rest_source = "ORCO"
    cs.use_pin_boundary = False
body.parent = arm
bpy.context.view_layer.objects.active = body
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.mesh.select_loose()
bpy.ops.mesh.delete(type="VERT")
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.object.shade_smooth()
sub = body.modifiers.new("glatt", "SUBSURF")
sub.levels = 1
sub.render_levels = 2
# Bare skjelettet trengs mens stillingen regnes ut; kroppen deformeres først ved rendering (raskere).
mod.show_viewport = False
sub.show_viewport = False
if DQLOK:
    mod2.show_viewport = False
if CS:
    cs.show_viewport = False

PB = arm.pose.bones
REST = {n: (arm_data.bones[n].head_local.copy(), arm_data.bones[n].tail_local.copy()) for n in arm_data.bones.keys()}


def upd():
    bpy.context.view_layer.update()


def rotate_world(pb, q, pivot):
    pb.matrix = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot) @ pb.matrix
    upd()


def rot(pb, axis, deg, pivot=None):
    rotate_world(pb, Matrix.Rotation(math.radians(deg), 4, axis).to_quaternion(), pivot or pb.head.copy())


def aim(pb, point_now, point_want):
    h = pb.head.copy()
    rotate_world(pb, (point_now - h).rotation_difference(point_want - h), h)


def reset():
    for pb in PB:
        pb.matrix_basis = Matrix.Identity(4)
    upd()


def two_bone(a, c, l1, l2, hint):
    """Midtleddet (kne/albue) mellom a og c med lengdene l1 og l2, bøyd mot [hint]."""
    d = c - a
    L = min(d.length, l1 + l2 - 1e-5)
    x = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    h = math.sqrt(max(l1 * l1 - x * x, 0))
    u = d.normalized()
    side = u.cross(hint).cross(u).normalized()
    return a + u * x + side * h


def move_root(delta):
    m = PB["root"].matrix.copy()
    m.translation += delta
    PB["root"].matrix = m
    upd()


def lean(deg, spread=(0.6, 0.3, 0.1), head=0.55):
    """Overkroppen fram (positiv). [spread]: hvor mye nederst, midt og øverst i ryggen (rett rygg = alt nederst).
    [head]: hvor mye hodet løftes tilbake (0 = følger ryggen, 1 = ser rett fram)."""
    X = Vector((1, 0, 0))
    for bone, k in zip(("spine05", "spine03", "spine01"), spread):
        if k:
            rot(PB[bone], X, deg * k)
    rot(PB["neck01"], X, -deg * head)


def leg(side, ankle, hint=Vector((0, -1, 0)), foot_dir=None, foot_x=Vector((1, 0, 0))):
    """Beinet: kneet regnes ut, ankelen havner på [ankle], foten peker [foot_dir] (standard: flatt som i hvile).
    [foot_x]: retningen på tvers av foten (standard: vannrett)."""
    hip = PB[f"upperleg01.{side}"].head.copy()
    knee_r = REST[f"lowerleg01.{side}"][0]
    l1 = (knee_r - REST[f"upperleg01.{side}"][0]).length
    l2 = (REST[f"foot.{side}"][0] - knee_r).length
    knee = two_bone(hip, ankle, l1, l2, hint)
    aim(PB[f"upperleg01.{side}"], PB[f"lowerleg01.{side}"].head.copy(), knee)
    aim(PB[f"lowerleg01.{side}"], PB[f"foot.{side}"].head.copy(), ankle)
    # Foten: peker [d], uten å vri seg rundt (fotsålen ned, sidene vannrett som i hvilestilling).
    ft = PB[f"foot.{side}"]
    d = (foot_dir if foot_dir is not None else (REST[f"foot.{side}"][1] - REST[f"foot.{side}"][0])).normalized()
    Rf = ft.matrix.to_3x3() @ arm_data.bones[f"foot.{side}"].matrix_local.to_3x3().inverted()
    f_now = (Rf @ (REST[f"foot.{side}"][1] - REST[f"foot.{side}"][0])).normalized()
    x_now = (Rf @ Vector((1, 0, 0)))
    x_now = (x_now - f_now * x_now.dot(f_now)).normalized()
    x_want = (foot_x - d * foot_x.dot(d)).normalized()
    B = Matrix((f_now, x_now, f_now.cross(x_now))).transposed()
    D = Matrix((d, x_want, d.cross(x_want))).transposed()
    rotate_world(ft, (D @ B.transposed()).to_quaternion(), ft.head.copy())


def toes_flat(side, k=1.0):
    """Tærne bøyes opp så de ligger flatt mot gulvet (når hælen er løftet). [k] < 1 bøyer dem bare delvis."""
    for pb in PB:
        if pb.name.startswith("toe") and pb.name.endswith("-1." + side):
            L = (REST[pb.name][1] - REST[pb.name][0]).length
            d = Vector((0, -1, 0))
            aim(pb, pb.tail.copy(), pb.tail.lerp(pb.head + d * L, k))


# ======================================================================== HENDER OG GREP
FINGER_R = 0.011


def palm_rest(side, sx):
    a = REST[f"finger2-1.{side}"][0] - REST[f"wrist.{side}"][0]
    b = REST[f"finger5-1.{side}"][0] - REST[f"finger2-1.{side}"][0]
    n = a.cross(b).normalized()
    return -n if n.x * sx > 0 else n


def hand_R(side):
    w = PB[f"wrist.{side}"]
    return w.matrix.to_3x3() @ arm_data.bones[f"wrist.{side}"].matrix_local.to_3x3().inverted()


def orient_hand(side, sx, f_want, n_want):
    """Snur hånda så fingrene peker [f_want] og håndflata vender [n_want]."""
    w = PB[f"wrist.{side}"]
    R = hand_R(side)
    f_now = (R @ (REST[f"finger3-1.{side}"][0] - REST[f"wrist.{side}"][0])).normalized()
    n_now = (R @ palm_rest(side, sx)).normalized()
    f_want = f_want.normalized()
    n_want = (n_want - f_want * n_want.dot(f_want)).normalized()
    n_now = (n_now - f_now * n_now.dot(f_now)).normalized()
    B = Matrix((f_now, n_now, f_now.cross(n_now))).transposed()
    D = Matrix((f_want, n_want, f_want.cross(n_want))).transposed()
    rotate_world(w, (D @ B.transposed()).to_quaternion(), w.head.copy())


def palm_center(side):
    w, f3 = PB[f"wrist.{side}"].head, PB[f"finger3-1.{side}"].head
    return w + (f3 - w) * 0.55


def grip(side, sx, c, r, n, f, elbow_hint, girdle=1.0, twist=None, lift=None):
    """Hånda rundt et håndtak/hode med senter [c] og radius [r]: håndflata vender [n] (mot håndtaket),
    fingrene peker [f] før de bøyes rundt. [girdle]: hvor mye skulderbladet følger med (mindre når overkroppen
    ligger eller er bøyd, for da er armen ikke løftet over skulderen selv om den peker opp).
    [twist]: rotasjon av overarmen om sin egen akse i grader (standard: litt utover når armen løftes).
    [lift]: retningen skulderbladet følger (standard: overarmens, som stopper brått når armen blir strakt)."""
    n, f = n.normalized(), f.normalized()
    sh = PB[f"upperarm01.{side}"].head.copy()
    hand_len = (REST[f"finger3-1.{side}"][0] - REST[f"wrist.{side}"][0]).length
    palm = c - n * (r + 0.016)
    wrist = palm - f * hand_len * 0.55
    el_r = REST[f"lowerarm01.{side}"][0]
    l1 = (el_r - REST[f"upperarm01.{side}"][0]).length
    l2 = (REST[f"wrist.{side}"][0] - el_r).length
    elbow = two_bone(sh, wrist, l1, l2, elbow_hint)
    # Skulderbladet og kragebeinet følger med når armen løftes (ca. 1/3 av bevegelsen), ellers knekker
    # skulderen ned. Bare den delen av løftet som går over ca. 30 grader fra kroppen.
    sp = PB[f"shoulder01.{side}"]
    d_now = (PB[f"lowerarm01.{side}"].head - PB[f"upperarm01.{side}"].head).normalized()
    d_want = (lift or elbow - sh).normalized()
    raise_deg = math.degrees(math.acos(max(-1, min(1, d_want.dot(Vector((0, 0, -1)))))))
    k = ramp(raise_deg, 30, 90) * girdle
    if k > 0:
        q = d_now.rotation_difference(d_want)
        for bone, share in GIRDLE:
            b = PB[f"{bone}.{side}"]
            rotate_world(b, Quaternion().slerp(q, share * k), b.head.copy())
        sh = PB[f"upperarm01.{side}"].head.copy()
        elbow = two_bone(sh, wrist, l1, l2, elbow_hint)
    aim(PB[f"upperarm01.{side}"], PB[f"lowerarm01.{side}"].head.copy(), elbow)
    turn = TWIST * k if twist is None else twist
    if turn:
        rot(PB[f"upperarm01.{side}"], (elbow - sh).normalized(), turn * sx, sh)
    aim(PB[f"lowerarm01.{side}"], PB[f"wrist.{side}"].head.copy(), wrist)
    orient_hand(side, sx, f, n)
    return palm_center(side) + n * (r + 0.016)   # der håndtaket faktisk havner


# Overarmen roteres litt utover når den løftes høyt (som i virkeligheten), så deltamuskelen legger seg over skulderen.
TWIST = float(os.environ.get("TWIST", 20))
# Hvor mye av armløftet kragebeinet og skulderen tar (resten tar overarmen). Kan prøves med SKULDERBLAD=...
GIRDLE = [(b, float(k)) for b, k in (x.split(":") for x in os.environ.get("SKULDERBLAD", "clavicle:0.15,shoulder01:0.35").split(","))]


def inside(p, shapes):
    for c, a, r, h in shapes:
        d = p - c
        t = d.dot(a)
        if abs(t) < h + FINGER_R and (d - a * t).length < r + FINGER_R:
            return True
    return False


def near_palm(side, tip, f):
    a, b = PB[f"wrist.{side}"].head, PB[f"finger{f}-1.{side}"].head
    ab = b - a
    t = max(0.0, min(1.0, (tip - a).dot(ab) / ab.length_squared))
    return (tip - a - ab * t).length < 0.030


def wrap_thumb(side, c, a, r):
    """Tommelen rundt håndtaket (senter [c], akse [a], radius [r]) motsatt vei av fingrene, med tuppen over pekefingeren."""
    chain = [PB[f"finger1-{k}.{side}"] for k in (1, 2, 3)]
    R = hand_R(side)
    n = (R @ palm_rest(side, 1 if side == "L" else -1))
    n = (n - a * n.dot(a)).normalized()
    f = R @ (REST[f"finger3-1.{side}"][0] - REST[f"wrist.{side}"][0])
    f = (f - a * f.dot(a) - n * f.dot(n)).normalized()
    index, little = PB[f"finger2-1.{side}"].head, PB[f"finger5-1.{side}"].head
    m = a if (index - little).dot(a) > 0 else -a          # langs håndtaket, mot tommelsiden
    o = c + m * (index - c).dot(m)

    def path(t):
        # t = 0 ved håndflata, 1 på motsatt side av håndtaket. Tuppen ligger utenpå pekefingeren.
        v = math.pi * t
        over = ramp(t, 0.55, 1.0)
        return o + m * (THUMB[0] - THUMB[1] * over) + (-n * math.cos(v) - f * math.sin(v)) * (r + 0.014 + THUMB[2] * over)

    t = 0.0
    for pb in chain:
        L = (REST[pb.name][1] - REST[pb.name][0]).length
        h = pb.head.copy()
        # Første punkt på banen (videre framover) som ligger en leddlengde unna.
        best = min((abs((path(u) - h).length - L), u) for u in [t + (1.35 - t) * i / 60 for i in range(3, 61)])
        t = best[1]
        aim(pb, pb.tail.copy(), path(t))


THUMB = [0.022, 0.012, 0.016]   # tommelen: avstand til pekefingeren, hvor mye tuppen går inn over den, og ut fra håndtaket


def grasp(used, sides="LR"):
    """Bøyer fingrene ett lite steg om gangen til de ligger an mot utstyret (ikke gjennom)."""
    shapes = [x for g in used for x in g.shapes()]
    for side, sx in (("L", 1), ("R", -1)):
        if side not in sides:
            continue
        R = hand_R(side)
        palm = palm_rest(side, sx)
        handles = [g.handle() for g in used if g.handle() and THUMB]
        if handles:
            wrap_thumb(side, *min(handles, key=lambda h: (palm_center(side) - h[0]).cross(h[1]).length + (palm_center(side) - h[0]).length * 0.1))
        for f, limit in ((2, 100), (3, 100), (4, 100), (5, 100)) + (() if handles else ((1, 85),)):
            chain = [PB[f"finger{f}-{k}.{side}"] for k in (1, 2, 3)]
            for i, pb in enumerate(chain):
                d = (REST[pb.name][1] - REST[pb.name][0]).normalized()
                q = Matrix.Rotation(math.radians(5), 4, (R @ d.cross(palm)).normalized()).to_quaternion()
                def hits():
                    pts = []
                    for k in chain[i:]:
                        pts += [k.tail.copy(), (k.head + k.tail) / 2]
                    # Fingertuppen stopper også mot egen håndflate, ellers går den tvers gjennom hånda når det ikke er
                    # noe håndtak i veien.
                    return any(inside(p, shapes) for p in pts) or (f > 1 and near_palm(side, chain[-1].tail, f))

                # Starter fingeren delvis inni håndtaket, bøyes den videre til den er ute igjen og ligger an.
                was_inside = hits()
                bent = 0
                while bent < limit:
                    before = pb.matrix.copy()
                    rotate_world(pb, q, pb.head.copy())
                    now = hits()
                    if now and not was_inside:
                        pb.matrix = before
                        upd()
                        break
                    was_inside = was_inside and now
                    bent += 5


# ======================================================================== UTSTYR
def mat(name, rgb, rough=0.5, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m, b


satin, _ = mat("matt_staal", (0.32, 0.32, 0.34), 0.45, 0.5)
steel, _ = mat("staal", (0.10, 0.10, 0.11), 0.42, 0.3)
vinyl, _ = mat("skai", (0.045, 0.045, 0.052), 0.42, 0.0)
iron, _ = mat("stoepejern", (0.085, 0.087, 0.098), 0.42, 0.0)   # lysere enn gummien: kettlebellen er ofte i skyggen
rubber, _ = mat("gummi", (0.03, 0.03, 0.035), 0.6, 0.0)
elastic, _ = mat("strikk", (0.02, 0.17, 0.24), 0.45, 0.0)      # blågrønn, så den skiller seg fra musklene
webbing, _ = mat("stropp", (0.30, 0.30, 0.32), 0.6, 0.0)
wood, _ = mat("kasse", (0.075, 0.075, 0.082), 0.55, 0.0)
top, tb = mat("bordplate", (0.05, 0.05, 0.056), 0.8, 0.0)
tb.inputs["Specular IOR Level"].default_value = 0.2       # ellers blir den hvit av kantlyset
cloth, _ = mat("haandkle", (0.22, 0.23, 0.25), 0.9, 0.0)
chrome, _ = mat("krom", (0.75, 0.75, 0.78), 0.18, 1.0)
HEAD_R, HEAD_H, HANDLE_R, HANDLE_L = 0.06, 0.1, 0.017, 0.155
DB_OFF = HANDLE_L / 2 + HEAD_H / 2


def smooth(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_auto_smooth(angle=math.radians(35))


GEAR = []   # alt utstyr. Skjules før hver stilling, og vises når øvelsen plasserer det.


class Gear:
    """Utstyr med deler under ett tomt objekt. [place] setter senteret og retningen til den lokale z-aksen."""
    def __init__(self, name, parts):
        self.root = bpy.data.objects.new(name, None)
        self.root.rotation_mode = "QUATERNION"
        bpy.context.scene.collection.objects.link(self.root)
        self.parts = parts
        for p in parts:
            p.parent = self.root
        GEAR.append(self)
        self.show(False)

    def show(self, on):
        for p in self.parts:
            p.hide_render = not on

    def place(self, center, axis=None):
        self.c, self.a = center.copy(), (axis or Vector((0, 0, 1))).normalized()
        self.root.location = center
        self.root.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(self.a)
        self.show(True)

    def shapes(self):
        """Det fingrene kan ligge an mot: sylindre (senter, akse, radius, halv lengde)."""
        return []

    def handle(self):
        """Håndtaket tommelen går rundt: (senter, akse, radius)."""
        if not self.shapes():
            return None
        c, a, r, _ = self.shapes()[0]
        return c, a, r

    def solids(self):
        """Alt som ikke skal gå inn i kroppen (til SJEKK)."""
        return self.shapes()


def lathe(profile, m, seg=72):
    """Rund del fra en profil [(radius, z), ...] dreid om z-aksen."""
    vs, fs, n = [], [], len(profile)
    for i in range(seg):
        a = 2 * math.pi * i / seg
        vs += [(r * math.cos(a), r * math.sin(a), z) for r, z in profile]
    for i in range(seg):
        j = (i + 1) % seg
        fs += [(i * n + k, j * n + k, j * n + (k + 1) % n, i * n + (k + 1) % n) for k in range(n)]
    me = bpy.data.meshes.new("dreid")
    me.from_pydata(vs, [], fs)
    me.materials.append(m)
    me.update()
    o = bpy.data.objects.new("dreid", me)
    bpy.context.scene.collection.objects.link(o)
    smooth(o)
    return o


def box(size, loc, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new("kant", "BEVEL"); b.width = bevel; b.segments = 4
    o.data.materials.append(m)
    smooth(o)
    return o


BAR_R, PLATE_R, PLATE_X = 0.017, 0.24, 0.62


class Barbell(Gear):
    """Kort stang (1,6 m) med én skive på hver side. Aksen er lokal z."""
    def __init__(self, name, plate_r=PLATE_R):
        self.r = plate_r
        bpy.ops.mesh.primitive_cylinder_add(radius=BAR_R, depth=1.5, vertices=48)
        bar = bpy.context.object
        bar.data.materials.append(chrome); smooth(bar)
        parts = [bar]
        R, t = plate_r, 0.027
        for sg in (1, -1):
            # Skiva: tykk kant, tynnere midt på og et nav innerst.
            pr = [(BAR_R + .004, -t), (.045, -t), (.05, -t + .012), (R * .72, -t + .012), (R * .76, -t), (R - .006, -t), (R, -t + .006),
                  (R, t - .006), (R - .006, t), (R * .76, t), (R * .72, t - .012), (.05, t - .012), (.045, t), (BAR_R + .004, t)]
            p = lathe(pr, rubber); p.location.z = sg * PLATE_X
            # Hylsa utenfor, låsen og kraven innenfor skiva.
            h = lathe([(.0, -.075), (.026, -.075), (.028, -.072), (.028, .072), (.026, .075), (.0, .075)], satin)
            h.location.z = sg * (PLATE_X + t + .078)
            k = lathe([(.012, -.008), (.036, -.008), (.036, .008), (.012, .008)], chrome); k.location.z = sg * (PLATE_X - t - .009)
            l = lathe([(.012, -.014), (.043, -.014), (.045, -.012), (.045, .012), (.043, .014), (.012, .014)], steel)
            l.location.z = sg * (PLATE_X + t + .016)
            parts += [p, h, k, l]
        super().__init__(name, parts)

    def shapes(self):
        return [(self.c, self.a, BAR_R, 0.6)]

    def solids(self):
        return self.shapes() + [(self.c + self.a * PLATE_X * sg, self.a, self.r, 0.027) for sg in (1, -1)]


class PullUpBar(Gear):
    """Tverrligger: en bar stang med avrundede ender. Aksen er lokal z."""
    def __init__(self, name, length=1.16):
        self.h = length / 2
        h, q = self.h, BAR_R
        parts = [lathe([(0, -h), (q * .7, -h), (q, -h + .006), (q, h - .006), (q * .7, h), (0, h)], steel)]
        for sg in (1, -1):
            g = lathe([(q, -.03), (q + .007, -.028), (q + .007, .028), (q, .03)], rubber)
            g.location.z = sg * (h - .05)
            parts.append(g)
        super().__init__(name, parts)

    def shapes(self):
        return [(self.c, self.a, BAR_R, self.h)]


class Bench(Gear):
    """Flat benk på langs av y-aksen (eller på tvers), med senteret på gulvet."""
    TOP, W, L = 0.47, 0.29, 1.2

    def __init__(self, name):
        t, w, l = self.TOP, self.W, self.L
        parts = [box((w, l, .075), (0, 0, t - .0375), vinyl, .02), box((.06, l * .82, .05), (0, 0, t - .1), steel, .006)]
        for sg in (1, -1):
            parts += [box((.06, .05, t - .12), (0, sg * l * .36, (t - .12) / 2), steel, .006),
                      box((w * 1.35, .06, .045), (0, sg * l * .36, .0225), steel, .008)]
        super().__init__(name, parts)

    def place(self, x, y, length=1.2, across=False):
        super().place(Vector((x, y, FEET_Z)))
        self.root.scale = (1, length / self.L, 1)
        self.length, self.across = length, across
        if across:
            self.root.rotation_quaternion = Quaternion((0, 0, 1), math.pi / 2)

    def depth(self, p):
        """Hvor dypt punktet er inne i puta (negativt = utenfor, eller benken er ikke i bruk)."""
        if self.parts[0].hide_render:
            return -1.0
        q = p - self.c
        x, y = (q.y, q.x) if self.across else (q.x, q.y)
        return min(self.W / 2 - abs(x), self.length / 2 - abs(y), self.TOP - q.z, q.z - self.TOP + 0.075)


class Block(Gear):
    """Kasse, trinn, vegg eller håndkle: en boks med bunnen på gulvet. Størrelsen settes når den plasseres."""
    def __init__(self, name, m, bevel=0.012):
        super().__init__(name, [box((1, 1, 1), (0, 0, 0.5), m)])
        b = self.parts[0].modifiers.new("kant", "BEVEL")
        b.width, b.segments = bevel, 3
        self.parts[0].location = (0, 0, 0)
        self.co = [v.co + Vector((0, 0, 0.5)) for v in self.parts[0].data.vertices]

    def place(self, x, y, size, z=0.0):
        super().place(Vector((x, y, FEET_Z + z)))
        self.size = Vector(size)
        # Selve formen skaleres (ikke objektet), så kantene blir like avrundet uansett størrelse.
        for v, co in zip(self.parts[0].data.vertices, self.co):
            v.co = (co.x * size[0], co.y * size[1], co.z * size[2])
        self.parts[0].data.update()

    def depth(self, p):
        if self.parts[0].hide_render:
            return -1.0
        q, h = p - self.c, self.size
        return min(h.x / 2 - abs(q.x), h.y / 2 - abs(q.y), h.z - q.z, q.z)


class Table(Gear):
    """Bord med tynne bein. [place] setter midten på kanten figuren holder i; bordet ligger videre mot -y."""
    TOP, W, D, T = 0.76, 1.30, 0.75, 0.036

    def __init__(self, name):
        parts = [box((self.W, self.D, self.T), (0, -self.D / 2, self.TOP - self.T / 2), top, .008)]
        for x in (-1, 1):
            for y in (0.09, self.D - 0.05):
                parts.append(box((.035, .035, self.TOP - self.T), (x * (self.W / 2 - .05), -y, (self.TOP - self.T) / 2), steel, .004))
        super().__init__(name, parts)

    def place(self, y):
        super().place(Vector((0, y, FEET_Z)))

    def shapes(self):
        # Kanten fingrene legger seg over.
        return [(self.c + Vector((0, -self.T / 2, self.TOP - self.T / 2)), X, self.T / 2, self.W / 2)]

    def solids(self):
        return []

    def depth(self, p):
        if self.parts[0].hide_render:
            return -1.0
        q = p - self.c
        return min(self.W / 2 - abs(q.x), -q.y, q.y + self.D, self.TOP - q.z, q.z - self.TOP + self.T)


class Handle(Gear):
    """Håndtak til strikk, slynger og hoppetau. Aksen er lokal z."""
    R = 0.016

    def __init__(self, name):
        q = self.R
        self.grip = lathe([(0, -.5), (q * .8, -.5), (q, -.47), (q, .47), (q * .8, .5), (0, .5)], rubber)
        caps = [lathe([(0, -.006), (q + .004, -.006), (q + .004, .006), (0, .006)], satin) for _ in range(2)]
        super().__init__(name, [self.grip] + caps)

    def place(self, center, axis, length=0.125):
        super().place(center, axis)
        self.h = length / 2
        self.grip.scale.z = length
        for c, sg in zip(self.parts[1:], (1, -1)):
            c.location.z = sg * self.h

    def shapes(self):
        return [(self.c, self.a, self.R, self.h)]


class Cord(Gear):
    """Strikk, stropp eller tau: en myk slange gjennom punkter. Settes på nytt for hver stilling."""
    def __init__(self, name, r, m):
        self.cu = bpy.data.curves.new(name, "CURVE")
        self.cu.dimensions, self.cu.bevel_depth, self.cu.bevel_resolution, self.cu.use_fill_caps = "3D", r, 5, True
        self.cu.materials.append(m)
        o = bpy.data.objects.new(name, self.cu)
        bpy.context.scene.collection.objects.link(o)
        super().__init__(name, [o])

    def place(self, *paths):
        """[paths]: lister med punkter, eller (tykkelse, liste)."""
        self.root.location = (0, 0, 0)
        self.paths = [p[1] if isinstance(p, tuple) else p for p in paths]
        self.cu.splines.clear()
        for path in paths:
            k, pts = path if isinstance(path, tuple) else (1.0, path)
            sp = self.cu.splines.new("POLY")
            sp.points.add(len(pts) - 1)
            for q, p in zip(sp.points, pts):
                q.co, q.radius = (*p, 1), k
            sp.use_smooth = True
        self.show(True)

    def handle(self):
        return None


class Post(Gear):
    """Stolpe til å feste strikken i."""
    def __init__(self, name):
        parts = [lathe([(0, 0), (.021, 0), (.021, 1.75), (.017, 1.757), (0, 1.757)], satin),
                 lathe([(0, 0), (.13, 0), (.135, .004), (.135, .012), (.13, .016), (0, .016)], steel)]
        self.ring = lathe([(.0215, -.012), (.03, -.012), (.03, .012), (.0215, .012)], steel)
        super().__init__(name, parts + [self.ring])

    def place(self, x, y, h):
        """[h]: høyden strikken er festet i. Gir festepunktet."""
        super().place(Vector((x, y, FEET_Z)))
        self.ring.location.z = h
        return Vector((x, y, FEET_Z + h))

    def shapes(self):
        return []


class Kettlebell(Gear):
    """Kettlebell med senteret midt på håndtaket (langs x) og kula nedover lokal -z."""
    R, DROP, HALF = 0.1, 0.165, 0.1

    def __init__(self, name):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=self.R, segments=64, ring_count=32, location=(0, 0, -self.DROP))
        ball = bpy.context.object
        for v in ball.data.vertices:
            v.co.z = max(v.co.z, -self.R * .88)   # flat bunn
        ball.data.materials.append(iron); smooth(ball)
        cu = bpy.data.curves.new("haandtak", "CURVE")
        cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = "3D", HANDLE_R, 8, 16
        sp = cu.splines.new("BEZIER")
        h = self.HALF
        pts = [((-.062, 0, -.105), (.01, 0, -.03)), ((-h - .02, 0, -.032), (0, 0, .018)), ((-h + .008, 0, 0), (.018, 0, 0)),
               ((h - .008, 0, 0), (.018, 0, 0)), ((h + .02, 0, -.032), (0, 0, -.018)), ((.062, 0, -.105), (-.01, 0, -.03))]
        sp.bezier_points.add(len(pts) - 1)
        for bp, (co, d) in zip(sp.bezier_points, pts):
            bp.co = co
            # Den første har retningen bakover langs håndtaket.
            v = Vector(d) if co != pts[0][0] else -Vector(d)
            bp.handle_left, bp.handle_right = Vector(co) - v, Vector(co) + v
        ho = bpy.data.objects.new("haandtak", cu)
        bpy.context.scene.collection.objects.link(ho)
        cu.materials.append(iron)
        super().__init__(name, [ball, ho])

    def place(self, center, axis, along=Vector((1, 0, 0))):
        """[axis]: fra kula mot håndtaket. [along]: retningen håndtaket ligger i."""
        super().place(center, axis)
        z = self.a
        self.x = (along - z * along.dot(z)).normalized()
        self.root.rotation_quaternion = Matrix((self.x, z.cross(self.x), z)).transposed().to_quaternion()

    def shapes(self):
        d = -self.a
        return [(self.c, self.x, HANDLE_R, self.HALF + .02), (self.c + d * self.DROP, d, self.R * .95, self.R * .7)]


class Dumbbell(Gear):
    """Manual med sekskantede gummihoder og blankt håndtak. Plasseres med senter (midt på håndtaket) og akse."""
    def __init__(self, name):
        bpy.ops.mesh.primitive_cylinder_add(radius=HANDLE_R, depth=HANDLE_L + 0.02)
        h = bpy.context.object
        h.data.materials.append(chrome)
        parts = [h]
        for z in (DB_OFF, -DB_OFF):
            bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=HEAD_R, depth=HEAD_H, location=(0, 0, z))
            p = bpy.context.object
            bev = p.modifiers.new("kant", "BEVEL"); bev.width = 0.008; bev.segments = 3
            p.data.materials.append(rubber)
            parts.append(p)
        for p in parts:
            bpy.ops.object.select_all(action="DESELECT")
            p.select_set(True)
            bpy.context.view_layer.objects.active = p
            bpy.ops.object.shade_smooth()
        super().__init__(name, parts)

    def shapes(self):
        a = self.a
        return [(self.c, a, HANDLE_R, HANDLE_L / 2 + 0.01),
                (self.c + a * DB_OFF, a, HEAD_R * 0.93, HEAD_H / 2),
                (self.c - a * DB_OFF, a, HEAD_R * 0.93, HEAD_H / 2)]


# ======================================================================== ØVELSENE
BODY_N = 13380   # de første punktene i base.obj er selve kroppen (resten er hjelpegeometri)
FEET_Z = min(v.z for v in V[:BODY_N])
TOP_Z = max(v.z for v in V[:BODY_N])
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
SIDES = (("L", 1), ("R", -1))


def arm_lengths(side):
    el = REST[f"lowerarm01.{side}"][0]
    l1 = (el - REST[f"upperarm01.{side}"][0]).length
    l2 = (REST[f"wrist.{side}"][0] - el).length
    hand = (REST[f"finger3-1.{side}"][0] - REST[f"wrist.{side}"][0]).length
    return l1, l2, hand


def ankle_rest(side):
    return REST[f"foot.{side}"][0].copy()


def ex_goblet_squat(s):
    e = s * s * (3 - 2 * s)
    move_root(Vector((0, 0.17 * e, -0.40 * e)))
    lean(38 * e, head=0.8)   # ser rett fram også nede
    for side, sx in SIDES:
        leg(side, ankle_rest(side), Vector((0.24 * sx * e, -1, 0)))
    # Goblet: manualen loddrett foran brystet, hendene rundt sidene på det øverste hodet, fingrene over toppen.
    neck = PB["neck01"].head.copy()
    fb = (PB["spine01"].tail - PB["spine01"].head).cross(X).normalized()
    if fb.y > 0:
        fb = -fb
    head_c = neck + fb * 0.24 + Vector((0, 0, -0.055))
    got = []
    for side, sx in SIDES:
        got.append(grip(side, sx, head_c + Vector((0, 0, -0.01)), HEAD_R * 0.93,
                        Vector((-sx, -0.05, 0.25)), Vector((-0.2 * sx, -0.1, 1)), Vector((0.5 * sx, 0.1, -1))))
    mid = (got[0] + got[1]) / 2
    DB[0].place(mid + Vector((0, 0, 0.012)) - Z * DB_OFF, Z)
    THUMB.clear()   # hendene er rundt hodet på manualen, ikke rundt håndtaket
    return [DB[0]]


def ex_db_shoulder_press(s):
    e = s * s * (3 - 2 * s)
    used = []
    for (side, sx), db in zip(SIDES, DB):
        sh = PB[f"upperarm01.{side}"].head.copy()
        l1, l2, hand = arm_lengths(side)
        # Start: albuene ut til siden i omtrent skulderhøyde, underarmene loddrett, manualene ved hodet.
        elbow0 = sh + Vector((0.24 * sx, -0.07, -0.05))
        low = elbow0 + Vector((-0.015 * sx, 0, l2 + hand * 0.55))
        # Topp: strake armer, manualene nesten inntil hverandre over hodet. Målet ligger litt over det armen
        # rekker fra hvilestillingen, siden skulderen løftes med skulderbladet. Akkurat nok til at armen er (nesten)
        # strak helt på toppen; for høyt mål gjør at armen strekkes for tidlig og står stille resten av løftet.
        high = Vector((0.2 * sx, sh.y - 0.04, sh.z + (l1 + l2 + hand * 0.5) * 1.22))
        c = low.lerp(high, e)
        at = grip(side, sx, c, HANDLE_R, Vector((0, -1, 0.1)), Vector((0, -0.1, 1)), Vector((sx, 0.2, -0.25)))
        db.place(at, X)
        used.append(db)
    return used


def ex_db_curl(s):
    e = s * s * (3 - 2 * s)
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        # Albuen står stille inntil siden av kroppen, akkurat en overarmslengde fra skulderen (ellers velger
        # leddberegningen et annet punkt, og albuen skyter ut til siden når vekten er oppe).
        elbow = sh + Vector((0.28 * sx, 0.0, -1.0)).normalized() * l1
        th = math.radians(8 + 132 * e)            # underarmen fra nesten rett ned til opp mot skulderen
        d = Vector((0.03 * sx, -math.sin(th), -math.cos(th))).normalized()
        n = Vector((0, -math.cos(th), math.sin(th)))   # håndflata fram nede, opp mot ansiktet øverst
        c = elbow + d * (l2 + hand * 0.55) + n * (HANDLE_R + 0.016)
        at = grip(side, sx, c, HANDLE_R, n, d, elbow - sh)
        db.place(at, X)
        used.append(db)
    return used


def ex_rdl_db(s):
    e = s * s * (3 - 2 * s)
    move_root(Vector((0, 0.16 * e, -0.07 * e)))
    # Hoftebøy: rett (litt spent) rygg, bøyningen kommer fra hofta. Hodet følger ryggen og ser litt fram.
    lean(72 * e, spread=(1.04, -0.04, 0.0), head=0.35)
    for side, sx in SIDES:
        leg(side, ankle_rest(side), Vector((0, -1, 0)))
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        # Armene henger rett ned fra skuldrene, manualene tett langs beina.
        c = sh + Vector((0.02 * sx, -0.02 - 0.08 * (1 - e), -(l1 + l2 + hand * 0.5) * 0.96))
        at = grip(side, sx, c, HANDLE_R, Vector((0, 1, 0)), Vector((0, 0, -1)), Vector((sx, 0.4, 0)))
        db.place(at, X)
        used.append(db)
    return used


def lunge_back(s):
    # Utfall bakover: venstre fot står, høyre tar et langt steg bak (løftes og settes ned på fotballen), og så
    # senkes kneet nesten ned i gulvet (frambeinet bøyes alt mens foten går bakover). Animasjonen går fram og
    # tilbake, så retur er motsatt.
    step = ramp(s, 0.0, 0.45)
    step = step * step * (3 - 2 * step)
    down = ramp(s, 0.05, 0.8)   # starter mens foten går bakover, ellers rekker ikke bakbeinet ned
    down = down * down * (3 - 2 * down)
    move_root(Vector((0, 0.06 * step + 0.14 * down, -0.36 * down)))
    lean(6 * down)
    leg("L", ankle_rest("L") + Vector((0, -0.04 * down, 0)), Vector((0, -1, 0)))
    ar = ankle_rest("R")
    # Bakfoten løftes i en bue mens den går bakover, og lander med hælen oppe.
    lift = 0.08 * math.sin(math.pi * step)
    back_ankle = ar + Vector((0, 0.72 * step, 0.05 * step + lift))
    rest_dir = (REST["foot.R"][1] - REST["foot.R"][0]).normalized()
    steep = Vector((0, -0.42, -0.9)).normalized()
    for _ in range(3):
        leg("R", back_ankle, Vector((0, -1, -0.3)), foot_dir=rest_dir.lerp(steep, step))
        # Fotballen skal hvile på gulvet, ikke gå ned i det: løft ankelen så mye tærne er for lave.
        low = max(REST[f"toe{t}-1.R"][0].z - PB[f"toe{t}-1.R"].head.z for t in range(1, 6)) - 0.007
        if low <= 0.0005:
            break
        back_ankle = back_ankle + Z * low
    toes_flat("R", step)


def ex_db_lunge(s):
    lunge_back(s)
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        c = sh + Vector((0.1 * sx, 0.0, -(l1 + l2 + hand * 0.5) * 0.96))
        at = grip(side, sx, c, HANDLE_R, Vector((-sx, 0, 0)), Vector((0, 0, -1)), Vector((0, 1, 0)))
        db.place(at, Y)
        used.append(db)
    return used


def ex_db_lateral_raise(s):
    e = s * s * (3 - 2 * s)
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        a = math.radians(12 + 76 * e)
        d = Vector((sx * math.sin(a), -0.08, -math.cos(a))).normalized()
        reach = (l1 + l2 + hand * 0.5) * 0.95
        n = Vector((-sx * math.cos(a), 0, -math.sin(a)))   # håndflata inn mot låret nede, ned mot gulvet oppe
        c = sh + d * reach
        at = grip(side, sx, c, HANDLE_R, n, d, Vector((0, 0.6, 0.4)))
        db.place(at, Y)
        used.append(db)
    return used


def body_frame(bone):
    """Omregning fra hvilestilling til nå for punkter (4x4) som følger [bone]."""
    return PB[bone].matrix @ arm_data.bones[bone].matrix_local.inverted()


def bench_pose(top_y=0.53):
    """Ligger på ryggen på benken: hodet mot +y, føttene i gulvet på hver side. Gir høyden på benken."""
    top = FEET_Z + Bench.TOP
    rot(PB["root"], X, -90, Vector((0, 0, 0)))
    move_root(Vector((0, top_y - TOP_Z, top + 0.096)))
    rot(PB["neck01"], X, -10)              # hodet hviler på benken
    hip = PB["upperleg01.L"].head.copy()
    for side, sx in SIDES:
        leg(side, Vector((0.3 * sx, hip.y - 0.36, ankle_rest(side).z)), Vector((0.35 * sx, -1, 0.6)),
            foot_dir=Vector((0.25 * sx, -0.86, -0.42)))
    BENCH.place(0, (hip.y - 0.1 + top_y + 0.06) / 2, top_y + 0.06 - hip.y + 0.1)
    return top


def chest_front(z, off):
    """Punktet midt på kroppens forside i høyden [z] i hvilestilling, [off] utenfor huden, der det er nå."""
    y = min(v.y for v in V[:BODY_N] if abs(v.z - z) < 0.012 and abs(v.x) < 0.06)
    return body_frame("spine01" if z > 0.55 else "spine03") @ Vector((0, y - off, z))


def ex_bb_bench(s):
    # Starter med strake armer; ytterstillingen er stanga nede ved brystet.
    e = s * s * (3 - 2 * s)
    bench_pose()
    sh = PB["upperarm01.L"].head.copy()
    l1, l2, hand = arm_lengths("L")
    w = 0.37
    reach = (l1 + l2 + hand * 0.5) * 0.985
    top = Vector((0, sh.y - 0.02, sh.z + math.sqrt(reach ** 2 - (w - 0.2) ** 2)))
    low = chest_front(0.60, BAR_R + 0.012)
    c = top.lerp(low, e)
    c.y += 0.03 * math.sin(math.pi * e)    # svak bue mot hodet
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, c + X * w * sx, BAR_R, Vector((0, -1, 0.25)), Vector((0, -0.25, 1)),
                       Vector((0.8 * sx, -0.55, -0.6)), girdle=0.3))
    BAR_S.place((at[0] + at[1]) / 2, X)
    return [BAR_S]


def ex_db_bench(s):
    e = s * s * (3 - 2 * s)
    bench_pose()
    used = []
    for (side, sx), db in zip(SIDES, DB):
        sh = PB[f"upperarm01.{side}"].head.copy()
        l1, l2, hand = arm_lengths(side)
        top = Vector((0.19 * sx, sh.y - 0.02, sh.z + (l1 + l2 + hand * 0.5) * 0.985))
        # Nede: albuene litt under benken, underarmene loddrett, manualene på siden av brystet.
        low = Vector((0.43 * sx, sh.y - 0.12, chest_front(0.62, 0).z - 0.0))
        c = top.lerp(low, e)
        c.x += 0.05 * sx * math.sin(math.pi * e)
        at = grip(side, sx, c, HANDLE_R, Vector((0, -1, 0.2)), Vector((0, -0.2, 1)),
                  Vector((0.8 * sx, -0.5, -0.6)), girdle=0.3)
        db.place(at, X)
        used.append(db)
    return used


def ex_bb_row(s):
    e = s * s * (3 - 2 * s)
    # Overkroppen står stille, bare armene jobber.
    move_root(Vector((0, 0.19, -0.075)))
    lean(62 - 3 * e, spread=(1.04, -0.04, 0.0), head=0.4)
    for side, sx in SIDES:
        leg(side, ankle_rest(side), Vector((0, -1, 0)))
    l1, l2, hand = arm_lengths("L")
    sh = PB["upperarm01.L"].head.copy()
    w = 0.33
    low = Vector((0, sh.y + 0.02, sh.z - math.sqrt(((l1 + l2 + hand * 0.5) * 0.985) ** 2 - (w - 0.2) ** 2)))
    top = chest_front(0.375, BAR_R + 0.016)   # mot navlen
    c = low.lerp(top, e)
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, c + X * w * sx, BAR_R, Vector((0, 1, -0.25 * e)), Vector((0, -0.25 * e, -1)),
                       Vector((0.45 * sx, 0.7, 0.8)), girdle=0.25 * e))
    BAR_S.place((at[0] + at[1]) / 2, X)
    return [BAR_S]


def support_hand(side, sx, wrist, hint):
    """Hånda flatt på et underlag, fingrene framover."""
    a = PB[f"upperarm01.{side}"]
    l1, l2, _ = arm_lengths(side)
    elbow = two_bone(a.head.copy(), wrist, l1, l2, hint)
    aim(a, PB[f"lowerarm01.{side}"].head.copy(), elbow)
    aim(PB[f"lowerarm01.{side}"], PB[f"wrist.{side}"].head.copy(), wrist)
    orient_hand(side, sx, Vector((0, -1, -0.12)), Vector((0, -0.12, -1)))


def ex_db_row(s):
    # Høyre kne og høyre hånd på benken, venstre fot i gulvet. Venstre arm ror.
    e = s * s * (3 - 2 * s)
    top = FEET_Z + Bench.TOP
    move_root(Vector((0, 0.24, -0.045)))
    lean(80, spread=(1.04, -0.04, 0.0), head=0.35)
    hip = PB["upperleg01.R"].head.copy()
    knee_y = hip.y - 0.03
    leg("R", Vector((-0.15, knee_y + 0.475, top + 0.055)), Vector((0, -0.6, -1)), foot_dir=Vector((0, 0.93, -0.36)))
    leg("L", ankle_rest("L") + Vector((0.03, 0.12, 0)), Vector((0.1, -1, 0)))
    sh = PB["upperarm01.R"].head.copy()
    support_hand("R", -1, Vector((-0.19, sh.y + 0.03, top + 0.035)), Vector((-0.4, 1, 0)))
    flat_hand("R", top)
    BENCH.place(-0.17, (sh.y - 0.2 + knee_y + 0.33) / 2, knee_y + 0.33 - sh.y + 0.2)
    l1, l2, hand = arm_lengths("L")
    sh = PB["upperarm01.L"].head.copy()
    low = sh + Vector((0.02, -0.02, -(l1 + l2 + hand * 0.5) * 0.985))
    up = Vector((sh.x + 0.085, sh.y + 0.25, sh.z - 0.16))      # albuen mot hofta
    c = low.lerp(up, e) + X * 0.03 * math.sin(math.pi * e)
    at = grip("L", 1, c, HANDLE_R, Vector((-1, 0, 0)), Vector((0, -0.15 * e, -1)), Vector((0.15, 0.7, 0.8)), girdle=0.3 * e)
    DB[0].place(at, Vector((0, 1, -0.1 * e)))
    global GRIP_SIDES
    GRIP_SIDES = "L"
    return [DB[0]]


def ex_bb_deadlift(s):
    # Starter stående; ytterstillingen er skivene i gulvet.
    e = s * s * (3 - 2 * s)
    fold = ramp(s, 0, 0.78)   # hofta bakover først, så knærne: stanga går rett ned uten å treffe lårene
    fold = fold * fold * (3 - 2 * fold)
    l1, l2, hand = arm_lengths("L")
    w = 0.31
    sh0 = PB["upperarm01.L"].head.copy()
    drop = math.sqrt(((l1 + l2 + hand * 0.5) * 0.985) ** 2 - (w - sh0.x) ** 2)
    bar0 = Vector((0, -0.172, sh0.z - math.sqrt(drop ** 2 - 0.15 ** 2)))
    bar1 = Vector((0, -0.115, FEET_Z + PLATE_R + 0.001))
    bar = bar0.lerp(bar1, e) - Y * 0.02 * math.sin(math.pi * e)
    lean(74 * fold, spread=(1.04, -0.04, 0.0), head=0.55)
    # Skuldrene så høyt over stanga at armene er strake; hofta og knærne følger etter.
    sh = PB["upperarm01.L"].head.copy()
    want_y = sh0.y + (-0.155 - sh0.y) * e
    want_z = bar.z + math.sqrt(drop ** 2 - (want_y - bar.y) ** 2)
    move_root(Vector((0, want_y - sh.y, want_z - sh.z)))
    for side, sx in SIDES:
        leg(side, ankle_rest(side), Vector((0.12 * sx, -1, 0)))
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, bar + X * w * sx, BAR_R, Vector((0, 1, 0)), Vector((0, 0, -1)), Vector((sx, 0.4, 0))))
    BAR.place((at[0] + at[1]) / 2, X)
    return [BAR]


def ex_bb_squat(s):
    e = s * s * (3 - 2 * s)
    move_root(Vector((0, 0.21 * e, -0.012 - 0.49 * e)))   # starter med så vidt bøyde knær, ellers rykker de til
    lean(4 + 38 * e, spread=(0.8, 0.15, 0.05), head=0.75)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, Vector((0.34 * sx * e, -1, 0)))
    # Stanga ligger på toppen av ryggen og følger overkroppen.
    F = body_frame("spine01")
    D = F.to_3x3()
    c = F @ Vector((0, 0.112, 0.795))
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, c + X * 0.42 * sx, BAR_R, D @ Vector((0, -1, 0.1)), D @ Vector((0, -0.1, 1)),
                       D @ Vector((0.25 * sx, 0.35, -1)), girdle=0))
    BAR.place(c, X)
    return [BAR]


def ex_kb_swing(s):
    # Starter nede med kettlebellen mellom beina; ytterstillingen er oppreist med armene rett fram.
    up = ramp(s, 0.08, 0.86)
    up = up * up * (3 - 2 * up)
    b = 1 - up
    move_root(Vector((0, 0.21 * b, -0.018 - 0.115 * b)))
    lean(66 * b - 2 * up, spread=(1.04, -0.04, 0.0), head=0.5)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.08 * sx, Vector((0.3 * sx, -1, 0)))
    e = s * s * (3 - 2 * s)
    th = math.radians(-34 + 118 * e)
    d = Vector((0, -math.sin(th), -math.cos(th)))
    n = Vector((0, math.cos(th), -math.sin(th)))
    l1, l2, hand = arm_lengths("L")
    sh = (PB["upperarm01.L"].head + PB["upperarm01.R"].head) / 2
    w = 0.039
    c = sh + d * math.sqrt(((l1 + l2 + hand * 0.5) * 0.985) ** 2 - 0.155 ** 2)
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, c + X * w * sx, HANDLE_R, n, d + X * (-0.12 * sx), Vector((sx, 0, 0)) - n * 0.3, girdle=0.5 * up))
    KB.place((at[0] + at[1]) / 2, -d)
    return [KB]


def relaxed_hand(side, sx, deg):
    """Fingrene litt krummet, for en hånd som ikke holder noe."""
    n = palm_rest(side, sx)
    for f in (2, 3, 4, 5):
        for k in (1, 2, 3):
            pb = PB[f"finger{f}-{k}.{side}"]
            d = (REST[pb.name][1] - REST[pb.name][0]).normalized()
            rot(pb, (hand_R(side) @ d.cross(n)).normalized(), deg)


def flat_hand(side, z):
    """Fingrene hviler på et flatt underlag i høyden [z] (ellers går de gjennom det, eller svever)."""
    for f in (1, 2, 3, 4, 5):
        for k, h in ((1, 0.018), (2, 0.012), (3, 0.0095)):
            pb = PB[f"finger{f}-{k}.{side}"]
            d = pb.tail - pb.head
            L, up = d.length, z + h - pb.head.z
            up = max(-0.8 * L, min(0.8 * L, up))
            flat = Vector((d.x, d.y, 0)).normalized() * math.sqrt(L * L - up * up)
            aim(pb, pb.tail.copy(), pb.head + flat + Z * up)


def free_arm(side, sx, wrist, hint, f, n, curl=18, girdle=0.0):
    """Arm uten utstyr: håndleddet på [wrist], fingrene mot [f], håndflata mot [n].
    [girdle]: hvor mye skulderbladet følger overarmen (1 = som i [grip])."""
    a = PB[f"upperarm01.{side}"]
    l1, l2, _ = arm_lengths(side)
    elbow = two_bone(a.head.copy(), wrist, l1, l2, hint)
    if girdle:
        q = (PB[f"lowerarm01.{side}"].head - a.head).rotation_difference(elbow - a.head)
        for bone, share in GIRDLE:
            b = PB[f"{bone}.{side}"]
            rotate_world(b, Quaternion().slerp(q, share * girdle), b.head.copy())
        elbow = two_bone(a.head.copy(), wrist, l1, l2, hint)
    aim(a, PB[f"lowerarm01.{side}"].head.copy(), elbow)
    aim(PB[f"lowerarm01.{side}"], PB[f"wrist.{side}"].head.copy(), wrist)
    orient_hand(side, sx, f, n)
    relaxed_hand(side, sx, curl)


def split_squat(e):
    """Bulgarsk splittknebøy: venstre fot i gulvet, høyre vrist på benken bak."""
    top = FEET_Z + Bench.TOP
    move_root(Vector((0, 0.10 + 0.19 * e, -0.02 - 0.39 * e)))
    lean(5 + 13 * e, spread=(0.9, 0.1, 0.0), head=0.8)
    leg("L", ankle_rest("L") + Vector((-0.07, -0.08, 0)), Vector((0.05, -1, 0)))
    back = Vector((-0.13, 0.63, top + 0.046))
    leg("R", back, Vector((0, -1, -0.5)), foot_dir=Vector((0, 0.95, -0.03)))
    BENCH.place(0, back.y - 0.015 + Bench.W / 2, 1.0, across=True)


def hands_on_hips(follow=0.0):
    """[follow]: 0 = hendene følger magen, 1 = bekkenet (når overkroppen bøyes, og hoftene blir stående)."""
    F = body_frame("spine05")
    if follow:
        R = body_frame("root")
        at = Vector((0, 0, 0.30))
        q = F.to_quaternion().slerp(R.to_quaternion(), follow)
        F = Matrix.Translation((F @ at).lerp(R @ at, follow)) @ q.to_matrix().to_4x4() @ Matrix.Translation(-at)
    D = F.to_3x3()
    for side, sx in SIDES:
        free_arm(side, sx, F @ Vector((0.245 * sx, 0.045, 0.325)), D @ Vector((sx, 0.55, 0)),
                 D @ Vector((-0.12 * sx, -1, -0.45)), D @ Vector((-1 * sx, 0.2, -0.1)), curl=9)
    global GRIP_SIDES
    GRIP_SIDES = ""


def ex_bulgarian(s):
    e = s * s * (3 - 2 * s)
    split_squat(e)
    hands_on_hips()
    return []


def ex_db_bulgarian(s):
    e = s * s * (3 - 2 * s)
    split_squat(e)
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        c = sh + Vector((0.1 * sx, 0.0, -(l1 + l2 + hand * 0.5) * 0.96))
        at = grip(side, sx, c, HANDLE_R, Vector((-sx, 0, 0)), Vector((0, 0, -1)), Vector((0, 1, 0)))
        db.place(at, Y)
        used.append(db)
    return used


def ex_hip_thrust_db(s):
    # Skulderbladene mot benkekanten; hofta senkes og løftes rundt den. Manualen ligger over hofta.
    e = s * s * (3 - 2 * s)
    top = FEET_Z + Bench.TOP
    edge = Vector((0, 0.27, top))
    rot(PB["root"], X, -90 + 36 * (1 - e), Vector((0, 0, 0)))
    move_root(edge + Vector((0, 0.05, 0.004)) - body_frame("spine01") @ Vector((0, 0.098, 0.68)))
    rot(PB["neck01"], X, 12 + 14 * e)      # haka litt inn, blikket framover
    for side, sx in SIDES:
        leg(side, Vector((0.2 * sx, edge.y - 0.93, ankle_rest(side).z)), Vector((0.12 * sx, -0.5, 1)),
            foot_dir=Vector((0.12 * sx, -0.9, -0.42)))
    BENCH.place(0, edge.y + Bench.W / 2, 1.0, across=True)
    # Manualen ligger i hoftefolden: like langt fra overkroppen som fra lårene, uansett hvor bøyd hofta er.
    hip, knee = PB["upperleg01.L"].head.copy(), PB["lowerleg01.L"].head.copy()
    hip.x = knee.x = 0
    front = body_frame("root").to_3x3() @ Vector((0, -1, 0))
    t = (knee - hip).normalized()
    b = (front + Vector((0, t.z, -t.y))).normalized()
    c = hip + b * (0.187 - 0.008 * e) / b.dot(front)
    for side, sx in SIDES:
        grip(side, sx, c + X * DB_OFF * sx, HEAD_R * 0.93, -b, Vector((-0.1 * sx, -b.z, b.y)), Vector((sx, 0, 0)) + b * 0.1, girdle=0)
    DB[0].place(c, X)
    THUMB.clear()
    return [DB[0]]


def ex_kb_press(s):
    # Venstre arm presser fra skulderen (kula mot utsiden av underarmen) til strak arm; håndflata snur framover.
    e = s * s * (3 - 2 * s)
    l1, l2, hand = arm_lengths("L")
    sh = PB["upperarm01.L"].head.copy()
    low = Vector((0.20, sh.y - 0.15, sh.z + 0.075))
    high = Vector((0.235, sh.y - 0.02, sh.z + (l1 + l2 + hand * 0.5) * 1.20))
    c = low.lerp(high, e) + Vector((0.10, -0.03, 0)) * math.sin(math.pi * e)   # underarmen loddrett hele veien
    t = math.radians(90 * ramp(e, 0.0, 0.8))
    n = Vector((-math.cos(t), -math.sin(t) - 0.25 * math.cos(t), 0)).normalized()
    f = Vector((0.04, 0, 1)).normalized()
    a = math.radians(25 + 140 * e)
    at = grip("L", 1, c, HANDLE_R, n, f, Vector((0.35, -0.25, -1)).lerp(Vector((0.8, -0.3, -0.6)), e),
              lift=Vector((math.sin(a), -0.1, -math.cos(a))))
    d = (-n * 0.90 - f * 0.44).normalized()
    KB.place(at, -d, n.cross(f))
    sh = PB["upperarm01.R"].head.copy()
    free_arm("R", -1, sh + Vector((-0.10, -0.02, -0.55)), Vector((-0.3, 1, 0)), Vector((0, -0.12, -1)), Vector((1, 0.15, 0)))
    global GRIP_SIDES
    GRIP_SIDES = "L"
    return [KB]


def ex_kb_deadlift(s):
    # Som markløft med stang, men kettlebellen står mellom føttene.
    e = s * s * (3 - 2 * s)
    fold = ramp(s, 0, 0.8)
    fold = fold * fold * (3 - 2 * fold)
    l1, l2, hand = arm_lengths("L")
    w = 0.039
    sh0 = PB["upperarm01.L"].head.copy()
    sh0.z -= 0.012
    drop = math.sqrt(((l1 + l2 + hand * 0.5) * 0.985) ** 2 - (w - sh0.x) ** 2)
    # Oppreist er albuene litt bøyd ut, så armene går utenom brystet.
    k0 = Vector((0, -0.235, sh0.z - 0.95 * math.sqrt(drop ** 2 - 0.21 ** 2)))
    k1 = Vector((0, -0.09, FEET_Z + Kettlebell.DROP + Kettlebell.R * 0.88 + 0.001))
    k = k0.lerp(k1, e) - Y * 0.05 * math.sin(math.pi * e)
    lean(68 * fold, spread=(1.04, -0.04, 0.0), head=0.55)
    sh = PB["upperarm01.L"].head.copy()
    want_y = sh0.y + (-0.14 - sh0.y) * e
    want_z = k.z + (0.95 + 0.05 * e) * math.sqrt(drop ** 2 - (want_y - k.y) ** 2)
    move_root(Vector((0, want_y - sh.y, want_z - sh.z)))
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.08 * sx, Vector((0.35 * sx, -1, 0)))
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, k + X * w * sx, HANDLE_R, Vector((0, 1, 0)), Vector((-0.12 * sx, 0, -1)), Vector((sx, -0.35 * (1 - e), 0))))
    KB.place((at[0] + at[1]) / 2, Vector((0, 0.2 * (1 - e) ** 2, 1)))
    return [KB]


def ex_db_front_squat(s):
    e = s * s * (3 - 2 * s)
    move_root(Vector((0, 0.17 * e, -0.012 - 0.49 * e)))
    lean(2 + 30 * e, spread=(0.8, 0.15, 0.05), head=0.75)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, Vector((0.34 * sx * e, -1, 0)))
    F = body_frame("spine01")
    D = F.to_3x3()
    axis = Vector((0, 1, 0.12)).normalized()
    used = []
    for (side, sx), db in zip(SIDES, DB):
        # Bakerste hode hviler på skulderen, albuene peker fram.
        at = grip(side, sx, F @ Vector((0.215 * sx, -0.165, 0.85)), HANDLE_R, D @ Vector((-sx, 0, 0)),
                  D @ Vector((0, 0.22, 1)), D @ Vector((0.35 * sx, -1, -0.55)), girdle=0.3)
        db.place(at, D @ axis)
        used.append(db)
    return used


def ex_db_rear_fly(s):
    e = s * s * (3 - 2 * s)
    move_root(Vector((0, 0.19, -0.075)))
    lean(68, spread=(1.04, -0.04, 0.0), head=0.4)
    for side, sx in SIDES:
        leg(side, ankle_rest(side), Vector((0, -1, 0)))
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        a = math.radians(-3 + 86 * e)
        d = Vector((sx * math.sin(a), -0.10, -math.cos(a))).normalized()
        n = Vector((-sx * math.cos(a), 0, -math.sin(a)))
        c = sh + d * (l1 + l2 + hand * 0.5) * 0.94
        at = grip(side, sx, c, HANDLE_R, n, d, Vector((sx * 0.35 * (1 - e), 0.5, 0.8 * e + 0.1)), girdle=0.5,
                  twist=-65 * e)
        db.place(at, Y)
        used.append(db)
    return used


# ---------------------------------------------------------------- uten utstyr
def no_grip():
    global GRIP_SIDES
    GRIP_SIDES = ""
    return []


def ex_reverse_lunge(s):
    lunge_back(s)
    hands_on_hips()
    return no_grip()


def ex_air_squat(s):
    # Armene løftes rett fram som motvekt på vei ned.
    e = s * s * (3 - 2 * s)
    move_root(Vector((0, 0.17 * e, -0.012 - 0.46 * e)))
    lean(36 * e, spread=(0.8, 0.15, 0.05), head=0.75)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.02 * sx, Vector((0.32 * sx * e, -1, 0)))
    for side, sx in SIDES:
        l1, l2, _ = arm_lengths(side)
        sh = PB[f"upperarm01.{side}"].head.copy()
        a = math.radians(6 + 74 * e)
        d = Vector((0.10 * sx * (1 - 1.6 * e), -math.sin(a), -math.cos(a))).normalized()
        free_arm(side, sx, sh + d * (l1 + l2) * 0.985, Vector((0.5 * sx, 0.6 * (1 - e), -e - 0.1)), d, Vector((-sx, 0, 0)), curl=12, girdle=0.5 * e)
    return no_grip()


def back_y(z):
    """Hvor langt bak huden er midt på ryggen eller hodet i høyden [z] i hvilestilling."""
    return max(v.y for v in V[:BODY_N] if abs(v.z - z) < 0.012 and abs(v.x) < 0.12)


def supine(up=0.0):
    """Ligger på ryggen med hodet mot +y. [up]: grader hofta er løftet, mens skuldrene og hodet blir i gulvet."""
    rot(PB["root"], X, -90 - up, Vector((0, 0, 0)))
    rot(PB["spine01"], X, up * 0.35)
    # Ryggen hviler på det laveste punktet, uansett hvor bøyd den er.
    back = min((body_frame(b) @ Vector((0, back_y(z), z))).z for z, b in BACK_POINTS)
    y = (body_frame("spine01") @ Vector((0, 0.1, 0.72))).y
    move_root(Vector((0, 0.50 - y, FEET_Z - 0.004 - back)))
    # Nakken bøyes til bakhodet hviler på gulvet.
    lo, hi = -40.0, 60.0
    neck = PB["neck01"].matrix.copy()
    for _ in range(14):
        mid = (lo + hi) / 2
        PB["neck01"].matrix = neck
        upd()
        rot(PB["neck01"], X, mid)
        H = body_frame("head")
        if min((H @ Vector((0, back_y(z), z))).z for z in (0.93, 0.97, 1.01, 1.05)) < FEET_Z - 0.002:
            lo = mid
        else:
            hi = mid


def ex_glute_bridge(s):
    # Ligger på ryggen. Skuldrene og hodet blir i gulvet mens hofta løftes til kropp og lår er på linje.
    supine(28 * s * s * (3 - 2 * s))
    for side, sx in SIDES:
        leg(side, Vector((0.17 * sx, -0.40, ankle_rest(side).z)), Vector((0.05 * sx, -0.6, 1)),
            foot_dir=Vector((0.10 * sx, -0.9, -0.42)))
    for side, sx in SIDES:
        free_arm(side, sx, Vector((0.38 * sx, 0.05, FEET_Z + 0.034)), Vector((sx, 0, 0.5)),
                 Vector((0.12 * sx, -1, -0.04)), Vector((0, -0.04, -1)), curl=0)
        flat_hand(side, FEET_Z)
    return no_grip()


BACK_POINTS = [(0.2, "root"), (0.3, "spine05"), (0.45, "spine03"), (0.6, "spine01"), (0.7, "spine01"), (0.78, "spine01")]


def prone(shoulder_h, ball_y, feet=0.0, toe=Vector((0, -0.42, -0.9)), yaw=0.0):
    """Magen ned og kroppen strak fra tærne til hodet (mot -y), med skulderleddet i høyden [shoulder_h] over gulvet.
    [feet]: høyden på det føttene står på. [toe]: retningen fra ankelen til fotballen. [yaw]: kroppen svinges
    sidelengs rundt føttene (grader, positivt mot +x)."""
    ball = Vector((0, ball_y, FEET_Z + feet + 0.03))
    toe = toe.normalized()
    back = ball - toe * (REST["toe3-1.L"][0] - REST["foot.L"][0]).length    # ankelen
    long = REST["upperarm01.L"][0].z - REST["foot.L"][0].z
    phi = math.asin((FEET_Z + shoulder_h - back.z) / long)
    rot(PB["root"], X, 90 - math.degrees(phi), Vector((0, 0, 0)))
    F = body_frame("root")
    move_root(back - F @ Vector((0, REST["foot.L"][0].y, REST["foot.L"][0].z)))
    if yaw:
        rot(PB["root"], Z, yaw, back)
    for side, sx in SIDES:
        ankle = back + X * 0.12 * sx
        for _ in range(3):
            leg(side, ankle, Vector((0, -0.2, -1)), foot_dir=toe)
            low = max(FEET_Z + feet + 0.023 - PB[f"toe{t}-1.{side}"].head.z for t in range(1, 6))
            if abs(low) < 0.0005:
                break
            ankle = ankle + Z * low
        toes_flat(side)


def ex_pushup(s):
    # Starter med strake armer; ytterstillingen er brystet nede ved gulvet.
    e = s * s * (3 - 2 * s)
    l1, l2, _ = arm_lengths("L")
    wrist_h = 0.034
    prone(wrist_h + (l1 + l2) * 0.975 * (1 - e) + 0.165 * e, 0.98)
    rot(PB["neck01"], X, -8)
    for side, sx in SIDES:
        free_arm(side, sx, Vector((0.30 * sx, -0.44, FEET_Z + wrist_h)), Vector((0.75 * sx, 1, 0.35)),
                 Vector((-0.05 * sx, -1, -0.05)), Vector((0, -0.05, -1)), curl=0, girdle=0.3)
        flat_hand(side, FEET_Z)
    return no_grip()


ELBOW_H = 0.071   # albueleddet over gulvet når underarmen ligger på det


def breath(s):
    return s * s * (3 - 2 * s)


def ex_plank(s):
    # Holdøvelse: albuene under skuldrene, og bare en rolig pust (ryggen løfter seg litt).
    e = breath(s)
    l1, l2, _ = arm_lengths("L")
    prone(ELBOW_H + l1 * 0.995 + 0.006 * e, 0.98)
    rot(PB["spine03"], X, 1.6 * e)
    rot(PB["spine01"], X, -1.2 * e)
    rot(PB["neck01"], X, -10)
    for side, sx in SIDES:
        sh = PB[f"upperarm01.{side}"].head.copy()
        free_arm(side, sx, Vector((0.17 * sx, -0.46 - l2, FEET_Z + 0.036)), Vector((0.1 * sx, 1, -1)),
                 Vector((-0.1 * sx, -1, -0.05)), Vector((0, -0.05, -1)), curl=0, girdle=0.3)
        flat_hand(side, FEET_Z)
    return no_grip()


def ex_side_plank(s):
    # Holdøvelse: på venstre underarm, albuen under skulderen, strak kropp og høyre arm rett opp. Rolig pust.
    e = breath(s)
    l1, l2, _ = arm_lengths("L")
    low = 0.071                                      # venstre ankel over gulvet
    half, long = REST["upperarm01.L"][0].x, REST["upperarm01.L"][0].z - REST["foot.L"][0].z
    want = ELBOW_H + l1 * 0.99 + 0.008 * e             # høyden på venstre skulderledd
    phi = 0.2
    for _ in range(20):
        phi = math.asin((want + half * math.cos(phi) - low - 0.05) / long)
    rot(PB["root"], Y, 90 - math.degrees(phi), Vector((0, 0, 0)))
    F = body_frame("root")
    D = F.to_3x3()
    feet = Vector((-0.80, 0.02, FEET_Z + low + 0.05))      # midt mellom anklene
    move_root(feet - F @ Vector((0, REST["foot.L"][0].y, REST["foot.L"][0].z)))
    rot(PB["spine03"], Y, 1.5 - 1.5 * e)
    rot(PB["neck01"], Y, 5)
    rd = REST["foot.L"][1] - REST["foot.L"][0]
    for side, sx in SIDES:
        leg(side, feet + D @ Vector((0.048 * sx, 0.0, 0)), D @ Vector((0, -1, 0)), foot_dir=D @ rd, foot_x=D @ X)
    sh = PB["upperarm01.L"].head.copy()
    free_arm("L", 1, Vector((sh.x + 0.01, sh.y - l2, FEET_Z + 0.036)), Vector((0, 0.3, -1)),
             Vector((0, -1, -0.05)), Vector((0, -0.05, -1)), curl=0, girdle=0.5)
    flat_hand("L", FEET_Z)
    sh = PB["upperarm01.R"].head.copy()
    free_arm("R", -1, sh + Vector((-0.02, 0, (l1 + l2) * 0.985)), Vector((-1, 0.3, 0)), Vector((0, 0, 1)), Vector((0, -1, 0)), curl=8, girdle=0.5)
    return no_grip()


def pull(e, w=0.33, under=False, legs=None, bar_h=2.36):
    """Henger i tverrliggeren: [e] = 0 med strake armer, 1 med haka over stanga. [w]: halv avstand mellom hendene,
    [under]: håndflatene mot ansiktet, [legs]: setter beina (standard: litt bøyde knær)."""
    bar = Vector((0, -0.10, FEET_Z + bar_h))
    low = bar.z - 1.46
    high = bar.z - 0.90
    move_root(Vector((0, 0.10 + 0.07 * math.sin(math.pi * e) - 0.02 * e, low + (high - low) * e)))
    rot(PB["root"], X, -4 - 10 * e)
    rot(PB["neck01"], X, -4 * e)
    if legs:
        legs()
    else:
        for side, sx in SIDES:
            F = body_frame("root")
            leg(side, F @ (ankle_rest(side) + Vector((-0.10 * sx, 0.10, 0.045))), Vector((0, -1, 0)), foot_dir=Vector((0, -0.55, -0.85)))
    at = []
    a = math.radians(165 - 125 * e)
    for side, sx in SIDES:
        if under:
            n, f, hint = Vector((0, 1, 0.1)), Vector((0, -0.1, 1)), Vector((0.25 * sx, -1, -0.7))
            lift = Vector((0.25 * sx, -math.sin(a), -math.cos(a)))
        else:
            n, f, hint = Vector((0, -1, 0.1)), Vector((-0.06 * sx, 0.1, 1)), Vector((sx, -0.1 - 0.3 * e, -0.9))
            lift = Vector((sx * math.sin(a), -0.1, -math.cos(a)))
        at.append(grip(side, sx, bar + X * w * sx, BAR_R, n, f, hint, lift=lift))
    PULLBAR.place((at[0] + at[1]) / 2, X)
    return [PULLBAR]


def ex_pullup(s):
    # Fra heng med strake armer til haka er over stanga.
    return pull(s * s * (3 - 2 * s))


def ex_dips_chair(s):
    # Hendene på benkekanten bak kroppen, knærne bøyd og føttene i gulvet.
    e = s * s * (3 - 2 * s)
    l1, l2, _ = arm_lengths("L")
    top = FEET_Z + Bench.TOP
    edge = 0.16
    lean(4 + 4 * e, head=0.6)
    s0 = PB["upperarm01.L"].head.copy()
    wrist = Vector((0.23, edge + 0.035, top + 0.034))
    y = REST["upperarm01.L"][0].y - 0.01 - 0.02 * e
    up = math.sqrt(((l1 + l2) * 0.985) ** 2 - (wrist.y - y) ** 2 - (wrist.x - s0.x) ** 2)     # nesten strake armer øverst
    move_root(Vector((0, y - s0.y, wrist.z + up - 0.21 * e - s0.z)))
    for side, sx in SIDES:
        leg(side, Vector((0.15 * sx, -0.66, ankle_rest(side).z)), Vector((0.08 * sx, -0.4, 1)), foot_dir=Vector((0.08 * sx, -0.9, -0.44)))
    for side, sx in SIDES:
        free_arm(side, sx, Vector((wrist.x * sx, wrist.y, wrist.z)), Vector((0.12 * sx, 1, 0)), Vector((0, -1, -0.06)), Vector((0, -0.06, -1)), curl=0)
        flat_hand(side, top)
    BENCH.place(0, edge - 0.03 + Bench.W / 2, 1.0, across=True)
    return no_grip()


# Resten av øvelsene (strikk, slynger, kjerne, kondisjon ...). Samme navnerom, bare delt opp så fila ikke blir for lang.
exec(compile(open(os.path.join(TOOLS, "flere_ovelser.py"), encoding="utf-8").read(), "flere_ovelser.py", "exec"))
exec(compile(open(os.path.join(TOOLS, "oppvarming.py"), encoding="utf-8").read(), "oppvarming.py", "exec"))

EXERCISES = {
    # navn: (funksjon, kameravinkel fra forsiden, høyde over midten[, midtpunkt i høyden, avstand])
    "goblet_squat": (ex_goblet_squat, 48, 1.25),
    "db_shoulder_press": (ex_db_shoulder_press, 35, 0.9, 0.6, 4.4),
    "db_curl": (ex_db_curl, 40, 0.9),
    "rdl_db": (ex_rdl_db, 122, 1.0),
    "db_lunge": (ex_db_lunge, 72, 0.9),
    "db_lateral_raise": (ex_db_lateral_raise, 20, 0.9),
    "bb_bench": (ex_bb_bench, 34, 2.1, 0.30, 4.4),
    "db_bench": (ex_db_bench, 34, 2.0, 0.30, 4.2),
    "bb_row": (ex_bb_row, 128, 1.3, 0.38, 4.2),
    "db_row": (ex_db_row, 118, 1.5, 0.38, 4.0),
    "bb_deadlift": (ex_bb_deadlift, 130, 1.1, 0.47, 4.4),
    "bb_squat": (ex_bb_squat, 35, 1.1, 0.5, 4.4),
    "kb_swing": (ex_kb_swing, 118, 1.0, 0.48, 4.2),
    "bulgarian": (ex_bulgarian, 62, 0.9, 0.47, 4.2),
    "db_bulgarian": (ex_db_bulgarian, 62, 0.9, 0.47, 4.2),
    "hip_thrust_db": (ex_hip_thrust_db, 66, 0.9, 0.25, 4.0),
    "kb_press": (ex_kb_press, 35, 0.9, 0.6, 4.4),
    "kb_deadlift": (ex_kb_deadlift, 128, 1.0, 0.45, 4.2),
    "db_front_squat": (ex_db_front_squat, 42, 1.0, 0.5, 4.2),
    "db_rear_fly": (ex_db_rear_fly, 60, 1.6, 0.42, 4.2),
    "pushup": (ex_pushup, 50, 0.6, 0.22, 4.2),
    "air_squat": (ex_air_squat, 48, 1.0),
    "reverse_lunge": (ex_reverse_lunge, 72, 0.9),
    "glute_bridge": (ex_glute_bridge, 66, 0.9, 0.18, 4.2),
    "plank": (ex_plank, 62, 0.6, 0.18, 4.2),
    "side_plank": (ex_side_plank, 18, 0.7, 0.3, 4.6),
    "pullup": (ex_pullup, 150, 0.6, 0.68, 5.4),
    "dips_chair": (ex_dips_chair, 112, 0.9, 0.4, 4.0),
    **MORE,
    **WARMUP,
}

# ======================================================================== MATERIALE, LYS, KAMERA
skin, sb = mat("hud", (0.36, 0.355, 0.37), 0.5)
nt = skin.node_tree


def image_node(name, a, color=False):
    """UV-bilde fra en tabell, som teksturnode."""
    im = bpy.data.images.new(name, RES, RES, float_buffer=True, is_data=True)
    px = np.ones((RES, RES, 4), np.float32)
    px[:, :, :3] = a if color else a[:, :, None]
    im.pixels.foreach_set(px.ravel())
    im.update()
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = im
    return n.outputs["Color"]


color, height, rough = paint()
nt.links.new(image_node("farge", color, True), sb.inputs["Base Color"])
nt.links.new(image_node("ruhet", rough), sb.inputs["Roughness"])
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 1.0
bump.inputs["Distance"].default_value = float(os.environ.get("RELIEFF", 1.0))
nt.links.new(image_node("relieff", height), bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], sb.inputs["Normal"])
sb.inputs["Subsurface Weight"].default_value = 0.0
sb.inputs["Specular IOR Level"].default_value = 0.35
body.data.materials.append(skin)

# Øynene: hvitt med mørk iris, ut fra avstanden til punktet midt foran på øyet (likt på begge sider).
eye, eb = mat("oye", (0.5, 0.5, 0.5), 0.15)
en, el = eye.node_tree.nodes, eye.node_tree.links
ea = en.new("ShaderNodeAttribute"); ea.attribute_name = "hvile"
ab = en.new("ShaderNodeVectorMath"); ab.operation = "ABSOLUTE"
di = en.new("ShaderNodeVectorMath"); di.operation = "DISTANCE"
di.inputs[1].default_value = (0.0318, 0.157, 0.9915)
cr = en.new("ShaderNodeValToRGB")
cr.color_ramp.elements[0].position, cr.color_ramp.elements[0].color = 0.0064, (0.02, 0.022, 0.028, 1)
cr.color_ramp.elements[1].position, cr.color_ramp.elements[1].color = 0.0076, (0.42, 0.42, 0.43, 1)
el.new(ea.outputs["Vector"], ab.inputs[0]); el.new(ab.outputs["Vector"], di.inputs[0])
el.new(di.outputs["Value"], cr.inputs["Fac"]); el.new(cr.outputs["Color"], eb.inputs["Base Color"])
body.data.materials.append(eye)

DB = [Dumbbell("manual_v"), Dumbbell("manual_h")]
# Små skiver der store ville skjult armene og brystet.
BAR, BAR_S = Barbell("stang"), Barbell("stang_liten", 0.165)
BENCH, KB, PULLBAR = Bench("benk"), Kettlebell("kettlebell"), PullUpBar("heng")
BOX, WALL, TOWEL, TABLE = Block("kasse", wood), Block("vegg", wood, 0.004), Block("haandkle", cloth, 0.004), Table("bord")
HND = [Handle("haandtak_v"), Handle("haandtak_h")]
BAND, STRAP, POST = Cord("strikk", 0.0075, elastic), Cord("stropp", 0.007, webbing), Post("stolpe")
SURFACES = [BENCH, BOX, WALL, TABLE]
GRIP_SIDES = "LR"   # hendene som holder noe

floor_m, _ = mat("gulv", (0.018, 0.018, 0.021), 0.9)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
floor = bpy.context.object
floor.data.materials.append(floor_m)
floor.location.z = FEET_Z
floor.is_shadow_catcher = True

sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = int(os.environ.get("PROVER", 24))
sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = SIZE
sc.render.film_transparent = True
sc.render.use_persistent_data = True
# Lite lys spretter rundt i denne scenen: færre sprett ser likt ut og går mye raskere.
sc.cycles.max_bounces, sc.cycles.diffuse_bounces, sc.cycles.glossy_bounces = 3, 2, 2
sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
sc.world = bpy.data.worlds.new("verden")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.012, 0.014, 1)
sc.view_settings.view_transform = "Standard"


def light(name, loc, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.size, ld.color = energy, size, color
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    sc.collection.objects.link(lo)
    c = lo.constraints.new("TRACK_TO"); c.target = body; c.track_axis = "TRACK_NEGATIVE_Z"


fn, cam_ang, cam_up, *rest_cam = EXERCISES[EX]
cam_mid = rest_cam[0] if rest_cam else 0.5
cam_dist = rest_cam[1] if len(rest_cam) > 1 else 3.9
cam_ang = float(os.environ.get("KAMERA", cam_ang))
cam_up = float(os.environ.get("HOYDE", cam_up))
a = math.radians(cam_ang)
# Lyset følger kameraet, så figuren blir lyssatt likt uansett vinkel.
light("hoved", Vector((3.4 * math.sin(a + 0.6), -3.4 * math.cos(a + 0.6), 3.2)), 420, 2.5)
light("fyll", Vector((3.2 * math.sin(a - 1.1), -3.2 * math.cos(a - 1.1), 1.4)), 90, 3.0, (0.85, 0.9, 1.0))
light("kant", Vector((3.0 * math.sin(a + 3.0), -3.0 * math.cos(a + 3.0), 2.4)), 400, 1.8, (0.8, 0.85, 1.0))

cam_d = bpy.data.cameras.new("kamera")
cam = bpy.data.objects.new("kamera", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
cam_d.lens = 60
dist = cam_dist
cam_pan = rest_cam[2] if len(rest_cam) > 2 else 0.0      # utsnittet flyttet mot høyre i bildet
center = Vector((0, 0.08, FEET_Z + (TOP_Z - FEET_Z) * cam_mid)) + Vector((math.cos(a), math.sin(a), 0)) * cam_pan
cam.location = center + Vector((dist * math.sin(a), -dist * math.cos(a), cam_up))
# Gulvet fanger bare skyggen. Det dekker figuren og et stykke mot kameraet; et stort gulv ga likt bilde, men mye tregere.
floor.scale = (4.4 / 60, 4.4 / 60, 1)
floor.location.x, floor.location.y = 0.9 * math.sin(a), -0.9 * math.cos(a)
floor.rotation_euler.z = a
tgt = bpy.data.objects.new("mål", None); tgt.location = center
sc.collection.objects.link(tgt)
if os.environ.get("NAER"):
    # Nærbilde til kontroll: NAER="x,y,z,zoom[,vinkel]"
    nx, ny, nz, zoom, *va = (float(c) for c in os.environ["NAER"].split(","))
    tgt.location = Vector((nx, ny, nz))
    if va:
        cam.location = tgt.location + Vector((3 * math.sin(math.radians(va[0])), -3 * math.cos(math.radians(va[0])), 0.6))
    cam_d.lens = 60 * zoom
tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"


def frame_s(k, n):
    """Hvor i bevegelsen bilde [k] av [n] er. Mykt i endene; øvelser i LOOPS går rundt i jevn fart."""
    return k / n if EX in LOOPS else (1 - math.cos(math.pi * k / (n - 1))) / 2


def pose(s):
    reset()
    for g in GEAR:
        g.show(False)
    return fn(s)


def shot(s, path):
    used = pose(s)
    grasp(used, GRIP_SIDES)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def gear_overlap(used):
    """Hvor dypt utstyr går inn i annet utstyr eller i benken (cm)."""
    worst = 0.0
    for g in used:
        pts = []
        for c, a, r, h in g.solids():
            u = a.orthogonal().normalized(); w = a.cross(u)
            pts += [c + a * h * t + (u * math.cos(q) + w * math.sin(q)) * r * k for t in (-1, -.5, 0, .5, 1) for k in (0, .5, 1)
                    for q in [i * math.pi / 8 for i in range(16)]]
        for o in used:
            if o is not g:
                worst = max([worst] + [min(r - (p - c - a * (p - c).dot(a)).length, h - abs((p - c).dot(a))) for p in pts for c, a, r, h in o.solids()])
        worst = max([worst] + [g.depth(p) for g in SURFACES for p in pts])
    return round(worst * 100, 1)


def check_arms():
    """Måler om armer og hender går inn i overkroppen, om utstyret går inn i kroppen eller annet utstyr, og om føttene går ned i gulvet
    (cm), for start, midt og slutt."""
    from mathutils.bvhtree import BVHTree
    mod.show_viewport = True
    for m in body.modifiers:
        if m.name in ("skjelett_dq", "skulderglatt"):
            m.show_viewport = True
    ARMS = ("upperarm", "lowerarm", "wrist", "finger", "metacarpal")
    TORSO = ("spine", "breast", "clavicle", "pelvis", "root", "neck")
    for s in (0.0, 0.25, 0.5, 0.75, 1.0):
        used = pose(s)
        ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.to_mesh()
        vs = [v.co.copy() for v in me.vertices]
        tf = [list(p.vertices) for p in me.polygons if all(bone_w(i, *TORSO) > 0.6 for i in p.vertices)]
        bvh = BVHTree.FromPolygons(vs, tf)
        worst, by = 0.0, {}
        for i, v in enumerate(vs):
            if bone_w(i, *ARMS) < 0.8:
                continue
            loc, nor, _, dist = bvh.find_nearest(v)
            if loc is None or dist > 0.08:
                continue
            depth = (loc - v).dot(nor)
            if depth > 0.003:
                top = max(wmap[i].items(), key=lambda kv: kv[1])[0].split(".")[0]
                by[top] = max(by.get(top, 0), round(depth * 100, 1))
                worst = max(worst, depth)
        gear = {}
        solids = [x for g in used for x in g.solids()]
        for i, v in enumerate(vs):
            top = max(wmap[i].items(), key=lambda kv: kv[1])[0] if i in wmap else ""
            if top.startswith(("finger", "metacarpal", "wrist")):
                continue
            depth = max([min(r - (v - c - a * (v - c).dot(a)).length, h - abs((v - c).dot(a))) for c, a, r, h in solids] + [0])
            depth = max([depth] + [g.depth(v) for g in SURFACES])
            if depth > 0.003:
                gear[top] = max(gear.get(top, 0), round(depth * 100, 1))
        # Strikk og tau som går inn i kroppen (cm), målt hver centimeter.
        cords, whole = {}, BVHTree.FromPolygons(vs, [list(p.vertices) for p in me.polygons if p.vertices[0] < BODY_N])
        for g in GEAR:
            if isinstance(g, Cord) and not g.parts[0].hide_render:
                for path in g.paths:
                    for p, q in zip(path, path[1:]):
                        for k in range(int((q - p).length / 0.01) + 1):
                            c = p.lerp(q, min(1.0, k * 0.01 / max((q - p).length, 1e-6)))
                            loc, nor, face, dist = whole.find_nearest(c)
                            depth = (loc - c).dot(nor)
                            if depth > 0.003:
                                i = min((i for i in range(BODY_N) if i in wmap), key=lambda i: (vs[i] - loc).length_squared)
                                top = max(wmap[i].items(), key=lambda kv: kv[1])[0]
                                cords[top] = max(cords.get(top, 0), round(depth * 100, 1))
        low = {sd: round((min(v.z for i, v in enumerate(vs) if i in wmap and sum(w for b, w in wmap[i].items() if b.startswith(("foot", "toe")) and b.endswith(sd)) > 0.5)
                          - FEET_Z) * 100, 1) for sd, _ in SIDES}
        # Alt annet enn føttene som går ned i gulvet (cm), for øvelser der hender, albuer eller rygg hviler der.
        floor = {}
        for i, v in enumerate(vs):
            if FEET_Z - v.z > 0.003 and i in wmap:
                top = max(wmap[i].items(), key=lambda kv: kv[1])[0]
                floor[top] = max(floor.get(top, 0), round((FEET_Z - v.z) * 100, 1))
        near = {n: round((min(v.z for i, v in enumerate(vs) if bone_w(i, *b) > 0.5) - FEET_Z) * 100, 1)
                for n, b in (("hånd", ("finger", "metacarpal", "wrist")), ("albue", ("lowerarm",)), ("rygg", ("spine",)), ("sete", ("pelvis", "upperleg01")), ("kne", ("upperleg02", "lowerleg01")), ("hode", ("head",)))}
        ev.to_mesh_clear()
        print(f"SNOR {EX} s={s}: {cords}")
        print(f"GULV {EX} s={s}: under {floor} | lavest over gulvet {near}")
        print(f"KOLLISJON {EX} s={s}: arm/kropp {worst * 100:.1f} {by} | utstyr/kropp {gear} | utstyr/utstyr {gear_overlap(used)} | fot over gulvet {low}")
    for m in body.modifiers:
        if m.type != "SUBSURF":
            m.show_viewport = False


if os.environ.get("LEDD"):
    names = os.environ.get("LEDD_BEIN") and ("upperleg01.R", "lowerleg01.R", "foot.R", "toe1-1.R") or \
        ("clavicle.L", "shoulder01.L", "upperarm01.L", "lowerarm01.L", "wrist.L")
    for s in [float(x) for x in os.environ.get("LEDD_S", "0,0.5,1").split(",")]:
        pose(s)
        print("LEDD", s, {n: tuple(round(x, 3) for x in PB[n].head) for n in names})
elif os.environ.get("SJEKK"):
    check_arms()
if os.environ.get("UTSNITT"):
    # Finner utsnittet (midtpunkt i høyden, avstand, flytting mot høyre) som rommer figuren og utstyret i hele bevegelsen.
    from bpy_extras.object_utils import world_to_camera_view
    pts = []
    for k in range(0, 49, 3):
        pose(frame_s(k, 49))
        upd()
        pts += [p.copy() for b in PB if b.name.startswith(("head", "finger", "toe", "lowerarm01", "lowerleg01", "upperarm01", "pelvis", "foot")) for p in (b.head, b.tail)]
        pts.append(body_frame("head") @ Vector((0, 0, TOP_Z)))
        for g in GEAR:
            if not g.parts[0].hide_render:
                pts += [q for path in g.paths for q in path] if isinstance(g, Cord) else [o.matrix_world @ Vector(c) for o in g.parts for c in o.bound_box]
    right = Vector((math.cos(a), math.sin(a), 0))
    for _ in range(25):
        c0 = Vector((0, 0.08, FEET_Z + (TOP_Z - FEET_Z) * cam_mid)) + right * cam_pan
        tgt.location = c0
        cam.location = c0 + Vector((cam_dist * math.sin(a), -cam_dist * math.cos(a), cam_up))
        bpy.context.view_layer.update()
        q = [world_to_camera_view(sc, cam, p) for p in pts]
        x0, x1, y0, y1 = min(p.x for p in q), max(p.x for p in q), min(p.y for p in q), max(p.y for p in q)
        w = cam_dist * 36 / cam_d.lens
        cam_pan += ((x0 + x1) / 2 - 0.5) * w * 0.8
        cam_mid += ((y0 + y1) / 2 - 0.5) * w / (TOP_Z - FEET_Z) * 0.8
        cam_dist = max(3.9, cam_dist * (max(x1 - x0, y1 - y0) / 0.86))
    print(f"UTSNITT {EX} {cam_mid:.2f} {cam_dist:.1f} {cam_pan:.2f} | x {x0:.2f}-{x1:.2f} y {y0:.2f}-{y1:.2f}")
elif os.environ.get("HOPP"):
    # Ser etter ledd som hopper: størst endring i farten fra bilde til bilde (cm), for 49 bilder.
    tr = []
    for k in range(49):
        pose(frame_s(k, 49))
        tr.append({b.name: b.head.copy() for b in PB if b.name.startswith(("upperarm01", "lowerarm01", "wrist", "lowerleg01", "foot", "head", "toe1-1"))})
    top = sorted(((round((tr[k + 1][n] - 2 * tr[k][n] + tr[k - 1][n]).length * 100, 2), n, k) for n in tr[0] for k in range(1, 48)), reverse=True)[:3]
    print("HOPP", EX, top)
elif not os.environ.get("SJEKK") and not os.environ.get("BARE_OPPSETT"):
    if NFRAMES:
        # Fra start til ytterstilling. Appen spiller dem fram og tilbake, så returen trengs ikke som egne bilder.
        wanted = os.environ.get("RAMMER")   # f.eks. "0,24,48": bare disse
        for k in ([int(x) for x in wanted.split(",")] if wanted else range(NFRAMES)):
            # FORTSETT=1: hopp over rammer som allerede er rendret (f.eks. etter et avbrudd).
            if os.environ.get("FORTSETT") and os.path.exists(os.path.join(OUT, f"anim_{k:02d}.png")):
                continue
            shot(frame_s(k, NFRAMES), os.path.join(OUT, f"anim_{k:02d}.png"))
    else:
        for s, nm in ((0.0, "start"), (0.5, "midt"), (1.0, "slutt")):
            if nm in os.environ.get("BILDER", "start,midt,slutt"):
                shot(s, os.path.join(OUT, f"{EX}_{nm}.png"))
    print("ferdig")
