"""Åpner noen øvelser i appen og tar skjermbilder av 3D-figurene, til kontroll med øynene.

Bruk: python3 tools/emulator/figurer.py <apk>   (appen må være installert, f.eks. av logg.py)
"""
import re, time

from telefon import PKG, sh, shot, start, tap

# Noen få om gangen: å bla fram til hver øvelse tar tid.
NAMES = ("Armhevinger", "Bulgarsk splittknebøy")

sh(f"am force-stop {PKG}")
start()
if tap(r"^Øvelser\|"):
    for name in NAMES:
        if not tap(rf"^{re.escape(name)}\|", scroll=25):
            continue
        for i in range(3):
            shot(f"5-{name.split()[0]}-{i}")
            time.sleep(.5)
        sh("input keyevent BACK")
        time.sleep(1)
        for _ in range(12):
            sh("input swipe 500 700 500 1900 150")
print("Alt i orden")
