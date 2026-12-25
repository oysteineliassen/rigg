"""Resten av øvelsene til rigg3d.py: armhevinger, strikk, slynger, kjerne, hopp og kondisjon.

Kjøres i samme navnerom som rigg3d.py (se der for skjelettet, grepet og utstyret). Hver øvelse setter figuren i
stilling for s = 0..1 og gir utstyret hendene holder i. MORE nederst er lista med kameravinkler.
"""
LOOPS = {"jump_rope", "suitcase_carry"}   # går rundt i ett (s = 0 og s = 1 er samme stilling), i stedet for fram og tilbake
DOWN = Vector((0, 0, -1))
FWD = Vector((0, -1, 0))


def V3(x, y, z):
    return Vector((x, y, z))


def ease(s):
    return s * s * (3 - 2 * s)


def only(sides, used):
    """Hendene i [sides] griper om utstyret, den andre er tom."""
    global GRIP_SIDES
    GRIP_SIDES = sides
    return used


def shoulder(side):
    return PB[f"upperarm01.{side}"].head.copy()


def hips():
    return (PB["upperleg01.L"].head + PB["upperleg01.R"].head) / 2


def torso(hip, pitch):
    """Kroppen med hofteleddene midt i [hip], bøyd [pitch] grader framover (90 = magen ned, -90 = på ryggen)."""
    rot(PB["root"], X, pitch, Vector((0, 0, 0)))
    move_root(hip - hips())


def leg_lengths():
    k = REST["lowerleg01.L"][0]
    return (k - REST["upperleg01.L"][0]).length, (REST["foot.L"][0] - k).length


ANKLE_H = REST["foot.L"][0].z - FEET_Z        # ankelleddet over gulvet når foten står flatt
FOOT = {side: (REST[f"foot.{side}"][1] - REST[f"foot.{side}"][0]).normalized() for side in "LR"}
TOES_UP = Vector((0, -0.42, 0.86))            # foten når tærne peker opp (sitter eller ligger med strake bein)
HAND_IN = 0.55                                # hvor langt fra håndleddet til knokene håndtaket ligger


def on_ball(side, ball, d):
    """Ankelen når fotballen står i [ball] og foten peker [d]."""
    return ball - d.normalized() * (REST[f"toe3-1.{side}"][0] - REST[f"foot.{side}"][0]).length


def roll(side, ball, deg):
    """Foten ruller [deg] grader opp på fotballen, som er i [ball]. Gir ankelen og retningen på foten.
    0 grader er foten flatt i gulvet, så overgangen fra å stå flatt er helt jevn."""
    q = Quaternion(X, math.radians(deg))
    return ball + q @ (REST[f"foot.{side}"][0] - REST[f"toe3-1.{side}"][0]), q @ FOOT[side]


def flat_hand_part(side, z, k):
    """Fingrene mellom det de er nå (k = 0) og flatt mot underlaget i høyden [z] (k = 1)."""
    names = [f"finger{f}-{j}.{side}" for f in (1, 2, 3, 4, 5) for j in (1, 2, 3)]
    loose = {n: PB[n].matrix_basis.to_quaternion() for n in names}
    flat_hand(side, z)
    flat = {n: PB[n].matrix_basis.to_quaternion() for n in names}
    for n in names:
        PB[n].matrix_basis = loose[n].slerp(flat[n], k).to_matrix().to_4x4()
    upd()


def tiptoe(side, x, y, floor, lift, hint=Vector((0, -1, 0))):
    """Står på fotballen i (x, y) med hælen løftet [lift] (0..1)."""
    d = FOOT[side].lerp(Vector((0, -0.45, -0.89)), lift).normalized()
    ankle = on_ball(side, Vector((x, y, floor + 0.03)), d)
    for _ in range(3):
        leg(side, ankle, hint, foot_dir=d)
        low = max(floor + 0.023 - PB[f"toe{t}-1.{side}"].head.z for t in range(1, 6))
        if abs(low) < 0.0005:
            break
        ankle = ankle + Z * low
    toes_flat(side)


def soft(a, b, full, start=0.965, end=0.996):
    """Som [b], men aldri lenger fra [a] enn beinet eller armen rekker. Bremser mykt inn mot strak, så leddet ikke knekker til."""
    v = b - a
    d, d0, room = v.length, full * start, full * (end - start)
    return b if d <= d0 else a + v / d * (d0 + room * (1 - math.exp(-(d - d0) / room)))


def swing_leg(side, ankle, hint=Vector((0, -1, 0)), foot_dir=None):
    """Et bein i lufta: ankelen går mot [ankle] så langt beinet rekker."""
    leg(side, soft(PB[f"upperleg01.{side}"].head, ankle, sum(leg_lengths())), hint, foot_dir=foot_dir)


def curve(keys, s):
    """Myk kurve gjennom [(s, verdi), ...] uten å skyte over, og med null fart i endene (Fritsch-Carlson)."""
    if s <= keys[0][0]:
        return keys[0][1]
    n = len(keys)
    m = [(keys[i + 1][1] - keys[i][1]) / (keys[i + 1][0] - keys[i][0]) for i in range(n - 1)]
    t = [0.0] + [0.0 if m[i] * m[i + 1] <= 0 else 2 * m[i] * m[i + 1] / (m[i] + m[i + 1]) for i in range(n - 2)] + [0.0]
    for i in range(n - 1):
        (a, va), (b, vb) = keys[i], keys[i + 1]
        if s <= b:
            h = b - a
            u = (s - a) / h
            return (va * (1 + 2 * u) * (1 - u) ** 2 + vb * u * u * (3 - 2 * u) + h * u * (1 - u) * (t[i] * (1 - u) - t[i + 1] * u))
    return keys[-1][1]


def heel_up(side, d):
    """Hvor mye ankelen løftes når foten peker [d] og fotballen blir stående."""
    return on_ball(side, REST[f"toe3-1.{side}"][0], d).z - REST[f"foot.{side}"][0].z


def arms_down(out=0.10, fwd=0.02, curl=16):
    """Armene henger avslappet langs siden."""
    for side, sx in SIDES:
        l1, l2, _ = arm_lengths(side)
        free_arm(side, sx, shoulder(side) + V3(out * sx, -fwd, -1).normalized() * (l1 + l2) * 0.985, V3(0.4 * sx, 1, 0),
                 V3(0.02 * sx, -0.12, -1), V3(-sx, 0.1, 0), curl=curl)


def arms_front(deg, curl=12, spread=0.05):
    """Strake armer foran kroppen, løftet [deg] grader (0 = rett ned, 90 = rett fram)."""
    a = math.radians(deg)
    for side, sx in SIDES:
        l1, l2, _ = arm_lengths(side)
        d = V3(spread * sx * (1 - 2 * deg / 90), -math.sin(a), -math.cos(a)).normalized()
        free_arm(side, sx, shoulder(side) + d * (l1 + l2) * 0.985, V3(0.5 * sx, 0.6 * (1 - deg / 90), -deg / 90 - 0.1), d, V3(-sx, 0, 0),
                 curl=curl, girdle=0.5 * min(1, max(0, deg / 90)))


def forearm_grip(side, sx, elbow, d, n, r=HANDLE_R, **kw):
    """Grep når albuen er kjent: underarmen peker [d] fra [elbow], håndflata vender [n]. Overarmen må rekke albuen."""
    l1, l2, hand = arm_lengths(side)
    d, n = d.normalized(), n.normalized()
    c = elbow + d * (l2 + hand * HAND_IN) + n * (r + 0.016)
    return grip(side, sx, c, r, n, d, elbow - shoulder(side), **kw)


MAIN_BONE = [max(wmap[i].items(), key=lambda kv: kv[1])[0] if i in wmap else "root" for i in range(BODY_N)]
REST_XYZ = np.array([[*V[i], 1.0] for i in range(BODY_N)])


def cloud(skip=()):
    """Huden der kroppen er nå (tilnærmet: hvert punkt følger knokkelen som styrer det mest). Uten knoklene i [skip]."""
    out = []
    for b in set(MAIN_BONE):
        if not b.startswith(tuple(skip) or ("-",)):
            idx = [i for i in range(BODY_N) if MAIN_BONE[i] == b]
            out.append(REST_XYZ[idx] @ np.array(body_frame(b)).T)
    return np.concatenate(out)[:, :3]


HANDS = ("finger", "metacarpal", "wrist")


def wrap(a, b, out, off=0.014, skip=HANDS, n=48):
    """Stram strikk fra [a] til [b] som går utenpå kroppen på siden [out], i stedet for gjennom den."""
    pts = cloud(skip)
    L = (b - a).length
    u = (b - a) / L
    w = (out - u * out.dot(u)).normalized()
    v = u.cross(w)
    q = pts - np.array(a)
    qu, qv, qw = q @ np.array(u), q @ np.array(v), q @ np.array(w)
    near = (np.abs(qv) < 0.02) & (qw < 0.30)
    hull = [(0.0, 0.0)]
    for k in range(1, n + 1):
        t = L * k / n
        m = near & (np.abs(qu - t) < 0.012)
        p = (t, max(0.0, float(qw[m].max()) + off) if k < n and m.any() and 0.02 < t < L - 0.02 else 0.0)
        # Det konvekse omrisset: strikken strammes rett over alle fordypninger.
        while len(hull) > 1 and (hull[-1][1] - hull[-2][1]) * (p[0] - hull[-2][0]) <= (p[1] - hull[-2][1]) * (hull[-1][0] - hull[-2][0]):
            hull.pop()
        hull.append(p)
    return [a + u * t + w * h for t, h in hull]


def around(z, a0, a1, bone, off=0.010, n=30):
    """En strikk som ligger stramt rundt overkroppen i høyden [z], fra vinkel [a0] til [a1] (0 = venstre side,
    90 = ryggen, 180 = høyre side, 270 = brystet), der kroppen er nå."""
    F = body_frame(bone)
    c = cloud(("upperarm", "lowerarm") + HANDS)
    c = np.c_[c, np.ones(len(c))] @ np.array(F.inverted()).T
    c = c[np.abs(c[:, 2] - z) < 0.016]
    y0 = (c[:, 1].min() + c[:, 1].max()) / 2
    # Støttefunksjonen (hvor langt ut kroppen når i hver retning), glattet, gir en jevn, stram linje utenpå.
    t = np.radians(np.arange(360))
    raw = (np.outer(np.cos(t), c[:, 0]) + np.outer(np.sin(t), c[:, 1] - y0)).max(axis=1)
    ker = np.exp(-(np.arange(-27, 28) / 9.0) ** 2 / 2)
    ker /= ker.sum()

    def smooth(x):
        return np.convolve(np.r_[x[-27:], x, x[:27]], ker, "valid")

    h = smooth(np.maximum(raw, smooth(raw))) + off
    out = []
    for k in range(n + 1):
        d = int(round(a0 + (a1 - a0) * k / n)) % 360
        slope = (h[(d + 1) % 360] - h[d - 1]) / math.radians(2)
        out.append(F @ V3(h[d] * math.cos(t[d]) - slope * math.sin(t[d]), y0 + h[d] * math.sin(t[d]) + slope * math.cos(t[d]), z))
    return out


def hold_handles(cs, pulls, axes, length=0.125, gap=0.10):
    """Setter håndtakene i hendene. Gir løkkene fra håndtaket og ringen der strikken begynner, for hver side."""
    loops, rings = [], []
    for h, c, p, a in zip(HND, cs, pulls, axes):
        a = a.normalized()
        h.place(c, a, length)
        p = (p - a * p.dot(a)).normalized()
        ring = c + p * gap
        e = length / 2 - 0.004
        loops.append((0.55, [c + a * e, c + a * e * 0.9 + p * 0.03, ring, c - a * e * 0.9 + p * 0.03, c - a * e]))
        rings.append(ring)
    return loops, rings


def under_feet(y=-0.075):
    """Strikken under begge føttene, fra utsiden av venstre til utsiden av høyre."""
    z = FEET_Z + 0.006
    c = cloud()
    c = np.abs(c[(np.abs(c[:, 1] - y) < 0.03) & (c[:, 2] < FEET_Z + 0.05)])
    x = float(c[:, 0].max()) + 0.012
    return [V3(x, y, z + 0.022), V3(x - 0.010, y, z), V3(-x + 0.010, y, z), V3(-x, y, z + 0.022)]


# ---------------------------------------------------------------- armhevinger
def pushup(s, hand_h, feet_h, ball_y, low=0.17, w=0.30, tuck=0.75, f=None, reach=0.965, back=0.0):
    """Armheving med hendene i høyden [hand_h] og føttene i [feet_h]. Kroppen dreier om tærne; armene står vinkelrett
    på den øverst. [low]: hvor nær skulderen kommer hendene."""
    e = ease(s)
    l1, l2, _ = arm_lengths("L")
    full = (l1 + l2) * reach
    long = REST["upperarm01.L"][0].z - REST["foot.L"][0].z
    toe = Vector((0, -0.42, -0.9)).normalized()
    ankle_z = feet_h + 0.03 - toe.z * (REST["toe3-1.L"][0] - REST["foot.L"][0]).length
    want = hand_h + 0.034
    lo, hi = -0.5, 1.2
    for _ in range(40):
        mid = (lo + hi) / 2
        if ankle_z + long * math.sin(mid) - full * math.cos(mid) < want:
            lo = mid
        else:
            hi = mid
    top = lo
    ankle_y = ball_y - toe.y * (REST["toe3-1.L"][0] - REST["foot.L"][0]).length
    hand_y = ankle_y - long * math.cos(top) - full * math.sin(top) + back
    phi = top - (full - low) / long * e
    prone(ankle_z + long * math.sin(phi), ball_y, feet=feet_h, toe=toe)
    rot(PB["neck01"], X, -8)
    for side, sx in SIDES:
        free_arm(side, sx, V3(w * sx, hand_y, FEET_Z + want), V3(tuck * sx, 1, 0.35 + math.sin(top)),
                 f(sx) if f else V3(-0.05 * sx, -1, -0.05), V3(0, -0.05, -1), curl=0, girdle=0.3)
        flat_hand(side, FEET_Z + hand_h)
    return hand_y


def ex_pushup_incline(s):
    y = pushup(s, Bench.TOP, 0, 0.80, low=0.18, w=0.29)
    BENCH.place(0, y - 0.045 + 0.02, 1.0, across=True)
    return no_grip()


def ex_pushup_decline(s):
    y = pushup(s, 0, Bench.TOP, 0.98, low=0.175)
    BENCH.place(0, 1.02, 0.8, across=True)
    return no_grip()


def ex_pushup_diamond(s):
    pushup(s, 0, 0, 0.98, low=0.23, w=0.075, tuck=0.65, f=lambda sx: V3(-0.42 * sx, -1, -0.05), back=0.05)
    return no_grip()


def ex_pushup_archer(s):
    # Vide hender. Kroppen skyves over mot venstre arm, og høyre blir strak ut til siden.
    e = ease(s)
    l1, l2, _ = arm_lengths("L")
    w, wrist_h, x = 0.50, 0.034, REST["upperarm01.L"][0].x
    full = (l1 + l2) * 0.985
    h0 = math.sqrt(full ** 2 - (w - x) ** 2)
    h1 = 0.155
    shift = math.sqrt(full ** 2 - h1 ** 2) + x - w
    long = REST["upperarm01.L"][0].z - REST["foot.L"][0].z
    sx1 = shift * e
    # Høyre arm er strak hele veien: høyden følger av hvor langt kroppen er skjøvet.
    h = math.sqrt(max(full ** 2 - (w - x + sx1) ** 2, 0)) * 0.998
    prone(wrist_h + h, 0.98, yaw=math.degrees(math.asin(sx1 / long)))
    rot(PB["neck01"], X, -8)
    y = -0.44
    for side, sx in SIDES:
        hint = V3(0.9, 0.9, 0.6) if side == "L" else V3(-0.2, 1, 0.2)
        free_arm(side, sx, V3(w * sx, y, FEET_Z + wrist_h), hint, V3(0.35 * sx, -1, -0.05), V3(0, -0.05, -1), curl=0, girdle=0.3)
        flat_hand(side, FEET_Z)
    return no_grip()


def ex_pushup_band(s):
    ex_pushup(s)
    # Strikken går fra under hendene, bak armene og over øvre del av ryggen.
    back = around(0.60, 24, 156, "spine01", off=0.012)
    ends = []
    for (side, sx), top in zip(SIDES, (back[0], back[-1])):
        p = palm_center(side)
        under = [V3(p.x - 0.045 * sx, p.y + 0.01, FEET_Z + 0.006), V3(p.x + 0.045 * sx, p.y + 0.02, FEET_Z + 0.006)]
        ends.append(under + wrap(V3(p.x + 0.050 * sx, p.y + 0.035, FEET_Z + 0.012), top, Y + Z * 0.3))
    BAND.place(ends[0] + back[1:] + ends[1][::-1][1:])
    return no_grip()


def ex_pike_pushup(s):
    # Hofta høyt, hodet ned mot gulvet mellom hendene.
    e = ease(s)
    l1, l2, _ = arm_lengths("L")
    a0, a1 = math.radians(60), math.radians(66)
    hand = V3(0, -0.50, FEET_Z + 0.034)
    sh0 = hand + V3(0, math.cos(a0), math.sin(a0)) * (l1 + l2) * 0.95
    sh1 = hand + V3(0, 0.12, 0.345)
    sh = sh0.lerp(sh1, e)
    a = a0 + (a1 - a0) * e
    rot(PB["root"], X, 90 + math.degrees(a), Vector((0, 0, 0)))
    now = (shoulder("L") + shoulder("R")) / 2
    move_root(sh - now)
    rot(PB["neck01"], X, 14 - 26 * e)
    for side, sx in SIDES:
        tiptoe(side, 0.11 * sx, 0.44, FEET_Z, 0.75, V3(0, -1, -0.5))
    for side, sx in SIDES:
        free_arm(side, sx, V3(0.27 * sx, hand.y, hand.z), V3(0.8 * sx, 0.9, 0.2), V3(-0.08 * sx, -1, -0.05), V3(0, -0.05, -1), curl=0, girdle=0.4)
        flat_hand(side, FEET_Z)
    return no_grip()


# ---------------------------------------------------------------- press og armer
def floor_legs(y=-0.40, w=0.17):
    for side, sx in SIDES:
        leg(side, V3(w * sx, y, ankle_rest(side).z), V3(0.05 * sx, -0.6, 1), foot_dir=V3(0.10 * sx, -0.9, -0.42))


def floor_press(s, sides):
    # Starter med strake armer; ytterstillingen er albuene i gulvet.
    e = ease(s)
    supine(0)
    floor_legs()
    used = []
    for (side, sx), db in zip(SIDES, DB):
        if side not in sides:
            continue
        l1, l2, hand = arm_lengths(side)
        sh = shoulder(side)
        top = V3(0.19 * sx, sh.y - 0.02, sh.z + (l1 + l2 + hand * 0.5) * 0.985)
        ez = FEET_Z + 0.062
        flat = math.sqrt(l1 ** 2 - (sh.z - ez) ** 2)
        a = math.radians(52)
        elbow = V3(sh.x + flat * math.sin(a) * sx, sh.y - flat * math.cos(a), ez)
        low = elbow + V3(-0.02 * sx, 0, l2 + hand * HAND_IN) + V3(0, -1, 0.1) * (HANDLE_R + 0.016)
        c = top.lerp(low, e) + X * 0.03 * sx * math.sin(math.pi * e)
        at = grip(side, sx, c, HANDLE_R, V3(0, -1, 0.1), V3(0, -0.1, 1), V3(0.8 * sx, -0.62, -0.6), girdle=0.3)
        db.place(at, X)
        used.append(db)
    return used


def ex_db_floor_press(s):
    return floor_press(s, "LR")


def ex_db_floor_press_1arm(s):
    used = floor_press(s, "L")
    free_arm("R", -1, V3(-0.62, shoulder("R").y - 0.34, FEET_Z + 0.034), V3(-0.5, 0.6, 0.5), V3(-1, -0.8, -0.04), V3(0, 0, -1), curl=0)
    flat_hand("R", FEET_Z)
    return only("L", used)


def split_stance(e=0.0):
    """Liten gangstilling med venstre fot fram."""
    move_root(V3(0, 0.02, -0.022))
    leg("L", ankle_rest("L") + V3(0, -0.13, 0), FWD)
    tiptoe("R", ankle_rest("R").x - 0.02, 0.14, FEET_Z, 0.35)


def ex_band_press(s):
    e = ease(s)
    split_stance()
    lean(4, head=1)
    cs = []
    for side, sx in SIDES:
        l1, l2, hand = arm_lengths(side)
        sh = shoulder(side)
        low = V3(0.29 * sx, sh.y - 0.17, sh.z - 0.085)
        high = V3(0.13 * sx, sh.y - math.sqrt(((l1 + l2 + hand * 0.5) * 1.0) ** 2 - 0.09 ** 2) - 0.02, sh.z - 0.05)
        c = low.lerp(high, e)
        cs.append(grip(side, sx, c, Handle.R, V3(0, -0.08, -1), V3(-0.05 * sx, -1, -0.08), V3(1.0 * sx, 0.5, -0.45), girdle=0.5))
    back = around(0.60, 8, 172, "spine01", off=0.012)
    loops, rings = hold_handles(cs, [back[0] - cs[0], back[-1] - cs[1]], [X, X], gap=0.085)
    BAND.place([rings[0]] + back + [rings[1]], *loops)
    return only("LR", list(HND))


def ex_band_lateral_raise(s):
    e = ease(s)
    cs, axes = [], []
    for side, sx in SIDES:
        leg(side, ankle_rest(side), FWD)
        l1, l2, hand = arm_lengths(side)
        a = math.radians(14 + 74 * e)
        d = V3(sx * math.sin(a), -0.10, -math.cos(a)).normalized()
        n = V3(-sx * math.cos(a), 0, -math.sin(a))
        cs.append(grip(side, sx, shoulder(side) + d * (l1 + l2 + hand * 0.5) * 0.95, Handle.R, n, d, V3(0, 0.6, 0.4)))
        axes.append(Y)
    ft = under_feet()
    loops, rings = hold_handles(cs, [ft[0] - cs[0], ft[-1] - cs[1]], axes, gap=0.09)
    BAND.place([rings[0]] + ft + [rings[1]], *loops)
    return only("LR", list(HND))


def ex_db_triceps_ext(s):
    # Én manual med begge hendene rundt det øverste hodet. Overarmene står stille, underarmene senkes bak hodet.
    e = ease(s)
    lean(-3, head=0.6)
    got = []
    F = body_frame("spine01")
    for side, sx in SIDES:
        l1, l2, hand = arm_lengths(side)
        # Albuene peker fram og opp; underarmene går fra nesten rett opp til bak hodet.
        th = math.radians(12 + 98 * e)
        up = V3(-0.10 * sx, -0.22, 1).normalized()
        sh = shoulder(side) + V3(-0.02 * sx, 0.0, 0.055)
        elbow = sh + up * l1
        d = V3(0, math.sin(th), math.cos(th))
        c = elbow + d * (l2 + hand * 0.5)
        c.x = 0.0
        got.append((side, sx, c, d, elbow - sh))
    c = (got[0][2] + got[1][2]) / 2
    d = got[0][3]
    axis = V3(0, 0.25 * e, 1).normalized()       # manualen henger omtrent rett ned
    at = []
    for side, sx, _, _, h in got:
        at.append(grip(side, sx, c, HEAD_R * 0.93, V3(-sx, 0, 0), (d + Z * 0.7).normalized(), h + X * 0.05 * sx, twist=0, lift=h))
    mid = (at[0] + at[1]) / 2
    DB[0].place(mid - axis * (DB_OFF - 0.012), axis)
    THUMB.clear()
    return [DB[0]]


def ex_band_triceps_pushdown(s):
    e = ease(s)
    lean(9, head=0.7)
    move_root(V3(0, 0.03, -0.012))
    bar = V3(0, -0.52, FEET_Z + 2.12)
    PULLBAR.place(bar, X)
    cs, axes = [], []
    th = math.radians(112 - 99 * e)
    for side, sx in SIDES:
        leg(side, ankle_rest(side), FWD)
        l1, l2, hand = arm_lengths(side)
        elbow = shoulder(side) + V3(0.10 * sx, -0.04, -1).normalized() * l1
        d = V3(-0.22 * sx * (1 - 0.6 * e), -math.sin(th), -math.cos(th))
        n = V3(0, math.cos(th), -math.sin(th))
        cs.append(forearm_grip(side, sx, elbow, d, n, Handle.R))
        axes.append(X)
    loops, rings = hold_handles(cs, [bar - c for c in cs], axes, gap=0.085)
    over = [bar + V3(0.028, 0.004, -0.012), bar + V3(0.026, 0, BAR_R + 0.008), bar + V3(-0.026, 0, BAR_R + 0.008), bar + V3(-0.028, 0.004, -0.012)]
    BAND.place([rings[0]] + over + [rings[1]], *loops)
    return only("LR", list(HND))


# ---------------------------------------------------------------- tverrligger
def ex_chinup(s):
    return pull(ease(s), w=0.20, under=True)


def ex_pullup_band_assist(s):
    # Strikken henger fra stanga og går under høyre fot, med bøyd kne.
    e = ease(s)
    box = {}

    def legs():
        F = body_frame("root")
        leg("L", F @ (ankle_rest("L") + V3(-0.07, 0.07, 0.03)), FWD, foot_dir=V3(0, -0.55, -0.85))
        # Strakt bein litt foran kroppen, så strikken går fri foran låret.
        ankle = PB["upperleg01.R"].head + V3(0.045, -0.23, -0.915)
        leg("R", ankle, V3(-0.05, -1, 0), foot_dir=V3(0, -0.96, -0.28))
        box["f"] = PB["foot.R"].head.lerp(PB["foot.R"].tail, 0.62)
    used = pull(e, legs=legs)
    bar, f = used[0].c, box["f"]
    x, z = f.x, f.z - 0.062
    over = [bar + V3(x + 0.055, 0.0, -0.01), bar + V3(x + 0.053, 0, BAR_R + 0.008), bar + V3(x - 0.053, 0, BAR_R + 0.008), bar + V3(x - 0.055, 0, -0.01)]
    under = [V3(x + 0.055, f.y, f.z - 0.005), V3(x + 0.045, f.y, z), V3(x - 0.045, f.y, z), V3(x - 0.055, f.y, f.z - 0.005)]
    sides = [wrap(over[i], under[i], FWD, skip=HANDS + ("lowerarm", "foot", "toe")) for i in (0, 3)]
    BAND.place(sides[0][::-1] + over[1:3] + sides[1] + under[::-1][1:])
    return used


def ex_negative_pullup(s):
    return pull(1 - ease(s))


def straight_legs(back=0.0):
    def legs():
        F = body_frame("root")
        for side, sx in SIDES:
            leg(side, F @ (ankle_rest(side) + V3(-0.06 * sx, back, 0.012)), FWD, foot_dir=V3(0, -0.5, -0.87))
    return legs


def ex_dead_hang(s):
    # Holdøvelse: bare en rolig pust og skulderbladene så vidt ned.
    return pull(0.035 * ease(s), w=0.30, legs=straight_legs(0.03), bar_h=2.47)


def ex_hanging_knee_raise(s):
    e = ease(s)

    def legs():
        rot(PB["root"], X, -12 * e, (shoulder("L") + shoulder("R")) / 2)
        l1, l2 = leg_lengths()
        for side, sx in SIDES:
            hip = PB[f"upperleg01.{side}"].head.copy()
            a, b = math.radians(6 + 102 * e), math.radians(-4 - 6 * e)
            knee = hip + V3(0, -math.sin(a), -math.cos(a)) * l1
            ankle = knee + V3(-0.03 * sx * (1 - e), -math.sin(b), -math.cos(b)) * l2
            leg(side, ankle, (knee - hip) + FWD * 0.2, foot_dir=V3(0, -0.72, -0.69))
    return pull(0.04, w=0.28, legs=legs, bar_h=2.47)


def ex_hanging_leg_raise(s):
    e = ease(s)

    def legs():
        rot(PB["root"], X, -16 * e, (shoulder("L") + shoulder("R")) / 2)
        l1, l2 = leg_lengths()
        for side, sx in SIDES:
            hip = PB[f"upperleg01.{side}"].head.copy()
            a = math.radians(3 + 95 * e)
            d = V3(-0.03 * sx, -math.sin(a), -math.cos(a)).normalized()
            leg(side, hip + d * (l1 + l2) * 0.992, V3(0, -math.cos(a), math.sin(a)), foot_dir=(d + V3(0, -0.6 * math.cos(a), 0.6 * math.sin(a))))
    return pull(0.04, w=0.28, legs=legs, bar_h=2.47)


# ---------------------------------------------------------------- roing og drag
def ex_db_row_bent(s):
    # Bøyd i hofta, høyre hånd støtter på låret, venstre ror mot hofta.
    e = ease(s)
    move_root(V3(0, 0.19, -0.085))
    lean(58, spread=(1.04, -0.04, 0.0), head=0.4)
    leg("L", ankle_rest("L") + V3(0.03, 0.10, 0), V3(0.05, -1, 0))
    leg("R", ankle_rest("R") + V3(-0.03, -0.12, 0), V3(-0.08, -1, 0))
    hip, knee = PB["upperleg01.R"].head.copy(), PB["lowerleg01.R"].head.copy()
    t = (knee - hip).normalized()
    up = (V3(0, -0.35, 1) - t * V3(0, -0.35, 1).dot(t)).normalized()
    free_arm("R", -1, knee - t * 0.13 + up * 0.105 + X * 0.0, V3(-1, 0.5, 0.2), (t * 1 + X * 0.15 - up * 0.2), -up - t * 0.2, curl=11)
    l1, l2, hand = arm_lengths("L")
    sh = shoulder("L")
    low = sh + V3(0.02, -0.02, -(l1 + l2 + hand * 0.5) * 0.985)
    top = V3(sh.x + 0.075, sh.y + 0.24, sh.z - 0.20)
    c = low.lerp(top, e) + X * 0.03 * math.sin(math.pi * e)
    at = grip("L", 1, c, HANDLE_R, V3(-1, 0, 0), V3(0, -0.15 * e, -1), V3(0.15, 0.7, 0.8), girdle=0.3 * e)
    DB[0].place(at, V3(0, 1, -0.1 * e))
    return only("L", [DB[0]])


def ex_kb_row(s):
    ex_db_row(s)
    DB[0].show(False)
    KB.place(DB[0].c, V3(0, 0.0, 1), Y)
    return only("L", [KB])


def ex_band_row(s):
    # Sitter på gulvet med strikken rundt føttene.
    e = ease(s)
    torso(V3(0, 0.36, FEET_Z + 0.070), 14 - 22 * e)
    rot(PB["neck01"], X, -10 + 16 * e)
    l1, l2 = leg_lengths()
    foot = []
    for side, sx in SIDES:
        hip = PB[f"upperleg01.{side}"].head.copy()
        ankle = V3(0.10 * sx, hip.y - (l1 + l2) * 0.972, FEET_Z + 0.068)
        leg(side, ankle, V3(0.05 * sx, 0, 1), foot_dir=TOES_UP)
        foot.append(PB[f"foot.{side}"].head.lerp(PB[f"foot.{side}"].tail, 0.55))
    cs = []
    F = body_frame("spine01")
    for side, sx in SIDES:
        a1, a2, hand = arm_lengths(side)
        sh = shoulder(side)
        far = sh + (V3(0.10 * sx, foot[0].y, foot[0].z + 0.18) - sh).normalized() * (a1 + a2 + hand * 0.5) * 0.985
        near = F @ V3(0.235 * sx, -0.10, 0.42)
        c = far.lerp(near, e)
        d = (V3(0.13 * sx, foot[0].y, foot[0].z) - c).normalized().lerp(FWD, 0.35 * e)
        cs.append(grip(side, sx, c, Handle.R, V3(-sx, 0, 0), d, V3(0.35 * sx, 0.6, -0.5), girdle=0.4 * (1 - e)))
    y = foot[0].y - 0.062
    fz = foot[0].z
    ends = [V3(0.155, y + 0.03, fz + 0.01), V3(-0.155, y + 0.03, fz + 0.01)]
    loops, rings = hold_handles(cs, [p - c for p, c in zip(ends, cs)], [Z, Z], gap=0.085)
    BAND.place([rings[0], ends[0], V3(0.14, y, fz), V3(-0.14, y, fz), ends[1], rings[1]], *loops)
    return only("LR", list(HND))


def kneel(y=0.10, w=0.12, pitch=0.0, sit=0.0):
    """Står på knærne: leggene bakover på gulvet."""
    l1, l2 = leg_lengths()
    torso(V3(0, y, FEET_Z + 0.062 + l1 * 0.999), pitch)
    for side, sx in SIDES:
        leg(side, V3(w * sx, y - 0.01 + l2 * 0.996, FEET_Z + 0.078), V3(0, -1, -0.8), foot_dir=V3(0, 0.98, -0.13))


def ex_band_pulldown(s):
    e = ease(s)
    kneel(0.14, pitch=2 - 8 * e)
    bar = V3(0, -0.20, FEET_Z + 1.98)
    PULLBAR.place(bar, X)
    cs = []
    for side, sx in SIDES:
        l1, l2, hand = arm_lengths(side)
        sh = shoulder(side)
        d = (V3(0.17 * sx, bar.y, bar.z) - sh).normalized()
        high = sh + d * (l1 + l2 + hand * 0.5) * 1.02
        low = V3(0.27 * sx, sh.y - 0.15, sh.z - 0.03)
        c = high.lerp(low, e)
        a = math.radians(160 - 115 * e)
        cs.append(grip(side, sx, c, Handle.R, V3(0, -1, 0.1), (V3(0.05 * sx, bar.y, bar.z) - c).normalized().lerp(Z, 0.5),
                       V3(sx, -0.1 + 0.3 * e, -0.9), lift=V3(sx * math.sin(a), -0.15, -math.cos(a))))
    tops = [bar + V3(0.10 * sx, 0.004, -0.012) for _, sx in SIDES]
    loops, rings = hold_handles(cs, [t - c for t, c in zip(tops, cs)], [X, X], gap=0.085)
    over = [tops[0], bar + V3(0.096, 0, BAR_R + 0.008), bar + V3(-0.096, 0, BAR_R + 0.008), tops[1]]
    BAND.place([rings[0]] + over + [rings[1]], *loops)
    return only("LR", list(HND))


def ex_band_face_pull(s):
    e = ease(s)
    split_stance()
    lean(-3, head=0.8)
    anchor = POST.place(0, -1.12, 1.72)
    cs, axes = [], []
    for side, sx in SIDES:
        l1, l2, hand = arm_lengths(side)
        sh = shoulder(side)
        far = sh + (V3(0.05 * sx, anchor.y, anchor.z) - sh).normalized() * (l1 + l2 + hand * 0.5) * 1.0
        near = V3(0.265 * sx, sh.y - 0.115, sh.z + 0.185)       # ved ørene, albuene høyt ut til siden
        c = far.lerp(near, e) + X * 0.04 * sx * math.sin(math.pi * e)
        f = V3(-0.10 * sx, -1, 0.15).lerp(V3(-0.50 * sx, -0.55, 0.62), e)
        n = V3(0, -0.1, -1).lerp(V3(-0.25 * sx, -0.75, -0.65), e)
        a = math.radians(80)
        cs.append(grip(side, sx, c, Handle.R, n, f, V3(sx, 0.45, 0.05 - 0.15 * (1 - e)), girdle=0.8, twist=20 * e))
        axes.append(n.normalized().cross(f.normalized()))
    loops, rings = hold_handles(cs, [anchor - c for c in cs], axes, gap=0.085)
    a = anchor + Y * 0.032
    BAND.place([rings[0], a + X * 0.006, a - X * 0.006, rings[1]], *loops)
    return only("LR", list(HND))


def ex_trx_row(s):
    # Lener seg bakover med hælene i gulvet og strak kropp. Slyngene er like lange hele tiden.
    e = ease(s)
    l1, l2, hand = arm_lengths("L")
    A = V3(0, -0.42, FEET_Z + 2.05)
    heel = V3(0, -0.52, FEET_Z + 0.088)
    long = REST["upperarm01.L"][0].z - REST["foot.L"][0].z

    def sh_at(psi):
        return heel + V3(0, math.sin(psi), math.cos(psi)) * long

    x = REST["upperarm01.L"][0].x
    psi0 = math.radians(52)
    reach = (l1 + l2 + hand * 0.5) * 0.99
    rope = (A - sh_at(psi0) - X * x).length - reach

    def near(psi):
        # Hendene ved nedre ribbein på siden av kroppen.
        u, f = V3(0, math.sin(psi), math.cos(psi)), V3(0, -math.cos(psi), math.sin(psi))
        return sh_at(psi) - u * 0.30 + f * 0.11 + X * 0.235

    lo, hi = math.radians(8), psi0
    for _ in range(40):
        mid = (lo + hi) / 2
        if (A - near(mid)).length < rope:
            lo = mid
        else:
            hi = mid
    psi = psi0 + (lo - psi0) * e
    rot(PB["root"], X, -math.degrees(psi), Vector((0, 0, 0)))
    F = body_frame("root")
    move_root(heel - F @ V3(0, REST["foot.L"][0].y, REST["foot.L"][0].z))
    rot(PB["neck01"], X, 10)
    for side, sx in SIDES:
        leg(side, heel + X * 0.10 * sx, F.to_3x3() @ FWD, foot_dir=FOOT[side].lerp(TOES_UP, 0.45))
    cs, ends = [], []
    for side, sx in SIDES:
        sh = shoulder(side)
        nr = near(psi); nr.x = 0.235 * sx
        T = sh.lerp(nr, e)
        c = A + (T - A).normalized() * rope
        d = (A - c).normalized()
        cs.append(grip(side, sx, c, Handle.R, V3(-sx, 0, 0), d.lerp(FWD, 0.25 * e), V3(0.35 * sx, 0.6, -0.9), girdle=0.35 * (1 - e)))
        ends.append(d)
    F3 = [d.cross(X) for d in ends]
    loops, rings = hold_handles(cs, ends, F3, gap=0.13)
    PULLBAR.place(A + Z * (BAR_R + 0.006), X)
    STRAP.place([rings[0], A + X * 0.012], [rings[1], A - X * 0.012], *loops)
    return only("LR", list(HND))


def ex_table_row(s):
    # Ligger under bordet med hælene i gulvet og drar brystet opp mot kanten.
    e = ease(s)
    l1, l2, hand = arm_lengths("L")
    long = REST["upperarm01.L"][0].z - REST["foot.L"][0].z
    heel_z = 0.062
    edge_z = Table.TOP - Table.T / 2
    w, x = 0.27, REST["upperarm01.L"][0].x
    reach = math.sqrt(((l1 + l2 + hand * 0.5) * 0.985) ** 2 - (w - x) ** 2)
    out = 0.17                                  # skuldrene utenfor kanten nederst
    h0 = edge_z - math.sqrt(reach ** 2 - out ** 2)
    phi = math.asin((h0 - heel_z) / long)
    phi = phi + (math.asin((edge_z - 0.165 - heel_z) / long) - phi) * e
    edge_y = 0.32
    heel_y = edge_y + out - long * math.cos(math.asin((h0 - heel_z) / long))
    rot(PB["root"], X, -90 + math.degrees(phi), Vector((0, 0, 0)))
    F = body_frame("root")
    heel = V3(0, heel_y, FEET_Z + heel_z)
    move_root(heel - F @ V3(0, REST["foot.L"][0].y, REST["foot.L"][0].z))
    rot(PB["neck01"], X, 10)
    for side, sx in SIDES:
        leg(side, heel + X * 0.09 * sx, F.to_3x3() @ FWD, foot_dir=TOES_UP)
    TABLE.place(edge_y)
    for side, sx in SIDES:
        c = V3(w * sx, edge_y - Table.T / 2, FEET_Z + edge_z)
        grip(side, sx, c, Table.T / 2, V3(0, -1, 0.1), V3(0, 0.15 - 0.25 * e, 1), V3(0.75 * sx, 0.6, -0.8), girdle=0.3)
    return only("LR", [TABLE])


def ex_band_curl(s):
    e = ease(s)
    cs = []
    for side, sx in SIDES:
        leg(side, ankle_rest(side), FWD)
        l1, l2, hand = arm_lengths(side)
        elbow = shoulder(side) + V3(0.28 * sx, 0.0, -1.0).normalized() * l1
        th = math.radians(12 + 126 * e)
        cs.append(forearm_grip(side, sx, elbow, V3(0.03 * sx, -math.sin(th), -math.cos(th)), V3(0, -math.cos(th), math.sin(th)), Handle.R))
    ft = under_feet(-0.10)
    loops, rings = hold_handles(cs, [ft[0] - cs[0], ft[-1] - cs[1]], [X, X], gap=0.085)
    BAND.place([rings[0]] + ft + [rings[1]], *loops)
    return only("LR", list(HND))


def ex_superman(s):
    # Ligger på magen; armer, bryst og bein løftes samtidig.
    e = ease(s)
    torso(V3(0, 0.12, FEET_Z + 0.140), 90)
    rot(PB["spine05"], X, -3 - 6 * e)
    rot(PB["spine03"], X, -9 * e)
    rot(PB["spine01"], X, 2 - 9 * e)
    rot(PB["neck01"], X, -14 - 6 * e)
    l1, l2 = leg_lengths()
    for side, sx in SIDES:
        hip = PB[f"upperleg01.{side}"].head.copy()
        a = math.radians(-2.2 + 15.2 * e)
        d = V3(0.05 * sx, math.cos(a), math.sin(a)).normalized()
        leg(side, hip + d * (l1 + l2) * 0.994, V3(0, 0, -1), foot_dir=V3(0, 0.98, -0.12 + 0.10 * e))
    for side, sx in SIDES:
        a1, a2, _ = arm_lengths(side)
        sh = shoulder(side)
        low = V3(0.27 * sx, 0, FEET_Z + 0.036)
        low.y = sh.y - math.sqrt(((a1 + a2) * 1.02) ** 2 - (low.z - sh.z) ** 2 - (low.x - sh.x) ** 2)
        high = sh + V3(0.12 * sx, -1, 0.22).normalized() * (a1 + a2) * 1.02
        free_arm(side, sx, low.lerp(high, e), V3(sx, 0, 0.3), V3(0, -1, 0.34 * e - 0.04), V3(0, 0, -1), curl=0, girdle=0.8)
        if e < 0.02:
            flat_hand(side, FEET_Z)
        else:
            relaxed_hand(side, sx, 5 * min(1, e * 3))
    return no_grip()


# ---------------------------------------------------------------- bein
def squat(e, depth=0.47, w=0.02, tilt=36, back=0.17, knees=0.32, rise=0.0):
    move_root(V3(0, back * e, -0.012 - depth * e + rise))
    lean(tilt * e, spread=(0.8, 0.15, 0.05), head=0.75)


def ex_jump_squat(s):
    # Fra bunnen av knebøyet og opp i lufta. Bakken forlates med strake bein, på tærne.
    off, peak = 0.40, 0.25                           # når han letter, og hvor høyt
    up = roll("L", REST["toe3-1.L"][0], 42)[0].z - REST["foot.L"][0].z - 0.012
    k = 2 * peak / (1 - off)                         # farten når han letter
    if s < off:
        u = s / off
        z = -0.46 * (1 + 2 * u) * (1 - u) ** 2 + up * u * u * (3 - 2 * u) - off * k * u * u * (1 - u)
    else:
        z = up + peak * (1 - ((1 - s) / (1 - off)) ** 2)
    e = 1 - ease(ramp(s, 0.0, 0.42))
    move_root(V3(0, 0.17 * e, z))
    lean(36 * e, spread=(0.8, 0.15, 0.05), head=0.75)
    push, h = ease(ramp(s, 0.14, off)), max(0.0, z - up) if s > off else 0.0
    for side, sx in SIDES:
        ankle, d = roll(side, REST[f"toe3-1.{side}"][0] + V3(0.02 * sx, 0, h), 42 * push)
        swing_leg(side, ankle, V3(0.32 * sx * e, -1, 0), foot_dir=d)
        if s <= off and push > 0:
            toes_flat(side, min(1, push * 4))
    # Armene svinger ned og bak i hoppet.
    arms_front(curve([(0, 66), (0.45, -8), (1, -22)], s))
    return no_grip()


BOX_H = 0.42


def ex_box_jump(s):
    # Satser fra bøyde knær, trekker beina opp i lufta og lander mykt midt på kassa.
    front = -0.42                                       # kanten på kassa
    y = curve([(0, 0.28), (0.24, 0.07), (0.42, -0.14), (0.58, -0.38), (0.78, -0.60), (1, -0.58)], s)
    z = curve([(0, -0.36), (0.24, 0.07), (0.42, 0.26), (0.56, 0.31), (0.78, 0.23), (1, 0.12)], s)
    move_root(V3(0, y, z))
    lean(curve([(0, 44), (0.24, 8), (0.5, 26), (0.78, 32), (1, 38)], s), spread=(0.8, 0.15, 0.05), head=0.75)
    fy = curve([(0, 0.12), (0.25, 0.12), (0.46, -0.20), (0.62, -0.50), (0.78, -0.72), (1, -0.72)], s)
    fz = curve([(0, 0), (0.25, 0), (0.46, 0.49), (0.60, 0.53), (0.80, BOX_H), (1, BOX_H)], s)
    point = curve([(0, 0), (0.08, 0), (0.26, 1), (0.46, 0.05), (0.8, 0), (1, 0)], s)
    e = 1 - ease(ramp(s, 0.0, 0.22)) + ease(ramp(s, 0.25, 0.6))
    for side, sx in SIDES:
        r, ball = ankle_rest(side), REST[f"toe3-1.{side}"][0]
        d = FOOT[side].lerp(V3(0, -0.42, -0.90), point).normalized()
        ankle = on_ball(side, V3(ball.x + 0.03 * sx, ball.y + fy, FEET_Z + 0.03 + fz), d) if point > 0 else V3(r.x + 0.03 * sx, r.y + fy, r.z + fz)
        if point <= 0.05:
            ankle = ankle.lerp(V3(r.x + 0.03 * sx, r.y + fy, r.z + fz), 1 - point / 0.05)
        swing_leg(side, ankle, V3(0.28 * sx * e, -1, 0.1), foot_dir=d)
        if s <= 0.25 and point > 0:
            toes_flat(side, min(1, point * 4))
    BOX.place(0, front - 0.29, (0.62, 0.58, BOX_H))
    arms_front(curve([(0, -34), (0.26, 104), (0.5, 84), (0.78, 58), (1, 62)], s))
    return no_grip()


def ex_pistol_box(s):
    # Ett bein: setter seg rolig ned på kassa med det andre beinet strakt fram.
    e = ease(s)
    l1, l2 = leg_lengths()
    seat = 0.44
    hip0, hip1 = V3(-0.055, 0.02, hips().z - 0.012), V3(-0.055, 0.33, FEET_Z + seat + 0.105)
    hip = hip0.lerp(hip1, e) + Y * 0.05 * math.sin(math.pi * e)
    torso(hip, 0)
    lean(6 + 34 * math.sin(math.pi * min(1, e * 0.62)), spread=(0.85, 0.12, 0.03), head=0.8)
    leg("L", ankle_rest("L") + V3(-0.075, 0, 0), V3(0.12 * e, -1, 0))
    hr = PB["upperleg01.R"].head.copy()
    a = math.radians(24 + 50 * e)
    d = V3(-0.05, -math.sin(a), -math.cos(a)).normalized()
    leg("R", hr + d * (l1 + l2) * 0.985, V3(0, -math.cos(a), math.sin(a)), foot_dir=(d + V3(0, -math.cos(a), math.sin(a)) * 1.1))
    arms_front(20 + 62 * e)
    BOX.place(0, 0.33 + 0.03 + 0.20 - 0.06, (0.60, 0.46, seat))
    return no_grip()


def ex_band_squat(s):
    # Står på strikken og holder den ved skuldrene.
    e = ease(s)
    squat(e, depth=0.46, tilt=30, back=0.17)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.05 * sx, V3(0.30 * sx * e, -1, 0))
    F = body_frame("spine01")
    D = F.to_3x3()
    cs, axes = [], []
    for side, sx in SIDES:
        n, f = D @ V3(-0.25 * sx, 0.95, 0.1), D @ V3(-0.12 * sx, 0.12, 1)
        cs.append(grip(side, sx, F @ V3(0.265 * sx, -0.115, 0.80), Handle.R, n, f, D @ V3(0.45 * sx, -0.6, -1), girdle=0.2))
        axes.append(X)
    ft = under_feet()
    # Strikken går fra hendene ned på utsiden av armene og knærne til føttene.
    ends = (ft[0], ft[-1])
    loops, rings = hold_handles(cs, [V3(0.45 * sx, 0.25, -1) for _, sx in SIDES], axes, gap=0.085)
    legs = [wrap(ring, f, X * sx, skip=HANDS + ("foot", "toe")) for (_, sx), ring, f in zip(SIDES, rings, ends)]
    BAND.place(legs[0] + ft[1:3] + legs[1][::-1], *loops)
    return only("LR", list(HND))


def ex_wall_sit(s):
    # Holdøvelse: ryggen mot veggen, knærne 90 grader. Bare en rolig pust.
    e = ease(s)
    l1, l2 = leg_lengths()
    hip = V3(0, 0.26, FEET_Z + ANKLE_H + l2 - 0.015)
    torso(hip, 0)
    rot(PB["spine03"], X, -1.2 * e)
    rot(PB["neck01"], X, 1.0 * e)
    for side, sx in SIDES:
        leg(side, V3(0.13 * sx, PB[f"upperleg01.{side}"].head.y - l1 * 0.99, ankle_rest(side).z), V3(0.05 * sx, -1, 0.6))
    wall = max((body_frame(b) @ V3(0, back_y(z), z)).y for z, b in BACK_POINTS[1:])
    WALL.place(0, wall - 0.003 + 0.03, (1.25, 0.06, 1.72))
    for side, sx in SIDES:
        a1, a2, _ = arm_lengths(side)
        sh = shoulder(side)
        free_arm(side, sx, V3(0.33 * sx, wall - 0.045, sh.z - 0.53), V3(sx, 0.1, 0), V3(0.05 * sx, 0, -1), V3(0, 1, 0), curl=4)
    return no_grip()


STEP_H = 0.36


def ex_step_up(s):
    # Venstre fot på kassa hele tiden. Kroppen løftes med det beinet, og høyre fot settes ved siden av.
    front = -0.10
    top = FEET_Z + STEP_H
    foot = V3(ankle_rest("L").x, front - 0.17, 0)
    go = ease(ramp(s, 0.0, 0.92))
    lift = ease(ramp(s, 0.04, 0.95))
    r = ankle_rest("L")
    hip0 = V3(0, 0.085, hips().z - 0.045)
    hip1 = V3(0, foot.y - r.y, hips().z + STEP_H - 0.020)
    y = hip0.y + (hip1.y - hip0.y) * ease(ramp(s, 0, 0.72))
    torso(V3(0, y, hip0.z + (hip1.z - hip0.z) * lift), 0)
    lean(20 * (1 - ease(ramp(s, 0.25, 1.0))) + 1, spread=(0.9, 0.1, 0), head=0.8)
    leg("L", V3(foot.x, foot.y, r.z + STEP_H), V3(0.06, -1, 0))
    # Høyre fot: fraspark, løftes foran kanten, over og ned.
    m = ramp(s, 0.18, 0.94)
    ry = 0.36 + (foot.y - 0.36) * ease(ramp(m, 0.15, 0.92))
    rz = STEP_H * ease(ramp(m, 0.0, 0.62)) + 0.13 * math.sin(math.pi * m) ** 1.5
    heel = (1 - ease(ramp(s, 0.0, 0.55))) * 0.55 + 0.55 * math.sin(math.pi * ramp(s, 0.0, 0.8)) ** 2
    d = FOOT["R"].lerp(V3(0, -0.5, -0.87), min(1, heel)).normalized()
    if s < 0.18:
        tiptoe("R", -r.x, 0.36 + (REST["toe3-1.R"][0].y - ankle_rest("R").y), FEET_Z, min(1, heel), V3(0, -1, 0))
    else:
        base = on_ball("R", V3(-r.x, ry + (REST["toe3-1.R"][0].y - ankle_rest("R").y), FEET_Z + rz + 0.03), d)
        if s > 0.80:
            base = base.lerp(V3(-r.x, foot.y, r.z + STEP_H), ease(ramp(s, 0.80, 0.96)))
        swing_leg("R", base, V3(0, -1, 0.15), foot_dir=d)
    BOX.place(0, front - 0.23, (0.62, 0.46, STEP_H))
    hands_on_hips()
    return no_grip()


def ex_walking_lunge(s):
    # Et steg fram med venstre bein, og kneet på det bakre ned mot gulvet.
    step = ease(ramp(s, 0.0, 0.55))
    down = ease(ramp(s, 0.18, 1.0))
    move_root(V3(0, 0.36 - 0.36 * step, -0.012 - 0.34 * down))
    lean(3 + 4 * down, head=0.8)
    r = ankle_rest("L")
    leg("L", V3(r.x - 0.01, r.y + 0.36 - 0.72 * step, r.z + 0.10 * math.sin(math.pi * step)), V3(0.04, -1, 0),
        foot_dir=FOOT["L"].lerp(V3(0, -0.95, -0.1), 0.5 * math.sin(math.pi * step)))
    tiptoe("R", -r.x + 0.01, 0.36 + REST["toe3-1.R"][0].y, FEET_Z, min(1, 1.15 * ease(ramp(s, 0.10, 0.85))), V3(0, -1, -0.2))
    # Armene svinger motsatt av beina.
    for side, sx in SIDES:
        l1, l2, _ = arm_lengths(side)
        a = math.radians((-24 if side == "L" else 30) * step)
        d = V3(0.12 * sx, -math.sin(a), -math.cos(a)).normalized()
        free_arm(side, sx, shoulder(side) + d * (l1 + l2) * (0.985 - 0.06 * step), V3(0.4 * sx, 1, 0), d + FWD * 0.25 * step, V3(-sx, 0, 0), curl=18)
    return no_grip()


def ex_lateral_lunge(s):
    # Et langt steg ut til venstre. Hofta bakover og ned over det beinet, det andre er strakt hele veien.
    full = sum(leg_lengths())
    r, hr = ankle_rest("L"), REST["upperleg01.R"][0]
    e = ease(ramp(s, 0.0, 1.0))
    step = ease(ramp(s, 0.0, 0.56))
    shift, back = 0.62 * e, 0.17 * ease(ramp(s, 0.2, 1.0))
    z = math.sqrt((full * 0.984) ** 2 - (hr.x + shift + r.x) ** 2 - (hr.y + back - r.y) ** 2) + r.z - hr.z
    move_root(V3(shift, back, z))
    lean(38 * ease(ramp(s, 0.2, 1.0)), spread=(0.85, 0.12, 0.03), head=0.75)
    hr = PB["upperleg01.R"].head
    foot_l = V3(r.x + 0.80 * step, r.y, r.z + 0.09 * math.sin(math.pi * step))
    swing_leg("L", foot_l, V3(0.45 * step, -1, 0), foot_dir=FOOT["L"].lerp(V3(0.24, -0.87, -0.42), step))
    leg("R", ankle_rest("R"), V3(-0.05, -1, 0))
    arms_front(6 + 70 * ease(ramp(s, 0.15, 1.0)))
    return no_grip()


def ex_glute_bridge_1leg(s):
    e = ease(s)
    supine(27 * e)
    l1, l2 = leg_lengths()
    leg("L", V3(0.10, -0.40, ankle_rest("L").z), V3(0.05, -0.6, 1), foot_dir=V3(0.06, -0.9, -0.42))
    hip = PB["upperleg01.R"].head.copy()
    a = math.radians(66)
    d = V3(0.0, -math.cos(a), math.sin(a))
    leg("R", hip + d * (l1 + l2) * 0.985, V3(0, math.sin(a), math.cos(a)), foot_dir=(d * 0.35 + V3(0, 0.85, 0.5)))
    for side, sx in SIDES:
        free_arm(side, sx, V3(0.38 * sx, 0.05, FEET_Z + 0.034), V3(sx, 0, 0.5), V3(0.12 * sx, -1, -0.04), V3(0, -0.04, -1), curl=0)
        flat_hand(side, FEET_Z)
    return no_grip()


def ex_rdl_1leg_db(s):
    # Står på venstre bein. Overkroppen fram og høyre bein bak, i én linje. Manualen i motsatt hånd.
    e = ease(s)
    l1, l2 = leg_lengths()
    pitch = 4 + 76 * e
    torso(V3(-0.03, 0.02 + 0.10 * e, hips().z - 0.02 - 0.045 * e), pitch)
    rot(PB["neck01"], X, -26 * e)
    leg("L", ankle_rest("L") + V3(-0.055, 0, 0), V3(0.03, -1, 0))
    hip = PB["upperleg01.R"].head.copy()
    a = math.radians(8 + 78 * e)
    d = V3(0, math.sin(a), -math.cos(a))
    leg("R", hip + d * (l1 + l2) * (0.80 + 0.185 * ease(ramp(s, 0.0, 0.7))), V3(0, -math.cos(a), -math.sin(a) - 0.05), foot_dir=(d * 0.9 + V3(0, -math.cos(a), -math.sin(a)) * 0.75))
    a1, a2, hand = arm_lengths("R")
    sh = shoulder("R")
    at = grip("R", -1, sh + V3(-0.03 - 0.05 * (1 - e), -0.03 - 0.19 * (1 - e), -(a1 + a2 + hand * 0.5) * 0.975), HANDLE_R, V3(0, 1, 0), DOWN, V3(-1, 0.4, 0))
    DB[0].place(at, X)
    a1, a2, _ = arm_lengths("L")
    sh = shoulder("L")
    dl = V3(0.35 + 0.75 * e, 0, -1 + 0.72 * e).normalized()
    free_arm("L", 1, sh + dl * (a1 + a2) * 0.98, V3(0.2, 1, 0.2), dl, V3(-0.4, -0.2, -1), curl=10, girdle=0.4 * e)
    return only("R", [DB[0]])


def ex_band_pullthrough(s):
    # Strikken er festet lavt bak. Hendene går bak mellom beina og føres fram når hofta skyves fram.
    b = 1 - ease(s)
    move_root(V3(0, 0.20 * b, -0.018 - 0.10 * b))
    lean(66 * b - 2 * (1 - b), spread=(1.04, -0.04, 0.0), head=0.5)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.10 * sx, V3(0.28 * sx, -1, 0))
    anchor = POST.place(0, 1.22, 0.42)
    l1, l2, hand = arm_lengths("L")
    sh = (shoulder("L") + shoulder("R")) / 2
    th = math.radians(-34 * b + 21 * (1 - b))
    d = V3(0, -math.sin(th), -math.cos(th))
    n = V3(0, math.cos(th), -math.sin(th))
    c = sh + d * math.sqrt(((l1 + l2 + hand * 0.5) * 0.985) ** 2 - 0.155 ** 2)
    at = [grip(side, sx, c + X * 0.043 * sx, Handle.R, n, d + X * (-0.12 * sx), V3(sx, 0, 0) - n * 0.3, girdle=0.0) for side, sx in SIDES]
    mid = (at[0] + at[1]) / 2
    a = anchor + V3(0, -0.032, 0)
    loops, rings = hold_handles([mid], [a - mid], [X], length=0.20, gap=0.12)
    BAND.place([rings[0], a], *loops)
    return only("LR", [HND[0]])


def ex_good_morning_band(s):
    # Står på strikken med den over nakken og bøyer i hofta med rett rygg.
    e = ease(s)
    move_root(V3(0, 0.17 * e, -0.012 - 0.06 * e))
    lean(70 * e, spread=(1.04, -0.04, 0.0), head=0.35)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, V3(0.06 * sx, -1, 0))
    F = body_frame("spine01")
    ft = under_feet(-0.085)
    halves = []
    for (side, sx), foot in zip(SIDES, (ft[0], ft[-1])):
        # Rundt nakken, over kragebeinet og stramt ned foran kroppen til foten.
        nape = [F @ V3(x * sx, y, z) for x, y, z in ((0, 0.050, 0.826), (0.030, 0.051, 0.828), (0.058, 0.048, 0.835), (0.080, 0.034, 0.842), (0.095, 0.010, 0.846), (0.104, -0.018, 0.844), (0.110, -0.042, 0.831), (0.114, -0.064, 0.808))]
        halves.append(nape + wrap(nape[-1], foot, FWD, skip=HANDS + ("upperarm", "lowerarm", "foot"))[1:])
    BAND.place(halves[0][::-1] + halves[1][1:], ft)
    hands_on_hips(0.8 * e)
    return no_grip()


def ex_hamstring_slide(s):
    # Hofta løftet; hælene glir ut på et håndkle og dras inn igjen.
    e = ease(s)
    supine(25 - 14 * e)
    l1, l2 = leg_lengths()
    hip = hips()
    z = FEET_Z + 0.090
    y1 = hip.y - math.sqrt(((l1 + l2) * 0.975) ** 2 - (hip.z - z) ** 2)
    y = -0.40 + (y1 + 0.40) * e
    d = V3(0, -0.80, 0.25).lerp(V3(0, -0.55, 0.82), e)
    for side, sx in SIDES:
        leg(side, V3(0.12 * sx, y, z), V3(0.04 * sx, -0.4, 1), foot_dir=d)
    TOWEL.place(0, y + 0.035, (0.42, 0.20, 0.012))
    for side, sx in SIDES:
        free_arm(side, sx, V3(0.40 * sx, 0.05, FEET_Z + 0.034), V3(sx, 0, 0.5), V3(0.12 * sx, -1, -0.04), V3(0, -0.04, -1), curl=0)
        flat_hand(side, FEET_Z)
    return no_grip()


EDGE_H = 0.11


def calf(s):
    # Fotballene på kanten av et trinn. Hælene senkes under kanten og løftes høyt.
    e = ease(s)
    ball_y = REST["toe3-1.L"][0].y
    pitch = math.radians(-14 + 64 * e)                # hælen under eller over fotballen
    L = (REST["toe3-1.L"][0] - REST["foot.L"][0]).length
    flat = math.atan2(-FOOT["L"].z, -FOOT["L"].y)
    a = flat + pitch
    d = V3(0, -math.cos(a), -math.sin(a))
    lift = 0.0
    for _ in range(4):
        for side, sx in SIDES:
            r = ankle_rest(side)
            ankle = V3(r.x, ball_y, FEET_Z + EDGE_H + 0.026 + lift) - d * L
            if side == "L":
                move_root(V3(0, ankle.y - r.y, ankle.z - r.z - 0.004) - (body_frame("root").translation if _ else V3(0, 0, 0)))
            leg(side, ankle, FWD, foot_dir=d)
        # Den laveste tåroten hviler på trinnet.
        lift += FEET_Z + EDGE_H + 0.021 - min(PB[f"toe{t}-1.L"].head.z for t in range(1, 6))
    for side, _ in SIDES:
        toes_flat(side)
    BOX.place(0, ball_y - 0.10 + 0.036, (0.66, 0.24, EDGE_H))


def ex_calf_raise(s):
    calf(s)
    arms_down()
    return no_grip()


def ex_calf_raise_db(s):
    calf(s)
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        at = grip(side, sx, shoulder(side) + V3(0.1 * sx, 0.0, -(l1 + l2 + hand * 0.5) * 0.96), HANDLE_R, V3(-sx, 0, 0), DOWN, V3(0, 1, 0))
        db.place(at, Y)
        used.append(db)
    return used


# ---------------------------------------------------------------- kjerne
def ex_dead_bug(s):
    # Korsryggen i gulvet. Høyre arm og venstre bein senkes samtidig, det andre paret står stille.
    e = ease(s)
    supine(0)
    l1, l2 = leg_lengths()
    for side, sx in SIDES:
        hip = PB[f"upperleg01.{side}"].head.copy()
        k = e if side == "L" else 0.0
        a = math.radians(92 - 74 * k)                    # låret fra loddrett til nesten vannrett
        knee = hip + V3(0.01 * sx, -math.cos(a), math.sin(a)) * l1
        b = math.radians(-2 + 14 * k)                    # leggen vannrett, så i forlengelsen
        ankle = knee + V3(0, -math.cos(b), math.sin(b)) * l2 * 0.995
        leg(side, ankle, V3(0, 0.2, 1), foot_dir=V3(0, -0.45 - 0.3 * k, 0.8 - 0.2 * k))
    for side, sx in SIDES:
        a1, a2, _ = arm_lengths(side)
        sh = shoulder(side)
        k = e if side == "R" else 0.0
        a = math.radians(90 + 76 * k)
        d = V3(0.03 * sx, -math.cos(a), math.sin(a)).normalized()
        free_arm(side, sx, sh + d * (a1 + a2) * (0.985 + 0.03 * k), V3(sx, 0, 0), d, V3(-sx, 0, 0), curl=7, girdle=0.7 * k)
    return no_grip()


def ex_bird_dog(s):
    # På alle fire. Venstre arm og høyre bein strekkes ut til kroppen er i én linje.
    e = ease(s)
    l1, l2 = leg_lengths()
    a1, a2, _ = arm_lengths("L")
    hip_h = 0.058 + l1 * 0.985
    sh_h = 0.034 + (a1 + a2) * 0.985
    long = (REST["upperarm01.L"][0].z - hips().z)
    phi = math.asin((sh_h - hip_h) / long)
    torso(V3(0, 0.34, FEET_Z + hip_h), 90 - math.degrees(phi))
    rot(PB["neck01"], X, -14)
    hip = PB["upperleg01.L"].head.copy()
    leg("L", V3(0.085, hip.y + 0.07 + l2 * 0.993, FEET_Z + 0.078), V3(0, -0.6, -1), foot_dir=V3(0, 0.98, -0.13))
    hr = PB["upperleg01.R"].head.copy()
    knee0 = V3(-0.085, hr.y + 0.07 + l2 * 0.993, FEET_Z + 0.078)
    d = V3(-0.01, 1, 0.04).normalized()
    up = hr + d * (l1 + l2) * 0.985
    ankle = knee0.lerp(up, e) + Z * 0.05 * math.sin(math.pi * e)
    leg("R", ankle, V3(0, -0.6 * (1 - e), -1), foot_dir=V3(0, 0.98, -0.13).lerp(V3(0, 0.55, -0.83), e))
    shr = shoulder("R")
    free_arm("R", -1, V3(shr.x - 0.01, shr.y - 0.01, FEET_Z + 0.034), V3(-0.4, 1, 0), V3(0.04, -1, -0.05), V3(0, -0.05, -1), curl=0)
    flat_hand("R", FEET_Z)
    # Venstre hånd slipper gulvet, føres fram og opp til armen er på linje med kroppen.
    shl = shoulder("L")
    w0 = V3(shl.x + 0.01, shl.y - 0.01, FEET_Z + 0.034)
    w1 = shl + V3(0.02, -1, 0.03).normalized() * (a1 + a2) * 1.015
    w = w0.lerp(w1, e) + Z * 0.10 * math.sin(math.pi * e)
    k = ease(ramp(s, 0.0, 0.35))
    f = V3(-0.04, -1, -0.05).lerp(V3(0, -1, 0.02), e) + Z * -0.35 * math.sin(math.pi * k)
    free_arm("L", 1, soft(shl, w, (a1 + a2) * 1.03), V3(0.5, 1 - e, -0.4 * e), f, V3(0, -0.05, -1).lerp(V3(-1, 0, 0), ease(ramp(s, 0.35, 1.0))), curl=5 * k, girdle=0.7 * e)
    if s < 0.2:
        flat_hand_part("L", PB["wrist.L"].head.z - 0.034, 1 - ease(s / 0.2))
    return no_grip()


def ex_hollow_hold(s):
    # Holdøvelse: korsryggen i gulvet, skuldre, armer og strake bein løftet. Rolig pust.
    e = ease(s)
    rot(PB["root"], X, -90 + 4, Vector((0, 0, 0)))
    rot(PB["spine05"], X, 7)
    rot(PB["spine03"], X, 12 + 1.2 * e)
    rot(PB["spine01"], X, 13 + 1.0 * e)
    rot(PB["neck01"], X, 8)
    back = min((body_frame(b) @ V3(0, back_y(z), z)).z for z, b in BACK_POINTS)
    move_root(V3(0, 0.26 - hips().y, FEET_Z - 0.006 - back))
    l1, l2 = leg_lengths()
    for side, sx in SIDES:
        hip = PB[f"upperleg01.{side}"].head.copy()
        a = math.radians(17 + 1.5 * e)
        d = V3(-0.055 * sx, -math.cos(a), math.sin(a)).normalized()
        leg(side, hip + d * (l1 + l2) * 0.992, V3(0, math.sin(a), math.cos(a)), foot_dir=d + V3(0, math.sin(a), math.cos(a)) * 0.35)
    D = body_frame("spine01").to_3x3()
    for side, sx in SIDES:
        a1, a2, _ = arm_lengths(side)
        d = D @ V3(-0.04 * sx, -0.10, 1).normalized()
        free_arm(side, sx, shoulder(side) + d * (a1 + a2) * 1.03, D @ V3(sx, -0.3, 0), d, D @ V3(-sx, 0, 0), curl=6, girdle=1.0)
    return no_grip()


def ex_leg_raise(s):
    e = ease(s)
    supine(6 * ease(ramp(s, 0.6, 1.0)))
    l1, l2 = leg_lengths()
    for side, sx in SIDES:
        hip = PB[f"upperleg01.{side}"].head.copy()
        a = math.radians(5 + 83 * e)
        d = V3(-0.055 * sx, -math.cos(a), math.sin(a)).normalized()
        leg(side, hip + d * (l1 + l2) * 0.99, V3(0, math.sin(a), math.cos(a)), foot_dir=d + V3(0, math.sin(a), math.cos(a)) * 0.6)
    for side, sx in SIDES:
        free_arm(side, sx, V3(0.33 * sx, 0.03, FEET_Z + 0.034), V3(sx, 0, 0.5), V3(0.05 * sx, -1, -0.04), V3(0, -0.04, -1), curl=0)
        flat_hand(side, FEET_Z)
    return no_grip()


def ex_pallof_press(s):
    # Strikken drar fra siden. Hendene føres rett ut fra brystet uten at kroppen vrir seg.
    e = ease(s)
    move_root(V3(0, 0.03, -0.03))
    lean(3, head=1)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.07 * sx, V3(0.10 * sx, -1, 0))
    anchor = POST.place(1.18, -0.20, 1.40)
    l1, l2, hand = arm_lengths("L")
    sh = shoulder("L")
    z = sh.z - 0.13
    far = math.sqrt(((l1 + l2 + hand * 0.5) * 0.99) ** 2 - sh.x ** 2 - 0.13 ** 2)
    c = V3(0, sh.y - 0.235, z).lerp(V3(0, sh.y - far, z), e)
    at = []
    for side, sx in SIDES:
        at.append(grip(side, sx, c + Z * 0.043 * (1 if side == "R" else -1), Handle.R, V3(-sx, 0, 0), FWD, V3(sx, 0.35, -0.55), girdle=0.3))
    mid = (at[0] + at[1]) / 2
    a = anchor - X * 0.032
    loops, rings = hold_handles([mid], [a - mid], [Z], length=0.20, gap=0.13)
    BAND.place([rings[0], a], *loops)
    return only("LR", [HND[0]])


def ex_russian_twist_db(s):
    # Sitter lent bakover med føttene løftet. Overkroppen og manualen vris fra side til side.
    t = 2 * ease(s) - 1
    torso(V3(0, 0.30, FEET_Z + 0.068), -40)
    for b, k in (("spine05", 8), ("spine03", 9), ("spine01", 6)):
        rot(PB[b], X, k)
    up = (PB["spine01"].tail - PB["spine05"].head).normalized()
    for b, k in (("spine05", 8), ("spine03", 14), ("spine01", 16)):
        rot(PB[b], up, k * t)
    rot(PB["neck01"], up, -14 * t)
    l1, l2 = leg_lengths()
    for side, sx in SIDES:
        hip = PB[f"upperleg01.{side}"].head.copy()
        leg(side, V3(0.085 * sx, hip.y - 0.80, FEET_Z + 0.20), V3(0.05 * sx, -0.3, 1), foot_dir=V3(0, -0.93, 0.10))
    F = body_frame("spine01")
    D = F.to_3x3()
    side_ax = D @ X
    c = F @ V3(0.13 * t, -0.31, 0.56 - 0.09 * t * t)
    at = []
    for side, sx in SIDES:
        n = side_ax * -sx
        end = c + side_ax * sx * (DB_OFF + HEAD_H / 2)
        at.append(grip(side, sx, end + n * (HEAD_R * 0.93), HEAD_R * 0.93, n, (D @ V3(0, -1, -0.15)), D @ V3(sx, 0.2, -0.8), girdle=0.3))
    DB[0].place(c, side_ax)
    THUMB.clear()
    return [DB[0]]


def ex_suitcase_carry(s):
    # Går med vekta i venstre hånd og holder kroppen rett. Løkke: ett steg med hvert bein, sett som på en tredemølle.
    move_root(V3(0, 0, -0.030 + 0.012 * math.cos(4 * math.pi * (s - 0.31))))
    stride = 0.205
    for side, sx in SIDES:
        u = (s + (0.0 if side == "L" else 0.5)) % 1.0
        r = ankle_rest(side)
        ball = REST[f"toe3-1.{side}"][0] - r
        if u < 0.62:                                    # står: foten går jevnt bakover
            k = u / 0.62
            y = -stride + 2 * stride * k
            toe_up = 0.30 * (1 - ramp(u, 0.0, 0.10))         # setter hælen ned først
            heel = ease(ramp(u, 0.36, 0.62))
        else:                                           # svinger fram
            k = (u - 0.62) / 0.38
            y = stride - 2 * stride * ease(k)
            toe_up = 0.30 * ease(ramp(k, 0.45, 1.0))
            heel = 1 - ease(ramp(k, 0.0, 0.75))
        lift = 0.0 if u < 0.62 else 0.055 * math.sin(math.pi * (u - 0.62) / 0.38)
        if heel > 0:
            ankle, d = roll(side, REST[f"toe3-1.{side}"][0] + V3(-0.045 * sx, y, lift), 34 * heel)
        else:
            d = FOOT[side].lerp(V3(0, -0.93, 0.30), toe_up).normalized()
            ankle = V3(r.x - 0.045 * sx, r.y + y, r.z + lift - 0.012 * toe_up)
        swing_leg(side, ankle, FWD, foot_dir=d)
        if heel > 0:
            toes_flat(side, min(1, heel * 5) * (1 if u < 0.62 else ease(1 - ramp(u, 0.62, 0.74))))
    l1, l2, hand = arm_lengths("L")
    at = grip("L", 1, shoulder("L") + V3(0.115, 0.0, -(l1 + l2 + hand * 0.5) * 0.965), HANDLE_R, V3(-1, 0, 0), DOWN, V3(0, 1, 0))
    DB[0].place(at, Y)
    sh = shoulder("R")
    l1, l2, _ = arm_lengths("R")
    a = math.radians(4 + 20 * math.cos(2 * math.pi * s))
    d = V3(-0.13, -math.sin(a), -math.cos(a)).normalized()
    free_arm("R", -1, sh + d * (l1 + l2) * 0.97, V3(-0.3, 1, 0), d + FWD * 0.15, V3(1, 0, 0), curl=16)
    return only("L", [DB[0]])


def ex_ab_wheel_alt(s):
    # Planke på albuene. Kroppen skyves fram og tilbake med tærne.
    e = 1 - 2 * ease(s)                                # 1 = fram, -1 = bak
    l1, l2, _ = arm_lengths("L")
    a = math.radians(25 + 14 * e)
    toe = V3(0, -math.sin(a), -math.cos(a))
    L = (REST["toe3-1.L"][0] - REST["foot.L"][0]).length
    long = REST["upperarm01.L"][0].z - REST["foot.L"][0].z
    ball_y = 0.98
    elbow_y = -0.42
    # Skulderen ligger en overarmslengde fra albuen og en kroppslengde fra ankelen.
    ank = V3(0, ball_y, FEET_Z + 0.03) - toe * L
    lo, hi = 0.0, 0.5
    for _ in range(40):
        phi = (lo + hi) / 2
        sh = ank + V3(0, -math.cos(phi), math.sin(phi)) * long
        d = (sh - V3(0, elbow_y, FEET_Z + ELBOW_H + 0.010)).length
        if d < l1 * 0.995:
            lo = phi
        else:
            hi = phi
    prone(ank.z + long * math.sin(lo) - FEET_Z, ball_y, toe=toe)
    rot(PB["neck01"], X, -10)
    for side, sx in SIDES:
        sh = shoulder(side)
        free_arm(side, sx, V3(0.17 * sx, elbow_y - l2, FEET_Z + 0.036), V3(0.1 * sx, 1, -1), V3(-0.1 * sx, -1, -0.05), V3(0, -0.05, -1), curl=0, girdle=0.3)
        flat_hand(side, FEET_Z)
    return no_grip()


# ---------------------------------------------------------------- kondisjon
def ex_jump_rope(s):
    # Løkke: tauet går én runde per hopp, og føttene er i lufta når det går under.
    ang = 2 * math.pi * s                              # 0 = tauet under føttene
    hop = 0.055 * max(0.0, math.cos(ang) + 0.35) / 1.35
    bend = 0.5 - 0.5 * math.cos(ang)                   # bøyer knærne litt når han lander
    d0, d1 = V3(0, -0.62, -0.78).normalized(), V3(0, -0.45, -0.89).normalized()
    move_root(V3(0, 0.0, hop + heel_up("L", d0.lerp(d1, hop / 0.055)) - 0.022 - 0.035 * bend ** 2))
    for side, sx in SIDES:
        x = ankle_rest(side).x - 0.03 * sx
        l1, l2 = leg_lengths()
        d = d0.lerp(d1, hop / 0.055).normalized()
        ankle = on_ball(side, V3(x, REST[f"toe3-1.{side}"][0].y + 0.03, FEET_Z + 0.03 + hop), d)
        swing_leg(side, ankle, FWD, foot_dir=d)
        if hop < 0.012:
            toes_flat(side, 1 - hop / 0.012)
    hs, ends = [], []
    for side, sx in SIDES:
        l1, l2, hand = arm_lengths(side)
        elbow = shoulder(side) + V3(0.22 * sx, 0.12, -1).normalized() * l1
        w = 0.05
        d = V3(0.55 * sx, -0.62 + w * math.sin(ang), -0.42 + w * math.cos(ang))
        n = V3(-0.5 * sx, -0.6, 0.4)
        at = forearm_grip(side, sx, elbow, d, n - d * n.dot(d) / d.length_squared, Handle.R)
        d.normalize()
        ax = (d.cross(n)).normalized()
        ax = ax if ax.x * sx > 0 else -ax
        hs.append((at, ax))
    for h, (at, ax) in zip(HND, hs):
        h.place(at + ax * 0.02, ax, 0.15)
        ends.append(at + ax * 0.095)
    mid = (ends[0] + ends[1]) / 2
    half = (ends[0] - ends[1]).length / 2
    R = mid.z - FEET_Z - 0.012
    top = V3(0, 0, 0)
    pts = []
    for k in range(61):
        t = math.pi * k / 60
        rr = R * math.sin(t) ** 0.72
        wd = half * math.cos(t) * (1 + 0.16 * math.sin(t) ** 2) if 0 < k < 60 else half * math.cos(t)
        lag = 0.10 * math.sin(t) ** 2 * math.sin(ang) * 0
        pts.append(mid + V3(wd, -math.sin(-ang) * rr, -math.cos(ang) * rr))
    pts[0], pts[-1] = ends[0], ends[1]
    STRAP.place((0.75, pts))
    return only("LR", list(HND))


def ex_burpee(s):
    # Fra strak med armene over hodet, ned på huk med hendene i gulvet, og føttene hopper bak til planke.
    # Avspilt baklengs er det veien opp igjen med hopp.
    l1, l2 = leg_lengths()
    a1, a2, _ = arm_lengths("L")
    hand_y, wrist_h = -0.44, 0.034
    # Planken (samme som toppen av en armheving) gir målene for ytterstillingen.
    prone(wrist_h + (a1 + a2) * 0.975, 0.98)
    plank_hip = hips()
    plank_pitch = math.degrees(math.atan2(hips().y - (shoulder("L").y + shoulder("R").y) / 2, (shoulder("L").z + shoulder("R").z) / 2 - hips().z))
    plank_ankle = PB["foot.L"].head.copy()
    reset()
    hop = 0.10 * (1 - ramp(s, 0.0, 0.14)) ** 1.5
    stand = hips() - Z * 0.004
    crouch = V3(0, 0.06, FEET_Z + 0.44)
    t1 = ease(ramp(s, 0.06, 0.50))
    t2 = ease(ramp(s, 0.52, 1.0))
    hip = stand.lerp(crouch, t1) + Y * 0.10 * math.sin(math.pi * t1)
    air_up = (heel_up("L", V3(0, -0.42, -0.9)) - 0.012) * (1 - ease(ramp(s, 0.0, 0.14)))
    hip = hip.lerp(plank_hip, t2) + Z * (hop + air_up + 0.07 * math.sin(math.pi * t2))
    pitch = (62 * t1) * (1 - t2) + plank_pitch * t2
    rest_pitch = math.degrees(math.atan2(stand.y - REST["upperarm01.L"][0].y, REST["upperarm01.L"][0].z - stand.z))
    torso(hip, pitch - rest_pitch * t2)
    rot(PB["neck01"], X, -20 * t1 * (1 - t2) - 8 * t2)
    for side, sx in SIDES:
        r = ankle_rest(side)
        heel = max(ease(ramp(s, 0.22, 0.50)), 0.0)
        air = 1 - ramp(s, 0.0, 0.10)
        x = r.x + 0.03 * sx * t1 * (1 - t2)
        d = FOOT[side].lerp(V3(0, -0.42, -0.9), max(heel, air)).normalized()
        by = REST[f"toe3-1.{side}"][0].y + 0.06 * t1
        ball = V3(x, by + (0.98 - by) * t2, FEET_Z + 0.03 + hop + 0.09 * math.sin(math.pi * t2))
        ankle = on_ball(side, ball, d)
        swing_leg(side, ankle, V3(0.35 * sx * t1 * (1 - t2), -1, -0.6 * t2), foot_dir=d)
        if hop < 0.004 and max(heel, air) > 0.05 and not 0.0 < t2 < 1.0 or t2 >= 1:
            toes_flat(side)
        elif max(heel, air) > 0.05:
            toes_flat(side, 0.6)
    down = ease(ramp(s, 0.0, 0.48))
    for side, sx in SIDES:
        sh = shoulder(side)
        th = math.radians(172 * (1 - down) + 20 * down)
        d = V3(0.10 * sx, -math.sin(th), -math.cos(th)).normalized()
        w0 = sh + d * (a1 + a2) * (0.985 + 0.03 * (1 - down))
        floor_w = V3(0.27 * sx, hand_y, FEET_Z + wrist_h)
        k = ease(ramp(s, 0.24, 0.50))
        w = soft(sh, w0.lerp(floor_w, k), (a1 + a2) * (1.0 + 0.03 * (1 - down)))
        f = d.lerp(V3(-0.05 * sx, -1, -0.05), k)
        n = V3(-sx, 0, 0).lerp(V3(0, -0.05, -1), k)
        free_arm(side, sx, w, V3(0.75 * sx, 1, 0.1), f, n, curl=10 * (1 - k), girdle=0.8 * (1 - down) + 0.3 * k)
        if k > 0.97:
            flat_hand(side, FEET_Z)
    return no_grip()


def ex_mountain_climber(s):
    # Høy planke. Knærne føres fram etter tur (s = 0 venstre, s = 1 høyre).
    e = ease(s)
    l1, l2, _ = arm_lengths("L")
    wrist_h = 0.034
    prone(wrist_h + (l1 + l2) * 0.975, 0.98)
    # Hofta løftes litt når beina bytter plass, så knærne går klar av gulvet.
    rot(PB["root"], X, 4 + 8 * math.sin(math.pi * e) ** 2, (shoulder("L") + shoulder("R")) / 2)
    rot(PB["neck01"], X, -10)
    hip = hips()
    for side, sx in SIDES:
        k = 1 - e if side == "L" else e                # 1 = kneet framme
        ballb = V3(0.10 * sx, 0.98, FEET_Z + 0.03)
        d0 = V3(0, -0.42, -0.9).normalized()
        d1 = V3(0, -0.25, -0.97).normalized()
        d = d0.lerp(d1, k).normalized()
        back = on_ball(side, ballb, d0)
        front = V3(0.09 * sx, hip.y - 0.02, FEET_Z + 0.215)
        ankle = back.lerp(front, k) + Z * 0.09 * math.sin(math.pi * k)
        swing_leg(side, ankle, V3(0.25 * sx * math.sin(math.pi * k) + 0.05 * sx, -1, -0.6), foot_dir=d)
        toes_flat(side, 1 if k < 0.02 else 0.35)
    for side, sx in SIDES:
        free_arm(side, sx, V3(0.24 * sx, -0.44, FEET_Z + wrist_h), V3(0.75 * sx, 1, 0.35), V3(-0.05 * sx, -1, -0.05), V3(0, -0.05, -1), curl=0, girdle=0.3)
        flat_hand(side, FEET_Z)
    return no_grip()


def ex_high_knees(s):
    # Løper på stedet (s = 0 venstre kne oppe, s = 1 høyre). Armene motsatt.
    e = ease(s)
    stand_d = V3(0, -0.52, -0.85).normalized()
    move_root(V3(0, 0, heel_up("L", stand_d) - 0.014 + 0.035 * math.sin(math.pi * e) ** 2))
    lean(3, head=0.9)
    l1, l2 = leg_lengths()
    for side, sx in SIDES:
        # 1 = kneet oppe. Det ene beinet er nesten nede før det andre går opp.
        q = 1 - ease(ramp(s, 0.0, 0.68)) if side == "L" else ease(ramp(s, 0.32, 1.0))
        hip = PB[f"upperleg01.{side}"].head.copy()
        ball = V3(ankle_rest(side).x - 0.035 * sx, REST[f"toe3-1.{side}"][0].y + 0.06, FEET_Z + 0.03)
        stand = on_ball(side, ball, stand_d)
        a = math.radians(96)
        knee = hip + V3(0, -math.sin(a), -math.cos(a)) * l1
        up = knee + V3(0, 0.16, -1).normalized() * l2
        ankle = stand.lerp(up, q) + Y * 0.10 * math.sin(math.pi * q)
        swing_leg(side, ankle, FWD, foot_dir=stand_d.lerp(V3(0, -0.85, -0.5), q))
        if q < 0.1:
            toes_flat(side, 1 - q * 10)
    for side, sx in SIDES:
        k = e if side == "L" else 1 - e                # motsatt arm av kneet
        a1, a2, _ = arm_lengths(side)
        a = math.radians(-34 + 62 * k)
        elbow = shoulder(side) + V3(0.14 * sx, -math.sin(a), -math.cos(a)).normalized() * a1
        b = a + math.radians(98)
        d = V3(-0.12 * sx, -math.sin(b), -math.cos(b)).normalized()
        free_arm(side, sx, elbow + d * a2, elbow - shoulder(side), d, V3(-sx, 0, 0), curl=38)
    return no_grip()


def ex_thruster_db(s):
    # Fra bunnen av frontknebøyet rett opp i skulderpress, i én bevegelse.
    e = 1 - ease(ramp(s, 0.0, 0.66))
    p = ease(ramp(s, 0.46, 1.0))
    move_root(V3(0, 0.17 * e, -0.012 - 0.47 * e))
    lean(2 + 28 * e, spread=(0.8, 0.15, 0.05), head=0.75)
    for side, sx in SIDES:
        leg(side, ankle_rest(side) + X * 0.03 * sx, V3(0.34 * sx * e, -1, 0))
    F = body_frame("spine01")
    D = F.to_3x3()
    used = []
    for (side, sx), db in zip(SIDES, DB):
        l1, l2, hand = arm_lengths(side)
        sh = shoulder(side)
        low = F @ V3(0.215 * sx, -0.165, 0.85)
        high = V3(0.215 * sx, sh.y - 0.03, sh.z + (l1 + l2 + hand * 0.5) * 1.165)
        c = low.lerp(high, p) + V3(0.05 * sx, -0.03, 0) * math.sin(math.pi * p)
        n, f = D @ V3(-sx, 0, 0), (D @ V3(0, 0.22, 1)).lerp(V3(0, 0, 1), p)
        a = math.radians(38 + 130 * p)
        lift = V3(0.35 * sx, -math.sin(a), -math.cos(a))
        at = grip(side, sx, c, HANDLE_R, n, f, (D @ V3(0.35 * sx, -1, -0.55)).lerp(V3(0.75 * sx, -0.75, -0.6), p), lift=lift)
        db.place(at, (D @ V3(0, 1, 0.12)).lerp(Y, p))
        used.append(db)
    return used


MORE = {
    # navn: (funksjon, kameravinkel fra forsiden, høyde over midten, midtpunkt i høyden, avstand, flytting mot høyre).
    # De tre siste er regnet ut med UTSNITT=1.
    "pushup_incline": (ex_pushup_incline, 62, 0.7, 0.25, 3.5, -0.18),
    "pushup_decline": (ex_pushup_decline, 62, 0.7, 0.13, 3.9, 0.11),
    "pushup_diamond": (ex_pushup_diamond, 42, 0.8, 0.13, 3.4, -0.03),
    "pushup_archer": (ex_pushup_archer, 24, 1.3, 0.03, 3.4, -0.15),
    "pushup_band": (ex_pushup_band, 60, 1.0, 0.12, 3.4, -0.02),
    "db_floor_press": (ex_db_floor_press, 38, 1.7, 0.18, 3.4, 0.02),
    "db_floor_press_1arm": (ex_db_floor_press_1arm, 38, 1.7, 0.17, 3.4, 0.02),
    "pike_pushup": (ex_pike_pushup, 66, 0.7, 0.21, 3.4, -0.21),
    "band_press": (ex_band_press, 56, 0.9, 0.47, 3.9, -0.28),
    "band_lateral_raise": (ex_band_lateral_raise, 20, 0.9, 0.49, 3.9, 0.01),
    "db_triceps_ext": (ex_db_triceps_ext, 112, 0.7, 0.63, 4.6, -0.01),
    "band_triceps_pushdown": (ex_band_triceps_pushdown, 104, 0.6, 0.57, 4.3, -0.41),
    "chinup": (ex_chinup, 140, 0.6, 0.70, 4.9, -0.15),
    "pullup_band_assist": (ex_pullup_band_assist, 128, 0.6, 0.69, 4.9, -0.15),
    "negative_pullup": (ex_negative_pullup, 150, 0.6, 0.71, 4.8, -0.12),
    "dead_hang": (ex_dead_hang, 150, 0.6, 0.74, 4.7, -0.12),
    "db_row_bent": (ex_db_row_bent, 122, 1.2, 0.41, 3.4, -0.22),
    "kb_row": (ex_kb_row, 118, 1.5, 0.34, 3.4, 0.11),
    "band_row": (ex_band_row, 116, 1.0, 0.25, 3.4, -0.04),
    "band_pulldown": (ex_band_pulldown, 142, 0.7, 0.47, 4.3, -0.03),
    "band_face_pull": (ex_band_face_pull, 128, 0.9, 0.53, 3.7, -0.33),
    "trx_row": (ex_trx_row, 104, 0.8, 0.60, 3.9, 0.04),
    "table_row": (ex_table_row, 112, 0.9, 0.18, 3.7, -0.12),
    "band_curl": (ex_band_curl, 40, 0.9, 0.49, 3.9, -0.24),
    "superman": (ex_superman, 116, 0.9, 0.10, 4.7, 0.04),
    "jump_squat": (ex_jump_squat, 48, 0.9, 0.58, 4.6, -0.24),
    "box_jump": (ex_box_jump, 66, 0.9, 0.51, 4.7, -0.65),
    "pistol_box": (ex_pistol_box, 58, 0.9, 0.49, 3.9, -0.09),
    "band_squat": (ex_band_squat, 42, 1.0, 0.48, 3.9, -0.12),
    "wall_sit": (ex_wall_sit, 58, 0.9, 0.42, 3.8, 0.10),
    "step_up": (ex_step_up, 66, 0.9, 0.56, 4.7, -0.26),
    "walking_lunge": (ex_walking_lunge, 72, 0.9, 0.48, 3.9, -0.12),
    "lateral_lunge": (ex_lateral_lunge, 34, 0.9, 0.43, 4.3, 0.25),
    "glute_bridge_1leg": (ex_glute_bridge_1leg, 66, 0.9, 0.30, 3.4, 0.03),
    "rdl_1leg_db": (ex_rdl_1leg_db, 104, 0.9, 0.51, 3.9, 0.13),
    "band_pullthrough": (ex_band_pullthrough, 70, 0.9, 0.48, 3.9, 0.24),
    "good_morning_band": (ex_good_morning_band, 118, 0.9, 0.50, 3.9, -0.21),
    "hamstring_slide": (ex_hamstring_slide, 70, 0.9, 0.10, 3.7, -0.20),
    "calf_raise": (ex_calf_raise, 142, 0.6, 0.56, 4.0, -0.18),
    "calf_raise_db": (ex_calf_raise_db, 142, 0.6, 0.56, 4.0, -0.10),
    "dead_bug": (ex_dead_bug, 70, 1.2, 0.27, 3.9, -0.13),
    "bird_dog": (ex_bird_dog, 82, 0.9, 0.15, 4.4, 0.06),
    "hollow_hold": (ex_hollow_hold, 72, 1.1, 0.26, 3.9, 0.12),
    "leg_raise": (ex_leg_raise, 70, 1.1, 0.30, 3.8, -0.26),
    "hanging_knee_raise": (ex_hanging_knee_raise, 52, 0.5, 0.73, 4.9, -0.16),
    "hanging_leg_raise": (ex_hanging_leg_raise, 62, 0.5, 0.73, 5.0, -0.49),
    "pallof_press": (ex_pallof_press, -34, 0.9, 0.47, 3.9, 0.52),
    "russian_twist_db": (ex_russian_twist_db, 12, 1.1, 0.24, 3.4, 0.05),
    "suitcase_carry": (ex_suitcase_carry, 48, 0.9, 0.48, 3.9, -0.09),
    "ab_wheel_alt": (ex_ab_wheel_alt, 72, 0.6, 0.09, 3.9, -0.05),
    "jump_rope": (ex_jump_rope, 138, 0.6, 0.65, 4.4, -0.09),
    "burpee": (ex_burpee, 66, 0.7, 0.63, 5.3, -0.03),
    "mountain_climber": (ex_mountain_climber, 72, 0.6, 0.16, 3.6, 0.02),
    "high_knees": (ex_high_knees, 56, 0.8, 0.53, 4.0, -0.24),
    "thruster_db": (ex_thruster_db, 38, 0.9, 0.62, 4.9, -0.15),
}
