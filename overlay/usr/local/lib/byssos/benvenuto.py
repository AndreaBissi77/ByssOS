#!/usr/bin/env python3
"""Benvenuto di ByssOS: scelta delle categorie di programmi.

Con --primo-avvio si apre solo la prima volta.
"""

import math
import shutil
import sys
import threading
from pathlib import Path

from comune import (
    STANZE, GLib, Gtk, carica_stile, etichetta, installa, installati, pacchetti,
)

FATTO = Path(GLib.get_user_config_dir()) / "byssos" / "benvenuto-visto"
GB = 1000 ** 3


def esa(colore):
    return tuple(int(colore[i:i + 2], 16) / 255 for i in (1, 3, 5))


def disegna(area, cr, forma):
    """Una figura semplice per ogni categoria, in blu profondo."""
    w, h = area.get_allocated_width(), area.get_allocated_height()
    lato = min(w, h)
    cr.translate((w - lato) / 2, (h - lato) / 2)
    cr.scale(lato / 200, lato / 200)
    cr.set_source_rgb(*esa("#06182a"))
    if forma == "cybersecurity":
        for s, regola in ((1, None), (0.66, "vuoto")):
            cr.save()
            cr.translate(100, 102)
            cr.scale(s, s)
            cr.move_to(0, -94)
            cr.line_to(88, -56)
            cr.curve_to(92, 30, 62, 74, 0, 96)
            cr.curve_to(-62, 74, -92, 30, -88, -56)
            cr.close_path()
            cr.restore()
            if regola:
                cr.set_source_rgb(*esa("#7fe9d6"))
                cr.save()
                cr.clip()
                cr.rectangle(100, 0, 100, 200)
                cr.fill()
                cr.restore()
            else:
                cr.fill()
    elif forma == "sviluppo":
        cr.set_line_width(26)
        cr.set_line_cap(1)
        cr.set_line_join(1)
        for x in ((64, 14, 64), (136, 186, 136)):
            cr.move_to(x[0], 48)
            cr.line_to(x[1], 100)
            cr.line_to(x[2], 152)
        cr.stroke()
    elif forma == "progettazione":
        for punti, alfa in (((100, 10, 184, 56, 100, 102, 16, 56), None),
                            ((16, 64, 96, 108, 96, 196, 16, 150), 1),
                            ((184, 64, 104, 108, 104, 196, 184, 150), 0.72)):
            if alfa:
                cr.set_source_rgba(*esa("#06182a"), alfa)
            else:
                cr.set_source_rgba(1, 1, 1, 0.75)
            for i in range(0, 8, 2):
                cr.line_to(punti[i], punti[i + 1])
            cr.close_path()
            cr.fill()
    else:
        for x, y, alfa in ((100, 66, 0.85), (66, 126, 0.6), (134, 126, 0.4)):
            cr.set_source_rgba(*esa("#06182a"), alfa)
            cr.arc(x, y, 58, 0, 2 * math.pi)
            cr.fill()


class Benvenuto(Gtk.Window):
    def __init__(self):
        super().__init__(title="Benvenuto in ByssOS")
        self.get_style_context().add_class("benvenuto")
        self.fullscreen()
        self.connect("destroy", Gtk.main_quit)
        self.connect("key-press-event", lambda _f, e: e.keyval == 0xFF1B and self.chiudi())
        disco = shutil.disk_usage("/")
        self.capienza, self.usati = disco.total / GB, disco.used / GB
        self.categorie = [s for s in STANZE if s["id"] != "casa"]
        self.scelte, self.presenti = set(), set()

        larghezza = self.get_screen().get_width()
        riga = Gtk.Box()
        lato = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=36, spacing=0)
        lato.set_size_request(min(400, larghezza // 3), -1)
        lato.pack_start(etichetta("Che cosa ci fai con ByssOS?", "titolo", wrap=True, max_width_chars=14), False, False, 0)
        lato.pack_start(etichetta("Accendi quello che ti serve. Il resto non occupa spazio, e puoi cambiare idea quando vuoi.",
                                  "testo", wrap=True, max_width_chars=30, margin_top=18), False, False, 0)
        lato.pack_start(Gtk.Box(), True, True, 0)
        self.totale = etichetta("", "totale")
        self.nota = etichetta("", "piccolo", wrap=True, max_width_chars=34)
        self.striscia = Gtk.DrawingArea(margin_top=12, margin_bottom=22)
        self.striscia.set_size_request(-1, 20)
        self.striscia.connect("draw", self.disegna_striscia)
        for w in (self.totale, self.nota, self.striscia):
            lato.pack_start(w, False, False, 0)
        self.conferma = Gtk.Button(label="")
        self.conferma.get_style_context().add_class("conferma")
        self.conferma.connect("clicked", self.procedi)
        self.salta = Gtk.Button(label="Decido più tardi", margin_top=8)
        self.salta.get_style_context().add_class("salta")
        self.salta.connect("clicked", lambda _b: self.chiudi())
        lato.pack_start(self.conferma, False, False, 0)
        lato.pack_start(self.salta, False, False, 0)
        riga.pack_start(lato, False, False, 0)

        griglia = Gtk.Grid(row_homogeneous=True, column_homogeneous=True)
        self.stati = {}
        for i, s in enumerate(self.categorie):
            griglia.attach(self.blocco(s), i % 2, i // 2, 1, 1)
        riga.pack_start(griglia, True, True, 0)
        self.add(riga)
        self.aggiorna()
        self.connect("map-event", lambda *_: self.present())
        threading.Thread(target=lambda: GLib.idle_add(self.rileva, installati()), daemon=True).start()

    def blocco(self, s):
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        testa = Gtk.Box()
        testa.pack_start(etichetta(s["nome"], "nome"), True, True, 0)
        stato = etichetta("No", "scelta")
        testa.pack_end(stato, False, False, 0)
        v.pack_start(testa, False, False, 0)
        figura = Gtk.DrawingArea(halign=Gtk.Align.END)
        figura.set_size_request(150, 90)
        figura.connect("draw", disegna, s["id"])
        v.pack_start(figura, True, True, 0)
        v.pack_start(etichetta(f"{s['esempi']} e altri", "esempi", wrap=True), False, False, 0)
        v.pack_start(etichetta(f"circa {s['gb']} GB", "peso"), False, False, 0)
        b = Gtk.Button(hexpand=True, vexpand=True)
        b.add(v)
        b.get_style_context().add_class("blocco")
        b.get_style_context().add_class(s["id"])
        b.connect("clicked", self.cambia, s["id"])
        self.stati[s["id"]] = (b, stato)
        return b

    def rileva(self, trovati):
        """Le categorie gia' complete non si possono scegliere di nuovo."""
        for s in self.categorie:
            lista = pacchetti(s["categoria"])
            if trovati and lista and all(p in trovati for p in lista):
                self.presenti.add(s["id"])
                self.scelte.discard(s["id"])
        self.aggiorna()

    def cambia(self, _b, ident):
        if ident not in self.presenti:
            self.scelte ^= {ident}
            self.aggiorna()

    def aggiorna(self):
        for s in self.categorie:
            _b, stato = self.stati[s["id"]]
            si = s["id"] in self.scelte
            stato.set_text("Installato" if s["id"] in self.presenti else "Sì" if si else "No")
            stile = stato.get_style_context()
            (stile.add_class if si else stile.remove_class)("si")
        self.previsti = self.usati + sum(s["gb"] for s in self.categorie if s["id"] in self.scelte)
        self.totale.set_text(f"{self.previsti:.0f} GB")
        n, basta = len(self.scelte), self.previsti < self.capienza * 0.95
        self.nota.set_text(f"su {self.capienza:.0f} GB, sistema compreso" if basta
                           else f"Troppo per questo disco da {self.capienza:.0f} GB: scegli meno categorie o usa un disco più grande.")
        self.conferma.set_label("Scegli almeno una categoria" if not n else "Installa una categoria" if n == 1 else f"Installa {n} categorie")
        self.conferma.set_sensitive(bool(n) and basta)
        self.striscia.queue_draw()

    def disegna_striscia(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        cr.set_source_rgb(*esa("#1c4260"))
        cr.rectangle(0, 0, w, h)
        cr.fill()
        x = 0
        for quota, colore in [(self.usati, "#e6f4f6")] + [(s["gb"], s["colore"]) for s in self.categorie if s["id"] in self.scelte]:
            largo = w * quota / max(self.capienza, self.previsti)
            cr.set_source_rgb(*esa(colore))
            cr.rectangle(x, 0, largo, h)
            cr.fill()
            x += largo

    def procedi(self, _b):
        installa([s["categoria"] for s in self.categorie if s["id"] in self.scelte])
        self.chiudi()

    def chiudi(self):
        FATTO.parent.mkdir(parents=True, exist_ok=True)
        FATTO.touch()
        self.destroy()


if __name__ == "__main__":
    if "--primo-avvio" in sys.argv and FATTO.exists():
        sys.exit(0)
    carica_stile()
    Benvenuto().show_all()
    Gtk.main()
