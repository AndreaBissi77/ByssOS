"""Parti condivise dai programmi grafici di ByssOS."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

QUI = Path(__file__).resolve().parent
LISTE = Path(os.environ.get("BYSSOS_LISTS", "/usr/local/share/byssos/packages"))
STANZE = json.loads((QUI / "stanze.json").read_text(encoding="utf-8"))


def carica_stile():
    css = Gtk.CssProvider()
    css.load_from_path(str(QUI / "stile.css"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


def icona(tracciato, colore, lato=22):
    """Immagine ricavata da un tracciato SVG di 24x24, disegnato a contorno."""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{lato}" height="{lato}" viewBox="0 0 24 24">'
        f'<path d="{tracciato}" fill="none" stroke="{colore}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.write(svg.encode())
    loader.close()
    return loader.get_pixbuf()


def etichetta(testo, classe=None, **proprieta):
    w = Gtk.Label(label=testo, xalign=0, **proprieta)
    if classe:
        w.get_style_context().add_class(classe)
    return w


def finestra_trasparente(finestra):
    visuale = finestra.get_screen().get_rgba_visual()
    if visuale:
        finestra.set_visual(visuale)
    finestra.set_app_paintable(True)


def avvia(comando):
    """Avvia un programma indipendente da questo processo."""
    try:
        subprocess.Popen(comando, start_new_session=True, cwd=Path.home())
    except OSError as errore:
        print(f"byssos: impossibile avviare {comando[0]}: {errore}", flush=True)


def installa(categorie):
    avvia(["xfce4-terminal", "--title=ByssOS Software", "--hold",
           "-x", "byssos-software", "installa", *categorie])


def pacchetti(categoria):
    for lista in LISTE.glob(f"[2-9]*-{categoria}.txt"):
        righe = lista.read_text(encoding="utf-8").splitlines()
        return [p for r in righe if (p := r.split("#")[0].strip())]
    return []


def installati():
    """Nomi dei pacchetti installati, vuoto se pkg non risponde."""
    if not shutil.which("pkg"):
        return set()
    try:
        r = subprocess.run(["pkg", "query", "-a", "%n"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return set(r.stdout.split())


def nomi_app(app):
    ident = (app.get_id() or "").lower().removesuffix(".desktop")
    return ident, ident.rsplit(".", 1)[-1], os.path.basename(app.get_executable() or "").lower()


def applicazioni(nomi):
    """Applicazioni installate, nell'ordine richiesto, cercate per nome."""
    tutte = [a for a in Gio.AppInfo.get_all() if a.should_show()]
    trovate = []
    for nome in nomi:
        # Il nome del file .desktop conta piu' del comando: piu' voci diverse
        # possono avviare lo stesso programma.
        for app in sorted(tutte, key=lambda a: nome not in nomi_app(a)[:2]):
            if nome in nomi_app(app) and app not in trovate:
                trovate.append(app)
                break
    return trovate


def immagine_app(app, lato):
    img = Gtk.Image()
    gicon = app.get_icon() or Gio.ThemedIcon.new("application-x-executable")
    img.set_from_gicon(gicon, Gtk.IconSize.DIALOG)
    img.set_pixel_size(lato)
    return img
