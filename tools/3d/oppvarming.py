"""Oppvarmingsøvelsene til rigg3d.py som ikke er vanlige øvelser i appen (resten av oppvarmingen låner figurer derfra).

Kjøres i samme navnerom som rigg3d.py, etter flere_ovelser.py. Muskelvektene står i WARMUP_WEIGHTS i rigg3d.py.
"""
LOOPS.add("arm_circles")


def straight_arm(side, sx, d, hint, n, curl=8, girdle=0.0, k=0.985):
    """Strak arm i retning [d]. Skulderbladet følger med først, og lengden regnes fra der skulderen da er."""
    a1, a2, _ = arm_lengths(side)
    d = d.normalized()
    free_arm(side, sx, shoulder(side) + d * (a1 + a2) * k, hint, d, n, curl=0, girdle=girdle)
    free_arm(side, sx, shoulder(side) + d * (a1 + a2) * k, hint, d, n, curl=curl)


def ex_jumping_jack(s):
    # s = 0 samlet, s = 1 bredt med armene over hodet. Et lite hopp mellom, og landing på fotballene.
    up = math.sin(math.pi * s)
    l1, l2 = leg_lengths()
    feet = []
    for side, sx in SIDES:
        ball = REST[f"toe3-1.{side}"][0] + V3((-0.05 + 0.33 * s) * sx, 0.02, 0.055 * up)
        ankle, d = roll(side, ball, 13 + 24 * up)
        out = Quaternion(Z, math.radians(16 * s) * sx)
        feet.append((ball + out @ (ankle - ball), out @ d, out @ X))
    hip, (a, _, _) = PB["upperleg01.L"].head, feet[0]
    k = 0.972 + 0.018 * up                                          # litt bøyde knær når han lander
    move_root(Z * (a.z + math.sqrt(((l1 + l2) * k) ** 2 - (a.x - hip.x) ** 2 - (a.y - hip.y) ** 2) - hip.z))
    lean(2, head=1)
    for (side, sx), (ankle, d, across) in zip(SIDES, feet):
        leg(side, ankle, V3(0.45 * sx * s, -1, 0), foot_dir=d, foot_x=across)
        toes_flat(side, 1 - 0.7 * up)
    for side, sx in SIDES:
        t = math.radians(12 + 153 * s)
        d = V3(math.sin(t) * sx, -0.10, -math.cos(t))
        # Håndflatene følger armen ut, og vender framover når armene er over hodet.
        n = V3(-math.cos(t) * sx, 0, -math.sin(t)).lerp(FWD, ease(ramp(s, 0.35, 0.9)))
        straight_arm(side, sx, d, V3(0, 0.8, 0.4).lerp(V3(sx, 0.4, 0), s), n, girdle=0.85 * ease(ramp(s, 0.05, 0.75)), k=0.985 - 0.015 * up)
    return no_grip()


def ex_hip_hinge(s):
    # Hoftebøy uten vekt: hendene på hofta, rumpa bakover og rett rygg.
    e = ease(s)
    move_root(V3(0, 0.17 * e, -0.012 - 0.06 * e))
    lean(68 * e, spread=(1.04, -0.04, 0.0), head=0.35)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, V3(0.06 * sx, -1, 0))
    hands_on_hips(0.8 * e)
    return no_grip()


def ex_leg_swing(s):
    # Står på høyre bein med hånda mot veggen og svinger det venstre fra bak (s = 0) til fram (s = 1).
    deg = -30 + 98 * s
    move_root(V3(0, 0, -0.010))
    lean(-0.10 * deg, spread=(0.5, 0.3, 0.2), head=1)
    leg("R", ankle_rest("R") + X * 0.05, FWD)
    l1, l2 = leg_lengths()
    a = math.radians(deg)
    low = math.exp(-(deg / 24) ** 2)                               # litt bøyd kne og foten opp når den passerer gulvet
    hip = PB["upperleg01.L"].head.copy()
    d = V3(0.03, -math.sin(a), -math.cos(a)).normalized()
    foot = Quaternion(X, -a) @ FOOT["L"].lerp(V3(0, -0.99, 0.05), 0.9 * low)
    leg("L", hip + d * (l1 + l2) * (0.982 - 0.040 * low), FWD, foot_dir=foot)
    wall = -0.62
    WALL.place(wall - 0.03, -0.12, (0.06, 0.80, 1.66))
    sh = shoulder("R")
    free_arm("R", -1, V3(wall + 0.026, sh.y - 0.10, sh.z - 0.10), V3(0, 0.35, -1), V3(0, -0.30, 1), V3(-1, 0, 0), curl=0, girdle=0.35)
    a1, a2, _ = arm_lengths("L")
    b = math.radians(-0.30 * deg)
    d = V3(0.20, -math.sin(b), -math.cos(b)).normalized()
    free_arm("L", 1, shoulder("L") + d * (a1 + a2) * 0.975, V3(0.4, 1, 0), d + FWD * 0.12, V3(-1, 0.1, 0), curl=16)
    return no_grip()


def ex_arm_circles(s):
    # Løkke: strake armer ut til siden, hendene går i ring (opp, fram, ned, bak).
    t = 2 * math.pi * s
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, FWD)
    cone = math.radians(23)
    for side, sx in SIDES:
        mid = V3(sx, -0.16, -0.02).normalized()
        ring = (Z * math.cos(t) + FWD * math.sin(t))
        d = mid * math.cos(cone) + (ring - mid * ring.dot(mid)) * math.sin(cone)
        straight_arm(side, sx, d, V3(0, 0.8, -0.35), DOWN + FWD * 0.15, girdle=0.75)
    return no_grip()


def ex_band_pull_apart(s):
    # Strake armer foran brystet. Strikken trekkes ut til siden til den ligger mot brystet.
    e = ease(s)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, FWD)
    exits, tails = [], []
    for (side, sx), h in zip(SIDES, HND):
        rot(PB[f"clavicle.{side}"], Z, (-5 + 13 * e) * sx)         # skulderbladene samles bak
        a1, a2, hand = arm_lengths(side)
        t = math.radians(1 + 82 * e)
        d = V3(math.sin(t) * sx, -math.cos(t), -0.07).normalized()
        thumb = (Z.cross(d) * -sx).normalized()
        at = grip(side, sx, shoulder(side) + d * (a1 + a2 + hand * HAND_IN) * 0.975, BAND_R, DOWN, d, V3(0.25 * sx, 0.6, -0.8), girdle=0.55)
        h.place(at, thumb, 0.10)
        h.show(False)                                              # bare fasongen, så fingrene vet hva de skal gripe om
        exits.append(at + thumb * 0.050)
        tails.append([at - thumb * 0.075 - Z * 0.012, at - thumb * 0.045, at])
    front = wrap(exits[0], exits[1], FWD)
    BAND.place(tails[0] + front + tails[1][::-1])
    return only("LR", list(HND))


def ex_scap_squeeze(s):
    # Albuene bøyd, armene litt fram (s = 0). Så trekkes albuene bak og skulderbladene klemmes sammen.
    e = ease(s)
    lean(3 - 5 * e, spread=(0.2, 0.4, 0.4), head=1)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, FWD)
    for side, sx in SIDES:
        rot(PB[f"clavicle.{side}"], Z, (-9 + 24 * e) * sx)
        a1, a2, _ = arm_lengths(side)
        up = V3(0.30 * sx, -0.62, -0.66).normalized().lerp(V3(0.62 * sx, 0.52, -0.60).normalized(), e).normalized()
        fore = V3(-0.10 * sx, -0.92, 0.34).lerp(V3(0.12 * sx, -0.80, 0.62), e).normalized()
        elbow = shoulder(side) + up * a1
        free_arm(side, sx, elbow + fore * a2, up, fore, V3(-sx, 0, -0.1), curl=34, girdle=0.25)
    return no_grip()


def ex_cat_cow(s):
    # På alle fire. Fra svai rygg og blikket fram (ku, s = 0) til rund rygg og haka inn (katt, s = 1).
    e = ease(s)
    l1, l2 = leg_lengths()
    a1, a2, _ = arm_lengths("L")
    bend = -52 + 140 * e
    for bone, k in zip(("spine05", "spine04", "spine03", "spine02", "spine01"), (0.20, 0.23, 0.23, 0.20, 0.14)):
        rot(PB[bone], X, bend * k)
    rot(PB["neck01"], X, -20 + 34 * e)
    rot(PB["head"], X, -18 + 34 * e)
    # Bekkenet vippes så hendene og knærne blir stående mens ryggen bøyes. Blir kroppen kortere, møtes hofta og
    # skuldrene på midten, med lårene og armene litt på skrå.
    knee, sh_h = V3(0, 0.30, 0.058), 0.034 + (a1 + a2) * 0.965
    v = (shoulder("L") + shoulder("R")) / 2 - hips()
    slide = 0.0
    for _ in range(8):
        hip_h = knee.z + math.sqrt(l1 ** 2 - slide ** 2)
        pitch = math.atan2(v.y, v.z) + math.acos((sh_h - hip_h) / math.hypot(v.y, v.z))
        across = v.y * math.cos(pitch) - v.z * math.sin(pitch)
        slide = (CAT_HANDS - knee.y - across) / 2
    torso(V3(0, knee.y + slide, FEET_Z + hip_h), math.degrees(pitch))
    for side, sx in SIDES:
        leg(side, V3(0.095 * sx, knee.y + l2 * 0.996, FEET_Z + 0.078), V3(0, -0.6, -1), foot_dir=V3(0, 0.98, -0.13))
    for side, sx in SIDES:
        sh = shoulder(side)
        free_arm(side, sx, soft(sh, V3(0.20 * sx, CAT_HANDS, FEET_Z + 0.034), a1 + a2), V3(0.4 * sx, 1, 0), V3(-0.04 * sx, -1, -0.05), V3(0, -0.05, -1), curl=0)
        flat_hand(side, FEET_Z)
    return no_grip()


BAND_R = 0.012
CAT_HANDS = -0.21       # hendene under skuldrene

WARMUP = {
    # som MORE i flere_ovelser.py
    "jumping_jack": (ex_jumping_jack, 24, 0.8, 0.59, 4.8, -0.01),
    "hip_hinge": (ex_hip_hinge, 112, 0.9, 0.51, 3.9, -0.25),
    "leg_swing": (ex_leg_swing, 66, 0.9, 0.52, 3.9, -0.33),
    "arm_circles": (ex_arm_circles, 28, 0.9, 0.49, 3.9, -0.02),
    "band_pull_apart": (ex_band_pull_apart, 32, 1.1, 0.49, 3.9, -0.06),
    "scap_squeeze": (ex_scap_squeeze, 150, 0.9, 0.54, 3.9, -0.09),
    "cat_cow": (ex_cat_cow, 78, 0.8, 0.20, 3.4, 0.10),
}
