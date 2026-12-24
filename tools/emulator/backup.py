"""Prøver den automatiske backupen på en emulator, slik en telefon gjør det:

legg inn en logg og hemmelige nøkler -> lag et program i appen -> legg appen bort -> Android tar backup ->
avinstaller -> installer på nytt -> loggen og programmet skal være tilbake, nøklene skal ikke.

Bruk: python3 tools/emulator/backup.py <apk>   (krever en kjørende emulator; skjermbilder havner i skjerm/)
"""
import json, time

from telefon import APK, PKG, adb, find, prefs, require, seed_prefs, sh, shot, start, tap

SECRETS = ("HEMMELIG-NOKKEL", "HEMMELIG-STRAVA")
seed = """<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <string name="logs">[{&quot;date&quot;:&quot;2026-12-20&quot;,&quot;dayTitle&quot;:&quot;Emulatortest&quot;,&quot;durationMin&quot;:45}]</string>
    <string name="ai_key">HEMMELIG-NOKKEL</string>
    <string name="strava">{&quot;clientId&quot;:&quot;1&quot;,&quot;clientSecret&quot;:&quot;HEMMELIG-STRAVA&quot;}</string>
</map>
"""

adb("install", APK)
seed_prefs(seed)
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
print("Backup er i orden")
