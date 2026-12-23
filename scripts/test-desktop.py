#!/usr/bin/env python3
"""Prova automatica del desktop di ByssOS in QEMU.

Uso: scripts/test-desktop.py <immagine.img> <bios|uefi> <cartella-risultati>

Avvia l'immagine senza modificarla, entra come utente "live" dalla console
seriale, controlla che i programmi del desktop siano in esecuzione e salva
alcuni screenshot. Richiede qemu-system-x86_64, OVMF e python3-pil.
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

BOOT_TIMEOUT = 300
DESKTOP_TIMEOUT = 120
PROCESSES = ["lightdm", "Xorg", "xfce4-session", "xfwm4", "xfce4-panel", "xfdesktop"]


def connect(path):
    for _ in range(100):
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            return s
        except OSError:
            s.close()
            time.sleep(0.1)
    raise RuntimeError(f"QEMU non risponde su {path}")


class Serial:
    def __init__(self, sock):
        self.sock, self.buf = sock, ""
        sock.settimeout(1)

    def expect(self, pattern, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            m = re.search(pattern, self.buf)
            if m:
                before, self.buf = self.buf[: m.start()], self.buf[m.end():]
                return before, m
            try:
                data = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not data:
                raise RuntimeError("QEMU si e' chiuso durante la prova")
            self.buf += data.decode("utf-8", "replace").replace("\r", "")
        raise TimeoutError(f"non trovato {pattern!r}; ultimo testo:\n{self.buf[-3000:]}")

    def send(self, text):
        self.sock.sendall(text.encode())

    def run(self, command, timeout=30):
        self.send(f"{command}; echo __RC$?__\n")
        out, m = self.expect(r"__RC(\d+)__", timeout)
        return int(m.group(1)), out.partition("\n")[2].strip()

    def root(self, command, timeout=30):
        """Come run, ma da amministratore con doas."""
        self.send(f"doas {command}; echo __RC$?__\n")
        self.expect(r"[Pp]assword.*?:", timeout)
        self.send("live\n")
        out, _ = self.expect(r"__RC(\d+)__", timeout)
        return out.strip()


class Qmp:
    def __init__(self, sock):
        self.f = sock.makefile("rw")
        self.f.readline()
        self.call("qmp_capabilities")

    def call(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.f.flush()
        while True:
            reply = json.loads(self.f.readline())
            if "error" in reply:
                raise RuntimeError(reply["error"])
            if "return" in reply:
                return reply["return"]


def main():
    img, mode, outdir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    outdir.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.mkdtemp()
    kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
    cmd = ["qemu-system-x86_64", "-m", "4096", "-smp", "2", "-vga", "std", "-display", "none"]
    cmd += ["-accel", "kvm", "-cpu", "host"] if kvm else ["-accel", "tcg"]
    if mode == "uefi":
        cmd += ["-bios", os.environ.get("OVMF", "/usr/share/ovmf/OVMF.fd")]
    cmd += [
        "-drive", f"file={img},format=raw,if=virtio,snapshot=on",
        "-netdev", "user,id=n0", "-device", "virtio-net-pci,netdev=n0",
        "-usb", "-device", "usb-tablet",
        "-chardev", f"socket,id=s0,path={tmp}/serial,server=on,wait=off,logfile={outdir}/serial.log",
        "-serial", "chardev:s0",
        "-qmp", f"unix:{tmp}/qmp,server=on,wait=off",
    ]
    qemu = subprocess.Popen(cmd)
    say = lambda text: print(f"[{mode}] {text}", flush=True)
    try:
        serial, qmp = Serial(connect(f"{tmp}/serial")), Qmp(connect(f"{tmp}/qmp"))

        def shot(name):
            png = Path(tmp, f"{name}.png").resolve()
            qmp.call("screendump", filename=str(png), format="png")
            im = Image.open(png).convert("RGB")
            im.save(outdir / f"{name}.png")
            im.save(outdir / f"{name}.jpg", quality=72)
            say(f"screenshot {name}: {im.width}x{im.height}")

        t0 = time.monotonic()
        serial.expect(r"ByssOS/amd64 \(byssos\)[\s\S]*login:", BOOT_TIMEOUT)
        say(f"login pronto dopo {time.monotonic() - t0:.0f}s")
        serial.send("live\n")
        serial.expect(r"Password:", 20)
        serial.send("live\n")
        # Il profilo interroga il terminale e scarta quello che si scrive
        # prima del prompt
        serial.expect(r"live@byssos:\S* \$ ", 60)
        serial.run("true")

        missing = PROCESSES
        end = time.monotonic() + DESKTOP_TIMEOUT
        while missing and time.monotonic() < end:
            missing = [p for p in PROCESSES if serial.run(f"pgrep -x {p} >/dev/null")[0]]
            time.sleep(2)
        time.sleep(12)
        shot("1-benvenuto")
        if missing:
            say(f"ERRORE: processi non avviati: {' '.join(missing)}")
            for c in ("tail -60 /var/log/lightdm/lightdm.log", "tail -30 /var/log/lightdm/x-0.log",
                      "tail -30 /var/log/messages"):
                say(f"# {c}\n{serial.root(c)}")
            for c in ("ps ax | tail -40", "tail -40 /var/log/Xorg.0.log", "tail -40 ~/.xsession-errors", "tail -40 ~/.cache/byssos-stanze.log"):
                say(f"$ {c}\n{serial.run(c)[1]}")
            return 1
        say(f"desktop avviato dopo {time.monotonic() - t0:.0f}s")

        for c in ("cat /etc/byssos-release", "byssos-software", "df -h / | tail -1",
                  "grep -E '\\(EE\\)|Loading.*drivers' /var/log/Xorg.0.log | tail -12",
                  "ps axo comm | sort | uniq -c | sort -rn | head -50 | xargs"):
            say(f"$ {c}\n{serial.run(c)[1]}")

        serial.run("export DISPLAY=:0 LANG=it_IT.UTF-8 DBUS_SESSION_BUS_ADDRESS=$(procstat -e $(pgrep -x xfce4-panel) | tr ' ' '\\n' | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p')")
        serial.run("pkill -f benvenuto.py")
        if serial.run("pgrep -f stanze.py >/dev/null")[0]:
            say("ERRORE: interfaccia Stanze non avviata\n" + serial.run("cat ~/.cache/byssos-stanze.log; ls -la /usr/local/lib/byssos")[1])
            shot("errore")
            return 1
        time.sleep(3)
        shot("2-casa")
        rc, out = serial.run("byssos-stanze vai sviluppo")
        if rc:
            say(f"ERRORE: byssos-stanze: {out}")
            return 1
        for c in ("xfce4-terminal", "thunar", "mousepad"):
            serial.run(f"({c} >/dev/null 2>&1 &)")
            time.sleep(4)
        shot("3-sviluppo")
        serial.run("byssos-stanze cerca")
        time.sleep(3)
        shot("4-cerca")
        errori = serial.run("cat ~/.cache/byssos-stanze.log")[1]
        say(f"registro di Stanze: {errori or 'vuoto'}")
        if "Traceback" in errori:
            say("ERRORE: Stanze ha segnalato un errore")
            return 1
        say("OK")
        return 0
    except (TimeoutError, RuntimeError) as e:
        say(f"ERRORE: {e}")
        try:
            shot("errore")
        except Exception:
            pass
        return 1
    finally:
        qemu.kill()
        qemu.wait()


sys.exit(main())
