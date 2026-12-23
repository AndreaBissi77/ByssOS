# ByssOS

Sistema operativo desktop per PC (amd64) basato su FreeBSD 15.2 e Xfce, pensato per cybersecurity,
sviluppo software, progettazione e grafica.

**Stato: versione 0.1, sperimentale.** Si usa dal vivo, da chiavetta USB o in una macchina virtuale.
L'installazione su disco non c'è ancora.

## Scaricare l'immagine

1. Apri la pagina [Actions](../../actions/workflows/build.yml) e scegli l'ultima build riuscita
   (serve un account GitHub).
2. In fondo, sotto **Artifacts**, scarica `byssos-amd64`.
3. Estrai lo zip: contiene `byssos-<versione>-amd64.img.xz`, la sua impronta SHA-256 e l'elenco dei
   pacchetti.

## Provarla

### Macchina virtuale

Decomprimi il file `.img.xz` (7-Zip su Windows, `xz -d` altrove).

**QEMU**

```sh
qemu-img resize -f raw byssos-0.1.0-amd64.img 60G
qemu-system-x86_64 -m 4096 -smp 2 -accel kvm -drive file=byssos-0.1.0-amd64.img,format=raw,if=virtio
```

**VirtualBox**

```sh
VBoxManage convertfromraw byssos-0.1.0-amd64.img byssos.vdi
VBoxManage modifymedium byssos.vdi --resize 61440
```

Crea poi una macchina di tipo *FreeBSD (64 bit)* con almeno 4 GB di memoria e usa `byssos.vdi` come disco.

L'ingrandimento del disco serve per installare altri programmi: ByssOS occupa da solo tutto lo spazio
disponibile a ogni avvio.

### Chiavetta USB

Scrivi l'immagine con [balenaEtcher](https://etcher.balena.io), che accetta direttamente il file
`.img.xz`. **Tutto il contenuto della chiavetta viene cancellato.** Per avviare il PC dalla chiavetta
disattiva *Secure Boot* nel BIOS. File e impostazioni restano salvati sulla chiavetta.

### Accesso

Il desktop si apre da solo con l'utente `live`, password `live`. L'utente `root` non ha password: per i
comandi da amministratore usa `doas`.

## L'interfaccia: Stanze

Ogni attività ha la sua stanza (Casa, Cybersecurity, Sviluppo, Progettazione, Grafica) e le finestre si
dispongono da sole. In alto scegli come: una principale con le altre a lato, colonne, una sola a tutto spazio,
oppure libera, dove decidi tu. Ogni stanza ricorda la sua scelta.

| Tasti | Azione |
| --- | --- |
| `Super` + `1`...`5` | cambia stanza |
| `Super` + `Spazio` | cerca programmi, file e comandi |
| `Super` + `Invio` | mette la finestra attiva al primo posto |
| `Super` + `T` | terminale |
| `Super` + `E` | file |
| `Super` + `L` | blocca lo schermo |

Dal terminale: `byssos-stanze vai sviluppo`, `byssos-stanze manda grafica` (sposta la finestra attiva),
`byssos-stanze disposizione colonne`.

## Programmi

Al primo avvio una schermata di benvenuto fa scegliere le categorie da installare; si riapre quando vuoi con
l'app **ByssOS Software**. L'immagine di partenza contiene il desktop, Firefox, Thunderbird, LibreOffice e VLC. Le categorie si
gestiscono anche dal terminale:

```sh
byssos-software                          # elenco delle categorie
byssos-software mostra cybersecurity     # che cosa contiene
byssos-software installa sviluppo grafica
byssos-software rimuovi grafica
```

| Categoria | Esempi | Spazio indicativo |
| --- | --- | --- |
| `cybersecurity` | Nmap, Wireshark, Metasploit, ZAP, Ghidra, John, Hashcat, Suricata | 4 GB |
| `sviluppo` | VS Code, Git, LLVM, GCC, Python, Rust, Go, Node, Java, Podman | 9 GB |
| `progettazione` | FreeCAD, KiCad, LibreCAD, OpenSCAD, PrusaSlicer, draw.io | 6 GB |
| `grafica` | GIMP, Inkscape, Krita, Blender, darktable, Kdenlive, OBS | 3 GB |

Tutto insieme (`byssos-software installa tutto`) porta il sistema a circa 30 GB: per questo le categorie non
sono già nell'immagine. Usa una chiavetta o un disco virtuale da almeno 64 GB.

Gli strumenti di cybersecurity vanno usati solo su sistemi propri o con un'autorizzazione.

## Problemi con lo schermo

All'avvio ByssOS riconosce le schede Intel e AMD e carica il loro driver. Se lo schermo resta nero, nel menu
di avvio premi `Esc` per il prompt del loader e scrivi:

```
set byssos.gpu=off
boot
```

Le schede NVIDIA usano per ora un driver generico, senza accelerazione.

## Compilare ByssOS

GitHub Actions compila l'immagine a ogni modifica, la avvia in QEMU sia in BIOS sia in UEFI e controlla che
il desktop parta. Per farlo a mano serve un FreeBSD 15.2 amd64:

```sh
doas sh build.sh                        # immagine normale, in out/
doas env PACKAGE_SETS=tutto sh build.sh # con tutti i programmi (circa 100 GB liberi)
```

| Percorso | Contenuto |
| --- | --- |
| `build.sh` | assembla l'immagine |
| `config/packages/` | i programmi, un file per categoria |
| `overlay/` | i file di ByssOS copiati sopra FreeBSD |
| `overlay/usr/local/lib/byssos/` | l'interfaccia Stanze e il benvenuto (Python, GTK) |
| `scripts/test-desktop.py` | prova automatica con screenshot |
| `tests/` | test della disposizione delle finestre |

## Prossime tappe

- [x] Immagine che si avvia in BIOS e UEFI
- [x] Desktop, programmi per categoria
- [x] Interfaccia Stanze e schermata di benvenuto
- [ ] Ricerca che esegue azioni (ridimensionare foto, analizzare la rete, creare progetti)
- [ ] Installazione su disco
- [ ] Driver NVIDIA
- [ ] Aggiornamenti e repository di pacchetti ByssOS

## Licenza

I file di questo repository hanno licenza [BSD a 2 clausole](LICENSE). I programmi inclusi mantengono le
loro licenze. Il carattere Lexend è distribuito con licenza SIL OFL. FreeBSD è un marchio registrato di The FreeBSD Foundation; ByssOS è un progetto indipendente,
non affiliato alla fondazione.
