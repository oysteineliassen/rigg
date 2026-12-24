"""Prøver den automatiske backupen på en emulator, slik en telefon gjør det:

legg inn en logg og hemmelige nøkler -> lag et program i appen -> legg appen bort -> Android tar backup ->
avinstaller -> installer på nytt -> loggen og programmet skal være tilbake, nøklene skal ikke.

Bruk: python3 tools/emulator/backup.py <apk>   (krever en kjørende emulator; skjermbilder havner i skjerm/)
"""
import json, os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

APK, PKG = sys.argv[1], "no.rigg.app"
os.makedirs("skjerm", exist_ok=True)


def adb(*a, check=True, binary=False):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=300)
    if check and r.returncode:
        sys.exit(f"adb {' '.join(a)} feilet:\n{r.stdout.decode()}{r.stderr.decode()}")
    return r.stdout if binary else r.stdout.decode(errors="replace")


def sh(cmd, check=True):
    return adb("shell", cmd, check=check)


def shot(name):
    open(f"skjerm/{name}.png", "wb").write(adb("exec-out", "screencap", "-p", binary=True))


def nodes():
    for _ in range(4):
        sh("uiautomator dump /sdcard/ui.xml", check=False)
        try:
            return list(ET.fromstring(sh("cat /sdcard/ui.xml")).iter("node"))
        except ET.ParseError:
            time.sleep(1)
    return []


def find(text):
    hits = [n for n in nodes() if re.search(text, n.get("text", "") + "|" + n.get("content-desc", ""), re.IGNORECASE)]
    return hits[-1] if hits else None


def tap(text, scroll=0):
    """Trykker på det som inneholder [text] (uansett store og små bokstaver), og ruller ned opptil [scroll] ganger for å finne det."""
    for i in range(scroll + 1):
        n = find(text)
        if n is not None:
            x0, y0, x1, y1 = map(int, re.findall(r"\d+", n.get("bounds")))
            sh(f"input tap {(x0 + x1) // 2} {(y0 + y1) // 2}")
            time.sleep(2)
            return True
        if i < scroll:
            sh("input swipe 500 1500 500 700 300")
            time.sleep(1)
    print("fant ikke", text)
    return False


def start():
    sh(f"cmd locale set-app-locales {PKG} --locales nb-NO", check=False)
    sh(f"am start -W -n {PKG}/.MainActivity")
    time.sleep(6)


def prefs():
    return sh(f"run-as {PKG} cat shared_prefs/rigg.xml")


def require(ok, what):
    print(("OK    " if ok else "FEIL  ") + what, flush=True)
    if not ok:
        shot("feil")
        sys.exit(1)


SECRETS = ("HEMMELIG-NOKKEL", "HEMMELIG-STRAVA")
seed = """<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <string name="logs">[{&quot;date&quot;:&quot;2026-12-20&quot;,&quot;dayTitle&quot;:&quot;Emulatortest&quot;,&quot;durationMin&quot;:45}]</string>
    <string name="ai_key">HEMMELIG-NOKKEL</string>
    <string name="strava">{&quot;clientId&quot;:&quot;1&quot;,&quot;clientSecret&quot;:&quot;HEMMELIG-STRAVA&quot;}</string>
</map>
"""
open("rigg.xml", "w").write(seed)

adb("install", APK)
sh(f"run-as {PKG} mkdir -p shared_prefs")
adb("push", "rigg.xml", "/data/local/tmp/rigg.xml")
sh(f"cat /data/local/tmp/rigg.xml | run-as {PKG} sh -c 'cat > shared_prefs/rigg.xml'")
start()

# Backup-fila brukeren velger selv.
require(tap(r"^Mer\|") and tap("Velg backup-fil", scroll=6), "åpner filvelgeren")
shot("1-filvelger")
require(tap(r"^(save|lagre)\|"), "velger hvor fila skal ligge")
time.sleep(3)
shot("2-valgt-fil")
require(find("Sist oppdatert") is not None, "fila er oppdatert med en gang")

require(tap(r"^Oppsett\|") and tap(r"^Lag program\|", scroll=12), "lager et program i appen")
shot("3-program")
require('"plan"' in prefs(), "programmet er lagret")

sh("input keyevent HOME")
time.sleep(5)
text = sh(f"run-as {PKG} cat files/backup/rigg-backup.json")
data = json.loads(text)
require(data["logs"][0]["dayTitle"] == "Emulatortest" and data["plan"] is not None, "backup-fila er skrevet når appen legges bort")
require(not any(s in text for s in SECRETS), "AI-nøkkelen og Strava-innloggingen er ikke i backup-fila")
chosen = sh("find /sdcard/ -name 'rigg-backup*' 2>/dev/null", check=False).split()
print(chosen)
require(bool(chosen) and sh(f"cat '{chosen[0]}'") == text, "fila brukeren valgte, er oppdatert av seg selv")

sh("bmgr enable true")
print(sh("bmgr transport com.android.localtransport/.LocalTransport"))
out = sh(f"bmgr backupnow {PKG}")
print(out)
require("Success" in out, "Android tok backup av appen")

adb("uninstall", PKG)
adb("install", APK)
time.sleep(5)
files = sh(f"run-as {PKG} find . -type f", check=False)
print(files)
require("rigg-backup.json" in files, "Android la tilbake backup-fila da appen ble installert på nytt")
require("shared_prefs/rigg.xml" not in files, "ingenting annet ble tatt med")
start()
shot("4-etter-ny-installasjon")
after = prefs()
require("Emulatortest" in after and '"plan"' in after, "loggen og programmet er tilbake i appen")
require(not any(s in after for s in SECRETS), "nøklene fulgte ikke med")

# 3D-figurene i appen, til kontroll med øynene (testen stopper ikke på dette).
if tap(r"^Øvelser\|"):
    for name in ("Goblet", "Bulgarsk splittknebøy med manualer", "Hip thrust med manual", "Enarms skulderpress med kettlebell",
                 "Markløft med kettlebell", "Frontknebøy med manualer", "Omvendt flyes med manualer"):
        if not tap(name, scroll=25):
            continue
        for i in range(3):
            shot(f"5-{name.split()[0]}-{i}")
            time.sleep(.5)
        sh("input keyevent BACK")
        time.sleep(1)
        for _ in range(12):
            sh("input swipe 500 700 500 1900 150")
print("Alt i orden")
