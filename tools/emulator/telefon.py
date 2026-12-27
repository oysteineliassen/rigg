"""Felles for prøvene på emulatoren: styrer telefonen med adb. Skjermbilder havner i skjerm/."""
import os, re, subprocess, sys, time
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


def see(text):
    """Som [find], men ser etter flere ganger: på en treg emulator kan en dialog bruke noen sekunder på å komme fram."""
    for i in range(4):
        n = find(text)
        if n is not None:
            return n
        time.sleep(1.5)
    return None


def scroll_to(text, tries=6):
    """Ruller rolig nedover til [text] vises."""
    for _ in range(tries):
        if find(text) is not None:
            return True
        sh("input swipe 500 1300 500 800 500")
        time.sleep(1)
    return find(text) is not None


def tap(text, scroll=0):
    """Trykker på det som inneholder [text] (uansett store og små bokstaver), og ruller ned opptil [scroll] ganger for å finne det."""
    for i in range(scroll + 1):
        n = find(text) if scroll else see(text)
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


# Emulatoren er treg, og systemet kan legge «... isn't responding» for andre apper oppå vår. Da finner ikke prøven knappene.
sh("settings put global hide_error_dialogs 1")


def start():
    sh(f"cmd locale set-app-locales {PKG} --locales nb-NO", check=False)
    sh(f"am start -W -n {PKG}/.MainActivity")
    time.sleep(6)


def prefs():
    return sh(f"run-as {PKG} cat shared_prefs/rigg.xml")


def seed_prefs(xml):
    """Legger inn lagrede data før appen åpnes første gang."""
    open("rigg.xml", "w").write(xml)
    sh(f"run-as {PKG} mkdir -p shared_prefs")
    adb("push", "rigg.xml", "/data/local/tmp/rigg.xml")
    sh(f"cat /data/local/tmp/rigg.xml | run-as {PKG} sh -c 'cat > shared_prefs/rigg.xml'")


def require(ok, what):
    print(("OK    " if ok else "FEIL  ") + what, flush=True)
    if not ok:
        shot("feil")
        sys.exit(1)
