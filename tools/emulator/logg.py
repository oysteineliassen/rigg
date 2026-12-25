"""Prøver å rette en loggført økt og å føre en glemt økt på en tidligere dag, slik man gjør det på telefonen.

Bruk: python3 tools/emulator/logg.py <apk>   (krever en kjørende emulator; skjermbilder havner i skjerm/)
"""
import datetime, json
import xml.etree.ElementTree as ET

from telefon import APK, PKG, adb, find, nodes, prefs, require, seed_prefs, sh, shot, start, tap
import re, time

today = datetime.date.today()
DAY = datetime.timedelta(days=1)
old = today - 3 * DAY if (today - 3 * DAY).day > 1 else today - 4 * DAY
new, yesterday = old - DAY, today - DAY

LOG = {
    "date": str(old), "dayTitle": "Emulatortest", "durationMin": 45,
    "results": [{"exerciseId": "goblet_squat", "sets": [{"reps": 10, "weightKg": 100.0}, {"reps": 9, "weightKg": 100.0}]}],
}


def logs():
    root = ET.fromstring(prefs())
    return json.loads(next(n.text for n in root.iter("string") if n.get("name") == "logs"))


def write(old_text, new_text):
    """Bytter ut teksten i det første feltet som inneholder nøyaktig [old_text]."""
    n = next((n for n in nodes() if n.get("class") == "android.widget.EditText" and n.get("text") == old_text), None)
    if n is None:
        print("fant ikke feltet", old_text)
        return False
    x0, y0, x1, y1 = map(int, re.findall(r"\d+", n.get("bounds")))
    sh(f"input tap {x1 - 90} {(y0 + y1) // 2}")
    time.sleep(1)
    sh("input keyevent KEYCODE_MOVE_END " + "KEYCODE_DEL " * len(old_text))
    sh(f"input text {new_text}")
    time.sleep(1)
    if "mInputShown=true" in sh("dumpsys input_method", check=False):
        sh("input keyevent BACK")  # lukker bare tastaturet
        time.sleep(1)
    return True


def pick(day):
    return tap(r"^Bytt\|") and tap(rf"^{day.day}\|") and tap(r"^OK\|")


adb("uninstall", PKG, check=False)
adb("install", APK)
text = json.dumps([LOG]).replace("&", "&amp;").replace('"', "&quot;")
seed_prefs(f"<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map><string name=\"logs\">{text}</string></map>\n")
start()
require(tap(r"^Oppsett\|") and tap(r"^Lag program\|", scroll=12), "lager et program")

require(tap(r"^All historikk\|", scroll=12) and tap(r"^Emulatortest\|"), "åpner økta i historikken")
shot("6-okt")
require(tap(r"^Endre\|"), "åpner redigering")
shot("6-rediger")
require(write("100", "12.5"), "retter vekta i sett 1")
require(tap(r"\|Fjern sett 2$"), "fjerner sett 2")
require(pick(new), "velger en annen dag")
shot("6-rettet")
require(tap(r"^Lagre\|", scroll=4), "lagrer")
log = logs()[0]
print(log)
require(log["date"] == str(new) and log["durationMin"] == 45, "datoen er rettet, og varigheten er den samme")
require(log["results"] == [{"exerciseId": "goblet_squat", "sets": [{"reps": 10, "weightKg": 12.5}]}], "vekta er rettet, og sett 2 er borte")
require(find(r"^Endre\|") is not None and find(r"^125\|") is not None, "økta vises med det rettede volumet")
shot("6-etterpa")
sh("input swipe 500 1500 500 700 300")
time.sleep(1)
require(find("12,5 kg") is not None, "settet vises med den rettede vekta")
sh("input keyevent BACK")
time.sleep(1)
sh("input keyevent BACK")
time.sleep(1)

for _ in range(6):  # til toppen av Program-fanen
    sh("input swipe 500 700 500 1700 200")
require(tap(r"^Logg\|", scroll=6), "åpner «Logg»")
shot("7-logg")
if yesterday.month != today.month:
    require(tap(r"^Bytt\|") and tap("Forrige måned") and tap(rf"^{yesterday.day}\|") and tap(r"^OK\|"), "velger i går")
else:
    require(pick(yesterday), "velger i går")
require(find(r"^I går\|") is not None, "dagen vises som «I går»")
require(write("", "40"), "fyller inn varigheten")
shot("7-i-gar")
require(tap(r"^Lagre\|", scroll=15), "lagrer")
shot("7-bekreft")
require(tap(r"^Loggfør\|"), "bekrefter")
time.sleep(2)
shot("7-etterpa")
all_logs = logs()
require([l["date"] for l in all_logs] == [str(new), str(yesterday)], "økta er ført på i går")
require(all_logs[1]["durationMin"] == 40 and all_logs[1]["results"], "varigheten og settene er med")
print("Loggen er i orden")
