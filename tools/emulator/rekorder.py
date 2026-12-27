"""Setter rekorder i en økt og ser at de meldes i pausen, i oppsummeringen og i historikken. Ser også på delebildet og
muskeloversikten for uka.

Bruk: python3 tools/emulator/rekorder.py <apk>   (krever en kjørende emulator; skjermbilder havner i skjerm/)
"""
import datetime, json, time

from telefon import APK, PKG, adb, find, require, seed_prefs, sh, shot, start, tap

ago = lambda days: str(datetime.date.today() - datetime.timedelta(days=days))
sets = lambda *s: [{"reps": r, "weightKg": w} if w else {"reps": r} for r, w in s]
result = lambda e, *s: {"exerciseId": e, "sets": sets(*s)}

LOGS = [
    {"date": ago(9), "dayTitle": "Emulatordag", "durationMin": 40, "results": [result("goblet_squat", (10, 12), (10, 12)), result("pushup", (12, 0))]},
    {"date": ago(2), "dayTitle": "Trekkdag", "durationMin": 35, "results": [result("db_row", (10, 12), (9, 12)), result("db_curl", (10, 8), (10, 8))]},
]
PLAN = {"name": "Prøve", "createdAt": ago(20), "days": [{"title": "Emulatordag", "exercises": [
    {"exerciseId": "db_row", "sets": 2, "reps": "8-12", "restSec": 90},
    {"exerciseId": "goblet_squat", "sets": 2, "reps": "8-12", "restSec": 90, "group": "A"},
    {"exerciseId": "pushup", "sets": 2, "reps": "8-15", "restSec": 90, "group": "A"},
]}]}
PROFILE = {"equipment": ["DUMBBELLS"], "dumbbellWeights": "8 10 12 14 16"}


def done(weight=None, more=0):
    """Fyller inn settet og trykker «Ferdig sett»."""
    if weight and not tap(rf"^{weight}( kg)?\|", scroll=2):
        return False
    for _ in range(more):
        if not tap(r"\|Flere reps$"):
            return False
    return tap(r"^Ferdig sett\|", scroll=3)


adb("uninstall", PKG, check=False)
adb("install", APK)
q = lambda v: json.dumps(v, ensure_ascii=False).replace("&", "&amp;").replace('"', "&quot;")
seed_prefs("<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>" +
           "".join(f'<string name="{k}">{q(v)}</string>' for k, v in (("profile", PROFILE), ("plan", PLAN), ("logs", LOGS))) + "</map>\n")
sh(f"pm grant {PKG} android.permission.POST_NOTIFICATIONS", check=False)
start()
tap(r"^Program\|")
require(tap(r"^Start økt\|", scroll=6) and tap(r"^Hopp over oppvarming\|", scroll=4), "starter økta")

require(done(14), "roing med 14 kg")
require(find(r"^Ny rekord: 14 kg \(før 12 kg\)\|") is not None, "tyngre enn før meldes i pausen")
shot("9-pause")
require(tap(r"^Hopp over hvilen\|") and done(), "samme sett en gang til")
require(find(r"Ny rekord") is None, "samme rekord meldes ikke to ganger")
require(tap(r"^Hopp over hvilen\|") and done(14), "knebøy med 14 kg, supersett uten pause")
require(done(more=1), "armhevinger, én mer enn før")
require(find(r"^Ny rekord, .*: 14 kg \(før 12 kg\)\|") is not None and find(r"^Ny rekord: 13 reps \(før 12\)\|") is not None,
        "begge rekordene i supersettet meldes")
shot("9-supersett")
require(tap(r"^Hopp over hvilen\|") and done() and done(), "siste runde")
require(find(r"^3 nye rekorder\|") is not None, "oppsummeringen teller rekordene")
shot("9-oppsummering")
require(tap(r"^Notat \(valgfritt\)\|", scroll=3), "åpner notatet")
sh("input text Vond%sskulder")
time.sleep(1)
shot("9-notat")
if "mInputShown=true" in sh("dumpsys input_method", check=False):
    sh("input keyevent BACK")  # lukker bare tastaturet
    time.sleep(1)
require(tap(r"^Lagre økta\|", scroll=4) and find(r"^Del økta\|") is not None, "lagrer, og får delebildet")
shot("9-delebilde")
require(tap(r"^Lukk\|", scroll=2), "lukker delebildet")

require(tap(r"^All historikk\|", scroll=12), "åpner historikken")
require(find(r"^3 nye rekorder\|") is not None, "rekordene vises i lista")
require(find(r"^Vond skulder\|") is not None, "notatet vises i lista")
shot("9-historikk")
require(tap(r"^3 nye rekorder\|"), "åpner økta")
require(find(r"^Vond skulder\|") is not None, "notatet står på økta")
for _ in range(3):
    sh("input swipe 500 1500 500 700 300")
time.sleep(1)
require(find(r"^Rekord: 14 kg \(før 12 kg\)\|") is not None, "rekorden står på øvelsen")
shot("9-okt")
sh("input keyevent BACK")
time.sleep(1)
sh("input keyevent BACK")
time.sleep(1)

require(tap(r"^Fremgang\|"), "åpner Fremgang")
sh("input swipe 500 1500 500 900 500")
time.sleep(1)
require(find(r"^Muskler siste 7 dager\|") is not None and find(r"^Minst trent: ") is not None, "ukeoversikten vises")
shot("9-muskler")
sh("input swipe 500 1500 500 900 500")
time.sleep(1)
shot("9-muskler-2")
for _ in range(3):
    sh("input swipe 500 700 500 1700 200")
time.sleep(1)
week = (datetime.date.today() - datetime.timedelta(days=9)).isocalendar()[1]
require(tap(rf"^{week}\|") and find(rf"^Uke {week}\|") is not None, "trykk på en søyle åpner uka")
require(find(r"^Muskler som ble trent\|") is not None and find(r"^Minst trent: ") is not None, "uka har sin egen muskeloversikt")
shot("9-uke")
print("Rekordene er i orden")
