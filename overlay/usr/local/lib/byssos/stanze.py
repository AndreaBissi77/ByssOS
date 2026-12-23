#!/usr/bin/env python3
"""Stanze, l'interfaccia di ByssOS.

Ogni attivita' ha una stanza (uno spazio di lavoro) e le finestre al suo
interno si dispongono da sole. Il programma resta in esecuzione; un secondo
avvio con un comando lo passa a quello gia' attivo:

    stanze.py vai sviluppo      cambia stanza (nome o numero da 1 a 5)
    stanze.py manda grafica     sposta la finestra attiva in una stanza
    stanze.py disposizione una  principale, colonne, una, libera
    stanze.py primo             mette la finestra attiva al primo posto
    stanze.py cerca             apre la ricerca
"""

import json
import locale
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("GdkX11", "3.0")
gi.require_version("Wnck", "3.0")
from comune import (  # noqa: E402
    STANZE, Gdk, Gio, GLib, Gtk, applicazioni, avvia, carica_stile, etichetta,
    finestra_trasparente, icona, immagine_app, installa, installati, pacchetti,
)
from gi.repository import GdkX11, Wnck  # noqa: E402,F401
from disposizione import MODI, disponi  # noqa: E402

try:  # da GLib 2.80 la classe sta in un modulo separato
    gi.require_version("GioUnix", "2.0")
    from gi.repository import GioUnix
    DesktopAppInfo = GioUnix.DesktopAppInfo
except (ImportError, ValueError, AttributeError):
    DesktopAppInfo = Gio.DesktopAppInfo

MARGINE = 12
BARRA = 228
BARRA_STRETTA = 204  # sugli schermi sotto i 1200 pixel
TESTATA = 56
STATO = 40  # altezza del pannello Xfce con rete, volume e batteria
CHIARO, SCURO = "#e6f4f6", "#04211f"
MEMORIA = Path(GLib.get_user_config_dir()) / "byssos" / "stanze.json"

SPEGNI = "M12 3v8M7 6.2a8 8 0 1 0 10 0"
LENTE = "M11 4.5a6.5 6.5 0 1 1 0 13a6.5 6.5 0 0 1 0-13zM16 16l4.5 4.5"


def riserva_bordo(finestra, sinistra, alto, inizio, fine):
    """Chiede al gestore delle finestre di non coprire barra e testata."""
    xid = finestra.get_window().get_xid()
    v = [sinistra, 0, alto, 0] + ([inizio, fine, 0, 0, 0, 0, 0, 0] if sinistra else [0, 0, 0, 0, inizio, fine, 0, 0])
    subprocess.run(
        ["xprop", "-id", str(xid), "-f", "_NET_WM_STRUT_PARTIAL", "32c",
         "-set", "_NET_WM_STRUT_PARTIAL", ", ".join(map(str, v))], check=False)


def fissa(classe, tipo=Gdk.WindowTypeHint.DOCK):
    f = Gtk.Window(type=Gtk.WindowType.TOPLEVEL, decorated=False, resizable=False,
                   skip_taskbar_hint=True, skip_pager_hint=True, type_hint=tipo)
    finestra_trasparente(f)
    f.get_style_context().add_class(classe)
    f.stick()
    return f


class Barra:
    """Barra laterale con le stanze, la ricerca e l'orologio."""

    def __init__(self, shell):
        self.shell = shell
        self.finestra = fissa("barra")
        self.finestra.set_title("ByssOS, stanze")
        self.finestra.set_accept_focus(False)
        self.scatola = None
        self.voci = []

    def costruisci(self, stretta):
        if self.scatola:
            self.finestra.remove(self.scatola)
        self.scatola = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.scatola.get_style_context().add_class("contenuto")
        self.scatola.pack_start(etichetta("ByssOS", "marchio"), False, False, 0)
        self.voci = []
        for i, s in enumerate(STANZE):
            riga = Gtk.Box(spacing=12)
            img = Gtk.Image()
            riga.pack_start(img, False, False, 0)
            conto = etichetta("", "conto")
            riga.pack_start(etichetta(s["nome"]), True, True, 0)
            if not stretta:
                riga.pack_end(conto, False, False, 0)
            b = Gtk.Button()
            b.add(riga)
            b.set_tooltip_text(f"{s['nome']} (Super+{i + 1})")
            b.get_accessible().set_name(s["nome"])
            b.get_style_context().add_class("voce")
            b.connect("clicked", lambda _b, n=i: self.shell.vai(n))
            self.scatola.pack_start(b, False, False, 0)
            self.voci.append((b, img, conto, s))
        self.scatola.pack_start(Gtk.Box(), True, True, 0)
        riga = Gtk.Box(spacing=12)
        riga.pack_start(Gtk.Image.new_from_pixbuf(icona(LENTE, CHIARO, 20)), False, False, 0)
        riga.pack_start(etichetta("Cerca o apri"), True, True, 0)
        b = Gtk.Button()
        b.add(riga)
        b.set_tooltip_text("Cerca o apri (Super+Spazio)")
        b.get_accessible().set_name("Cerca o apri")
        b.get_style_context().add_class("cerca")
        b.connect("clicked", lambda _b: self.shell.ricerca.apri())
        self.scatola.pack_start(b, False, False, 0)
        self.ora = etichetta("", "ora")
        self.data = etichetta("", "data")
        riga = Gtk.Box()
        riga.pack_start(self.ora, True, True, 0)
        b = Gtk.Button(valign=Gtk.Align.END)
        b.add(Gtk.Image.new_from_pixbuf(icona(SPEGNI, CHIARO, 22)))
        b.set_tooltip_text("Esci, riavvia o spegni")
        b.get_accessible().set_name("Esci, riavvia o spegni")
        b.get_style_context().add_class("spegni")
        b.connect("clicked", lambda _b: avvia(["xfce4-session-logout"]))
        riga.pack_end(b, False, False, 0)
        self.scatola.pack_start(riga, False, False, 0)
        self.scatola.pack_start(self.data, False, False, 0)
        self.finestra.add(self.scatola)
        self.scatola.show_all()
        self.batti()

    def batti(self):
        adesso = time.localtime()
        self.ora.set_text(time.strftime("%H:%M", adesso))
        self.data.set_text(time.strftime("%A ", adesso) + str(adesso.tm_mday) + time.strftime(" %B", adesso))
        return True

    def aggiorna(self, attiva, conti):
        for i, (b, img, conto, s) in enumerate(self.voci):
            stile = b.get_style_context()
            (stile.add_class if i == attiva else stile.remove_class)("attiva")
            img.set_from_pixbuf(icona(s["icona"], SCURO if i == attiva else CHIARO))
            conto.set_text(str(conti[i]) if conti[i] else "")


class Testata:
    """Nome della stanza e scelta della disposizione."""

    def __init__(self, shell):
        self.shell = shell
        self.finestra = fissa("testata")
        self.finestra.set_title("ByssOS, disposizione")
        self.finestra.set_accept_focus(False)
        riga = Gtk.Box(spacing=12)
        riga.get_style_context().add_class("contenuto")
        self.nome = etichetta("", "titolo")
        self.nota = etichetta("", "nota", ellipsize=3)
        riga.pack_start(self.nome, False, False, 0)
        riga.pack_start(self.nota, True, True, 0)
        self.bottoni = {}
        for modo, testo in MODI.items():
            b = Gtk.Button(label=testo)
            b.get_style_context().add_class("modo")
            b.connect("clicked", lambda _b, m=modo: self.shell.disposizione(m))
            riga.pack_start(b, False, False, 0)
            self.bottoni[modo] = b
        self.finestra.add(riga)
        riga.show_all()

    def aggiorna(self, stanza, n, modo):
        self.nome.set_text(stanza["nome"])
        if n == 0:
            nota = stanza["descrizione"]
        elif modo == "libera":
            nota = "le finestre stanno dove le metti"
        else:
            nota = "una finestra" if n == 1 else f"{n} finestre, disposte da sole"
        self.nota.set_text(nota)
        for m, b in self.bottoni.items():
            stile = b.get_style_context()
            (stile.add_class if m == modo else stile.remove_class)("attiva")


class Invito:
    """Contenuto di una stanza vuota: i programmi da aprire li'."""

    def __init__(self, shell):
        self.shell = shell
        self.finestra = fissa("invito", Gdk.WindowTypeHint.UTILITY)
        self.finestra.set_title("ByssOS, stanza vuota")
        self.finestra.set_keep_below(True)
        self.finestra.set_accept_focus(False)
        self.scatola = None

    def mostra(self, stanza, area, presenti):
        self.nascondi()
        x, y, w, h = area
        self.scatola = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22,
                               valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        griglia = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                              max_children_per_line=4, min_children_per_line=min(4, max(2, w // 200)),
                              column_spacing=12, row_spacing=12)
        app_stanza = applicazioni(stanza["app"])[:8]
        titolo = "Apri qualcosa qui" if app_stanza else "Questa stanza è ancora vuota"
        self.scatola.pack_start(etichetta(titolo, "invito-titolo", halign=Gtk.Align.CENTER), False, False, 0)
        for app in app_stanza:
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            v.pack_start(immagine_app(app, 52), False, False, 0)
            v.pack_start(Gtk.Label(label=app.get_display_name(), ellipsize=3, max_width_chars=14), False, False, 0)
            b = Gtk.Button()
            b.add(v)
            b.get_style_context().add_class("app")
            b.connect("clicked", lambda _b, a=app: self.shell.apri(a))
            griglia.add(b)
        self.scatola.pack_start(griglia, False, False, 0)
        lista = pacchetti(stanza["categoria"])
        mancano = len([p for p in lista if p not in presenti])
        if presenti and mancano and stanza["id"] != "casa":
            testo = f"Installa i programmi di {stanza['nome']}, circa {stanza['gb']} GB"
            if mancano < len(lista):
                testo = f"Completa {stanza['nome']}: mancano {mancano} programmi"
            b = Gtk.Button(label=testo, halign=Gtk.Align.CENTER)
            b.get_style_context().add_class("installa")
            b.connect("clicked", lambda _b: installa([stanza["categoria"]]))
            self.scatola.pack_start(b, False, False, 0)
        self.finestra.add(self.scatola)
        self.finestra.set_size_request(w, h)
        self.finestra.move(x, y)
        self.finestra.show_all()

    def nascondi(self):
        self.finestra.hide()
        if self.scatola:
            self.finestra.remove(self.scatola)
            self.scatola.destroy()
            self.scatola = None


class Ricerca:
    """Finestra di ricerca: programmi, stanze, comandi e file."""

    def __init__(self, shell):
        self.shell = shell
        self.finestra = Gtk.Window(decorated=False, resizable=False, skip_taskbar_hint=True,
                                   skip_pager_hint=True, type_hint=Gdk.WindowTypeHint.DIALOG)
        self.finestra.set_title("Cerca o apri")
        finestra_trasparente(self.finestra)
        self.finestra.get_style_context().add_class("ricerca")
        self.finestra.set_keep_above(True)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        v.get_style_context().add_class("contenuto")
        self.testo = Gtk.Entry(placeholder_text="Scrivi un programma, un file o un comando", has_frame=False)
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        v.pack_start(self.testo, False, False, 0)
        v.pack_start(self.lista, False, False, 0)
        self.finestra.add(v)
        self.testo.connect("changed", lambda _e: self.cerca())
        self.testo.connect("activate", lambda _e: self.esegui(self.lista.get_selected_row()))
        self.lista.connect("row-activated", lambda _l, r: self.esegui(r))
        self.finestra.connect("key-press-event", self.tasto)
        self.finestra.connect("focus-out-event", lambda *_: self.chiudi())
        self.finestra.connect("delete-event", lambda *_: self.chiudi() or True)
        self.comandi = [
            ("Impostazioni", "schermo, tastiera, aspetto", "preferences-system", lambda: avvia(["xfce4-settings-manager"])),
            ("Installa programmi", "scegli le categorie di ByssOS", "system-software-install", lambda: avvia(["byssos-benvenuto"])),
            ("Blocca lo schermo", "serve la password per rientrare", "system-lock-screen", lambda: avvia(["xflock4"])),
            ("Esci, riavvia o spegni", "chiude la sessione", "system-shutdown", lambda: avvia(["xfce4-session-logout"])),
        ]
        self.file = []

    def leggi_file(self):
        trovati, radice = [], Path.home()
        for cartella, sotto, nomi in os.walk(radice):
            sotto[:] = [s for s in sotto if not s.startswith(".")]
            if len(Path(cartella).relative_to(radice).parts) >= 4:
                sotto[:] = []
            trovati += [os.path.join(cartella, n) for n in nomi if not n.startswith(".")]
            if len(trovati) > 20000:
                break
        self.file = trovati

    def apri(self):
        threading.Thread(target=self.leggi_file, daemon=True).start()
        self.testo.set_text("")
        self.cerca()
        x, y, w, h = self.shell.area
        larg = min(640, w)
        self.finestra.set_size_request(larg, -1)
        self.finestra.move(x + (w - larg) // 2, y + max(20, h // 8))
        self.finestra.show_all()
        self.finestra.present_with_time(GdkX11.x11_get_server_time(self.finestra.get_window()))
        self.testo.grab_focus()

    def chiudi(self):
        self.finestra.hide()

    def tasto(self, _f, evento):
        if evento.keyval == Gdk.KEY_Escape:
            self.chiudi()
            return True
        if evento.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            righe = self.lista.get_children()
            if righe:
                r = self.lista.get_selected_row()
                i = (r.get_index() if r else -1) + (1 if evento.keyval == Gdk.KEY_Down else -1)
                self.lista.select_row(righe[i % len(righe)])
            return True
        return False

    def risultati(self, q):
        out = []
        if not q:
            for a in applicazioni(self.shell.stanza["app"])[:4]:
                out.append((a.get_display_name(), a.get_description() or "", a.get_icon(), lambda a=a: self.shell.apri(a)))
            for t, d, i, f in self.comandi[:3]:
                out.append((t, d, Gio.ThemedIcon.new(i), f))
            return out
        for i, s in enumerate(STANZE):
            if s["nome"].lower().startswith(q):
                out.append((f"Vai in {s['nome']}", s["descrizione"], Gio.ThemedIcon.new("go-next"), lambda i=i: self.shell.vai(i)))
        for gruppo in DesktopAppInfo.search(q):
            for ident in gruppo:
                try:
                    a = DesktopAppInfo.new(ident)
                except TypeError:  # voce senza programma installato
                    continue
                if a and a.should_show():
                    out.append((a.get_display_name(), a.get_description() or "", a.get_icon(), lambda a=a: self.shell.apri(a)))
        for t, d, i, f in self.comandi:
            if q in t.lower():
                out.append((t, d, Gio.ThemedIcon.new(i), f))
        casa = str(Path.home())
        for p in self.file:
            if len(out) >= 7:
                break
            if q in os.path.basename(p).lower():
                tipo, _ = Gio.content_type_guess(p, None)
                out.append((os.path.basename(p), os.path.dirname(p).replace(casa, "Casa", 1),
                            Gio.content_type_get_icon(tipo), lambda p=p: avvia(["xdg-open", p])))
        return out[:7]

    def cerca(self):
        for r in self.lista.get_children():
            self.lista.remove(r)
        voci = self.risultati(self.testo.get_text().strip().lower())
        for titolo, sotto, gicon, azione in voci:
            riga = Gtk.Box(spacing=14)
            img = Gtk.Image()
            img.set_from_gicon(gicon or Gio.ThemedIcon.new("application-x-executable"), Gtk.IconSize.DND)
            img.set_pixel_size(32)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            v.pack_start(etichetta(titolo, "riga-titolo", ellipsize=3), False, False, 0)
            if sotto:
                v.pack_start(etichetta(sotto, "riga-nota", ellipsize=3), False, False, 0)
            riga.pack_start(img, False, False, 0)
            riga.pack_start(v, True, True, 0)
            r = Gtk.ListBoxRow()
            r.azione = azione
            r.add(riga)
            self.lista.add(r)
        if not voci:
            r = Gtk.ListBoxRow(selectable=False, activatable=False)
            r.add(etichetta("Nessun risultato", "riga-nota"))
            self.lista.add(r)
        self.lista.show_all()
        if voci:
            self.lista.select_row(self.lista.get_row_at_index(0))

    def esegui(self, riga):
        azione = getattr(riga, "azione", None)
        self.chiudi()
        if azione:
            azione()


class Shell(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.byssos.Stanze",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.pronta = False
        self.ordine = [[] for _ in STANZE]
        self.modi = {s["id"]: "principale" for s in STANZE}
        self.area = (0, 0, 800, 600)
        self.presenti = set()
        self.attesa = 0
        self.controllo = 0
        self.invito_per = None

    # ---- avvio

    def prepara(self):
        self.hold()
        self.pronta = True
        carica_stile()
        try:
            self.modi.update({k: v for k, v in json.loads(MEMORIA.read_text()).items() if k in self.modi and v in MODI})
        except (OSError, ValueError, AttributeError):
            pass
        Wnck.set_client_type(Wnck.ClientType.PAGER)
        self.schermo = Wnck.Screen.get_default()
        self.barra, self.testata = Barra(self), Testata(self)
        self.invito, self.ricerca = Invito(self), Ricerca(self)
        self.schermo.force_update()
        self.schermo.change_workspace_count(len(STANZE))
        for f in self.schermo.get_windows():
            self.osserva(f)
        self.schermo.connect("window-opened", self.aperta)
        self.schermo.connect("window-closed", lambda *_: self.programma())
        self.schermo.connect("active-workspace-changed", lambda *_: self.programma())
        self.schermo.connect("workspace-created", lambda *_: self.programma())
        gdk = Gdk.Screen.get_default()
        gdk.connect("size-changed", lambda *_: self.misura())
        gdk.connect("monitors-changed", lambda *_: self.misura())
        GLib.timeout_add_seconds(5, self.barra.batti)
        GLib.timeout_add_seconds(20, self.leggi_pacchetti)
        self.misura()
        self.leggi_pacchetti()

    def leggi_pacchetti(self):
        def fine(trovati):
            if trovati != self.presenti:
                self.presenti = trovati
                self.invito_per = None
                self.programma()
        threading.Thread(target=lambda: GLib.idle_add(fine, installati()), daemon=True).start()
        return True

    def misura(self):
        schermo = Gdk.Display.get_default()
        monitor = schermo.get_primary_monitor() or schermo.get_monitor(0)
        g = monitor.get_geometry()
        stretta = g.width < 1200
        largo = BARRA_STRETTA if stretta else BARRA
        m = MARGINE
        self.barra.costruisci(stretta)
        self.barra.finestra.set_size_request(largo, g.height - 3 * m - STATO)
        self.barra.finestra.resize(largo, g.height - 3 * m - STATO)
        self.barra.finestra.move(g.x + m, g.y + m)
        self.barra.finestra.show()
        x = g.x + 2 * m + largo
        w = g.x + g.width - m - x
        self.testata.finestra.set_size_request(w, TESTATA)
        self.testata.finestra.resize(w, TESTATA)
        self.testata.finestra.move(x, g.y + m)
        self.testata.finestra.show()
        y = g.y + 2 * m + TESTATA
        self.area = (x, y, w, g.y + g.height - m - y)
        riserva_bordo(self.barra.finestra, g.x + 2 * m + largo, 0, g.y, g.y + g.height - 1)
        riserva_bordo(self.testata.finestra, 0, g.y + 2 * m + TESTATA, x, g.x + g.width - 1)
        self.pannello(g, largo)
        self.invito_per = None
        self.programma()

    @staticmethod
    def pannello(g, largo):
        """Mette il pannello di stato di Xfce sotto la barra."""
        # Xfce indica il centro del pannello quando non e' agganciato a un bordo
        x = g.x + MARGINE + largo // 2
        y = g.y + g.height - MARGINE - STATO // 2
        for nome, tipo, valore in (("length", "uint", largo * 100 // g.width),
                                   ("position", "string", f"p=0;x={x};y={y}")):
            subprocess.run(["xfconf-query", "-c", "xfce4-panel", "-p", f"/panels/panel-1/{nome}",
                            "-n", "-t", tipo, "-s", str(valore)], check=False)

    # ---- finestre

    @property
    def stanza(self):
        return STANZE[self.numero()]

    def numero(self):
        s = self.schermo.get_active_workspace()
        return min(s.get_number(), len(STANZE) - 1) if s else 0

    def aperta(self, _schermo, finestra):
        self.osserva(finestra)
        self.programma()

    def osserva(self, finestra):
        finestra.connect("workspace-changed", lambda *_: self.programma())
        finestra.connect("state-changed", self.stato)

    def stato(self, _finestra, cambiato, _nuovo):
        interessa = Wnck.WindowState.MINIMIZED | Wnck.WindowState.FULLSCREEN | Wnck.WindowState.SKIP_TASKLIST
        if cambiato & interessa:
            self.programma()

    @staticmethod
    def disponibile(f):
        return (f.get_window_type() == Wnck.WindowType.NORMAL and not f.is_skip_tasklist()
                and not f.is_minimized() and not f.is_fullscreen() and not f.is_pinned()
                and f.get_transient() is None)

    def programma(self):
        """Raccoglie gli eventi vicini e ridispone una volta sola."""
        if self.attesa:
            GLib.source_remove(self.attesa)
        self.attesa = GLib.timeout_add(90, self.ridisponi)

    def ridisponi(self):
        self.attesa = 0
        per_stanza = [{} for _ in STANZE]
        for f in self.schermo.get_windows():
            s = f.get_workspace()
            if s and s.get_number() < len(STANZE) and self.disponibile(f):
                per_stanza[s.get_number()][f.get_xid()] = f
        for i, finestre in enumerate(per_stanza):
            tenute = [x for x in self.ordine[i] if x in finestre]
            self.ordine[i] = tenute + [x for x in finestre if x not in tenute]
        n = self.numero()
        qui, modo = per_stanza[n], self.modi[STANZE[n]["id"]]
        posti = []
        for xid, r in zip(self.ordine[n], disponi(modo, len(qui), self.area, MARGINE)):
            f = qui[xid]
            if not f.get_actions() & Wnck.WindowActions.RESIZE:
                continue
            if f.is_maximized():
                f.unmaximize()
            posti.append((f, r))
            self.sposta(f, r, r[0], r[1])
        if self.controllo:
            GLib.source_remove(self.controllo)
            self.controllo = 0
        if posti:
            self.controllo = GLib.timeout_add(120, self.verifica, posti)
        # Un programma a tutto schermo copre anche barra e testata
        pieno = any(f.is_fullscreen() and not f.is_minimized() and f.get_workspace() == self.schermo.get_active_workspace()
                    for f in self.schermo.get_windows())
        for fissa_ in (self.barra.finestra, self.testata.finestra):
            fissa_.set_visible(not pieno)
        self.barra.aggiorna(n, [len(o) for o in self.ordine])
        self.testata.aggiorna(STANZE[n], len(qui), modo)
        if qui:
            self.invito.nascondi()
            self.invito_per = None
        elif pieno:
            self.invito.nascondi()
            self.invito_per = None
        elif self.invito_per != n:
            self.invito.mostra(STANZE[n], self.area, self.presenti)
            self.invito_per = n
        return False

    @staticmethod
    def sposta(f, r, x, y):
        maschera = (Wnck.WindowMoveResizeMask.X | Wnck.WindowMoveResizeMask.Y
                    | Wnck.WindowMoveResizeMask.WIDTH | Wnck.WindowMoveResizeMask.HEIGHT)
        if tuple(f.get_geometry()) != tuple(r):
            f.set_geometry(Wnck.WindowGravity.STATIC, maschera, x, y, r[2], r[3])

    def verifica(self, posti):
        """Corregge una volta la posizione, misurando dove sono finite davvero.

        Lo scarto dipende dallo spessore dei bordi e dalla versione di xfwm4.
        Una finestra che non puo' rimpicciolirsi abbastanza resta comunque
        dentro lo schermo.
        """
        self.controllo = 0
        ax, _ay, aw, _ah = self.area
        for f, r in posti:
            if self.schermo.get_active_workspace() != f.get_workspace():
                continue
            x, y, w, _h = f.get_geometry()
            vx = max(ax, min(r[0], ax + aw - w))
            if (x, y) != (vx, r[1]):
                self.sposta(f, r, vx + vx - x if vx == r[0] else vx, 2 * r[1] - y)
        return False

    # ---- comandi

    def vai(self, n):
        s = self.schermo.get_workspace(n)
        if s:
            s.activate(GdkX11.x11_get_server_time(self.barra.finestra.get_window()))

    def disposizione(self, modo):
        self.modi[self.stanza["id"]] = modo
        try:
            MEMORIA.parent.mkdir(parents=True, exist_ok=True)
            MEMORIA.write_text(json.dumps(self.modi, indent=2))
        except OSError as errore:
            print(f"stanze: disposizione non salvata: {errore}", flush=True)
        self.programma()

    def apri(self, app):
        try:
            app.launch([], Gdk.Display.get_default().get_app_launch_context())
        except GLib.Error as errore:
            print(f"stanze: {errore.message}", flush=True)

    def primo(self):
        f, o = self.schermo.get_active_window(), self.ordine[self.numero()]
        if f and f.get_xid() in o:
            o.remove(f.get_xid())
            o.insert(0, f.get_xid())
            self.programma()

    def trova(self, nome):
        if nome.isdigit() and 1 <= int(nome) <= len(STANZE):
            return int(nome) - 1
        return next((i for i, s in enumerate(STANZE) if s["id"] == nome), None)

    def do_command_line(self, riga):
        argomenti = riga.get_arguments()[1:]
        if not self.pronta:
            self.prepara()
        if not argomenti:
            return 0
        comando, altri = argomenti[0], argomenti[1:]
        if comando == "cerca":
            self.ricerca.apri()
        elif comando == "primo":
            self.primo()
        elif comando == "disposizione" and altri and altri[0] in MODI:
            self.disposizione(altri[0])
        elif comando in ("vai", "manda") and altri and (n := self.trova(altri[0])) is not None:
            if comando == "vai":
                self.vai(n)
            elif f := self.schermo.get_active_window():
                f.move_to_workspace(self.schermo.get_workspace(n))
        else:
            riga.printerr(f"comando non valido: {' '.join(argomenti)}\n{__doc__}")
            return 2
        return 0


if __name__ == "__main__":
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    sys.exit(Shell().run(sys.argv))
