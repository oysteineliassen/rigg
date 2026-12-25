"""Går gjennom oppvarmingen i øktmodus: at hver øvelse har en figur, og at man kommer seg videre til neste.

Bruk: python3 tools/emulator/oppvarming.py <apk>   (krever en kjørende emulator; skjermbilder havner i skjerm/)
"""
import json, struct, time

from telefon import APK, PKG, adb, find, require, seed_prefs, sh, shot, start, tap


def workout(equipment, exercises):
    """Appen slik den er med dette utstyret og ett program med én dag. Åpner oppvarmingen."""
    adb("uninstall", PKG, check=False)
    adb("install", APK)
    plan = {"name": "Prøve", "createdAt": "2026-01-05", "days": [
        {"title": "Emulatordag", "exercises": [{"exerciseId": e, "sets": 3, "reps": "8-12", "restSec": 60} for e in exercises]}]}
    q = lambda v: json.dumps(v, ensure_ascii=False).replace("&", "&amp;").replace('"', "&quot;")
    seed_prefs("<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>"
               f"<string name=\"profile\">{q({'equipment': equipment})}</string><string name=\"plan\">{q(plan)}</string></map>\n")
    sh(f"pm grant {PKG} android.permission.POST_NOTIFICATIONS", check=False)  # ellers spør Android midt i prøven
    start()
    tap(r"^Program\|")
    require(tap(r"^Start økt\|", scroll=6), "starter økta")
    require(find(r"^Oppvarming · ca") is not None, "oppvarmingen vises")


def figure():
    """Midten av dialogen, der figuren er, som rader med piksler."""
    raw = adb("exec-out", "screencap", binary=True)
    w, h = struct.unpack("<II", raw[:8])
    start = len(raw) - w * h * 4
    return [raw[start + (y * w + int(w * .35)) * 4:start + (y * w + int(w * .65)) * 4] for y in range(int(h * .32), int(h * .50), 4)]


def moves():
    """Sekunder til figuren har rørt seg, eller None hvis den står stille. (Emulatoren er mye tregere enn en telefon.)"""
    t, first = time.time(), figure()
    for _ in range(12):
        time.sleep(.35)
        now = figure()
        if sum(a != b for a, b in zip(first, now)) > len(first) * .25:
            return round(time.time() - t, 1)
    return None


# Uten strikk: skulderbladene klemmes sammen uten utstyr.
workout(["DUMBBELLS"], ["db_row"])
shot("8-uten-strikk")
require(tap(r"^Klem skulderbladene sammen\|"), "åpner skulderblad-klem")
shot("8-klem")

workout(["DUMBBELLS", "RESISTANCE_BANDS"], ["goblet_squat", "bulgarian", "pushup", "db_row", "rdl_db"])
shot("8-start")
for i, name in enumerate(("Jumping jacks", "Hoftebøy", "Beinsving", "Armsirkler", "Strikk trukket", "Katt og ku")):
    require(tap(rf"^{name}[^|]*\|", scroll=3), f"åpner «{name}»")
    shot(f"8-{i}-{name.split()[0]}-a")
    after = moves()
    require(after is not None, f"figuren beveger seg (sett etter {after} s)")
    shot(f"8-{i}-{name.split()[0]}-b")
    sh("input keyevent BACK")
    time.sleep(1)
    sh("input swipe 500 700 500 1700 200")
    time.sleep(.5)
require(tap(r"^Start oppvarming\|", scroll=4), "starter oppvarmingen")
require(tap(r"^Neste\|", scroll=4), "går til neste øvelse")
sh("input swipe 500 700 500 1700 200")
time.sleep(1)
shot("8-neste")
print("Oppvarmingen er i orden")
