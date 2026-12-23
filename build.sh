#!/bin/sh
#
# Costruisce l'immagine live di ByssOS (file .img per chiavetta USB e
# macchine virtuali, avviabile sia in UEFI sia in BIOS).
#
# Va eseguito come root su FreeBSD amd64, della stessa versione su cui si
# vuole basare ByssOS:
#
#     doas sh build.sh
#
# Variabili utili (tutte facoltative):
#   FREEBSD_RELEASE  versione di FreeBSD da usare (predefinita: quella in uso)
#   PACKAGE_SETS     liste di config/packages/ da installare, senza .txt.
#                    Predefinite: base, desktop e applicazioni. "tutto" le
#                    installa tutte (circa 30 GB). Le altre categorie si
#                    aggiungono dal sistema avviato con byssos-software.
#   UPDATE_BASE      "no" per saltare le patch di sicurezza di freebsd-update
#   WORKDIR          cartella di lavoro (predefinita: /usr/obj/byssos)
#   OUTDIR           dove salvare l'immagine (predefinita: ./out)

set -eu

SRCDIR=$(cd "$(dirname "$0")" && pwd)
VERSION=$(cat "$SRCDIR/VERSION")
ARCH=amd64
FREEBSD_RELEASE=${FREEBSD_RELEASE:-$(freebsd-version -u | sed -E 's/-p[0-9]+$//')}
MIRROR=${MIRROR:-https://download.freebsd.org/releases/$ARCH}
WORKDIR=${WORKDIR:-/usr/obj/byssos}
OUTDIR=${OUTDIR:-$SRCDIR/out}
UPDATE_BASE=${UPDATE_BASE:-yes}
PACKAGE_SETS=${PACKAGE_SETS:-00-base 10-desktop 20-applicazioni}

ROOT=$WORKDIR/root
DIST=$WORKDIR/dist/$FREEBSD_RELEASE
IMGDIR=$WORKDIR/image
NAME=byssos-$VERSION-$ARCH
MD=

log() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERRORE: %s\n' "$*" >&2; exit 1; }

is_mounted() { mount -p | awk '{ print $2 }' | grep -qx "$1"; }

cleanup() {
	if is_mounted "$ROOT/dev"; then umount -f "$ROOT/dev" || true; fi
	if [ -n "$MD" ]; then mdconfig -d -u "$MD" || true; fi
}

check_host() {
	[ "$(uname -s)" = FreeBSD ] || die "questo script funziona solo su FreeBSD"
	[ "$(id -u)" = 0 ] || die "serve root (usa: doas sh build.sh)"
	[ "$(uname -m)" = "$ARCH" ] || die "serve un sistema $ARCH"
	case "$WORKDIR" in
	/ | /usr | /var | "") die "WORKDIR non valida: '$WORKDIR'" ;;
	esac
	log "ByssOS $VERSION su FreeBSD $FREEBSD_RELEASE"
	df -h / || true
}

# Scarica base.txz e kernel.txz e ne controlla l'impronta SHA-256 con il
# file MANIFEST pubblicato insieme.
fetch_dists() {
	log "Download del sistema base di FreeBSD $FREEBSD_RELEASE"
	mkdir -p "$DIST"
	url=$MIRROR/$FREEBSD_RELEASE
	if ! fetch -q -o "$DIST/MANIFEST" "$url/MANIFEST"; then
		die "FreeBSD $FREEBSD_RELEASE non e' disponibile su $MIRROR (versione non piu' supportata?)"
	fi
	for set in base kernel; do
		file=$DIST/$set.txz
		expected=$(awk -v f="$set.txz" '$1 == f { print $2 }' "$DIST/MANIFEST")
		[ -n "$expected" ] || die "$set.txz non compare nel MANIFEST"
		if [ ! -f "$file" ] || [ "$(sha256 -q "$file")" != "$expected" ]; then
			fetch -o "$file" "$url/$set.txz"
		fi
		[ "$(sha256 -q "$file")" = "$expected" ] || die "impronta SHA-256 errata per $set.txz"
	done
}

extract_root() {
	log "Estrazione del sistema base in $ROOT"
	if is_mounted "$ROOT/dev"; then umount -f "$ROOT/dev"; fi
	if [ -d "$ROOT" ]; then
		chflags -R noschg "$ROOT"
		rm -rf "$ROOT"
	fi
	mkdir -p "$ROOT"
	tar -xpf "$DIST/base.txz" -C "$ROOT"
	tar -xpf "$DIST/kernel.txz" -C "$ROOT"
}

# Applica le patch di sicurezza uscite dopo la release.
update_base() {
	[ "$UPDATE_BASE" = yes ] || { log "Patch di sicurezza saltate (UPDATE_BASE=$UPDATE_BASE)"; return 0; }
	log "Patch di sicurezza con freebsd-update"
	fu_dir=$WORKDIR/freebsd-update
	fu_log=$WORKDIR/freebsd-update.log
	mkdir -p "$fu_dir"
	set -- -b "$ROOT" -d "$fu_dir" -f "$ROOT/etc/freebsd-update.conf" \
		--currently-running "$FREEBSD_RELEASE" --not-running-from-cron
	if ! PAGER=cat freebsd-update "$@" fetch >"$fu_log" 2>&1; then
		cat "$fu_log"
		die "freebsd-update fetch non riuscito"
	fi
	cat "$fu_log"
	if grep -q "No updates needed" "$fu_log"; then
		return 0
	fi
	PAGER=cat freebsd-update "$@" install
}

package_lists() {
	if [ "$PACKAGE_SETS" = tutto ]; then
		ls "$SRCDIR"/config/packages/*.txt
		return 0
	fi
	for set in $PACKAGE_SETS; do
		f=$SRCDIR/config/packages/$set.txt
		[ -f "$f" ] || die "lista di pacchetti inesistente: $f"
		echo "$f"
	done
}

install_packages() {
	lists=$(package_lists)
	# shellcheck disable=SC2086
	pkgs=$(sed -e 's/#.*//' $lists | xargs)
	all_pkgs=$(sed -e 's/#.*//' "$SRCDIR"/config/packages/*.txt | xargs)

	log "Installazione dei pacchetti"
	cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
	mount -t devfs devfs "$ROOT/dev"
	pkg_env="ASSUME_ALWAYS_YES=yes IGNORE_OSVERSION=yes"

	# shellcheck disable=SC2086
	chroot "$ROOT" env $pkg_env pkg bootstrap -f
	# shellcheck disable=SC2086
	chroot "$ROOT" env $pkg_env pkg update -f

	# Controlla i nomi di tutte le liste, anche di quelle che non finiscono
	# nell'immagine: byssos-software le usa sul sistema avviato.
	chroot "$ROOT" pkg rquery -a '%n' | sort -u >"$WORKDIR/available.txt"
	missing=
	for p in $all_pkgs; do
		grep -qxF "$p" "$WORKDIR/available.txt" || missing="$missing $p"
	done
	[ -z "$missing" ] || die "pacchetti non trovati nel repository di FreeBSD:$missing"

	# shellcheck disable=SC2086
	chroot "$ROOT" env $pkg_env pkg install -y $pkgs
	chroot "$ROOT" pkg clean -ay
	chroot "$ROOT" pkg query '%n-%v' | sort >"$WORKDIR/packages-installed.txt"

	umount "$ROOT/dev"
	rm -f "$ROOT/etc/resolv.conf"
}

apply_overlay() {
	log "Copia dei file di ByssOS (overlay)"
	(cd "$SRCDIR/overlay" && tar -cf - --uid 0 --gid 0 .) | tar -xpf - -C "$ROOT"
	mkdir -p "$ROOT/usr/local/share/byssos/packages"
	cp "$SRCDIR"/config/packages/*.txt "$ROOT/usr/local/share/byssos/packages/"
}

configure_system() {
	log "Utenti e identita' del sistema"

	# Utente della sessione live: nome "live", password "live".
	pw -R "$ROOT" useradd live -m -c "Utente live ByssOS" -G wheel,operator,video -s /bin/sh
	echo live | pw -R "$ROOT" usermod live -h 0
	# root non ha password utilizzabile: si amministra con doas.
	pw -R "$ROOT" usermod root -h -

	# Impostazioni del desktop ByssOS per l'utente live
	cp -R "$ROOT/usr/local/share/byssos/skel/." "$ROOT/home/live/"
	chroot "$ROOT" chown -R live:live /home/live

	ln -sf /usr/share/zoneinfo/Europe/Rome "$ROOT/etc/localtime"

	# Nome del sistema nel messaggio di login della console.
	sed -i '' 's|%s/%m (%h) (%t)|ByssOS/%m (%h) (%t)|' "$ROOT/etc/gettytab"
	grep -q 'ByssOS/%m' "$ROOT/etc/gettytab" || die "banner di login non modificato in /etc/gettytab"

	# Tema GTK: si ricava da quello installato dai pacchetti
	if [ -d "$ROOT/usr/local/share/themes/Qogir-Dark" ]; then
		sh "$SRCDIR/scripts/colora-tema.sh" "$ROOT/usr/local/share/themes"
		chroot "$ROOT" fc-cache -f
		chroot "$ROOT" python3 -m compileall -q /usr/local/lib/byssos
	fi

	base_version=$(sh "$ROOT/bin/freebsd-version" -u)
	cat >"$ROOT/etc/byssos-release" <<-EOF
		NAME="ByssOS"
		VERSION="$VERSION"
		FREEBSD_VERSION="$base_version"
		BUILD_DATE="$(date -u +%Y-%m-%d)"
	EOF
	log "Sistema base: FreeBSD $base_version"
}

make_image() {
	log "Creazione dell'immagine"
	rm -rf "$IMGDIR"
	mkdir -p "$IMGDIR/esp/EFI/BOOT" "$OUTDIR"
	rm -rf "$ROOT/var/cache/pkg"/* "$ROOT/var/db/freebsd-update"/*

	# Partizione EFI (FAT32) con il loader UEFI di FreeBSD
	cp "$ROOT/boot/loader.efi" "$IMGDIR/esp/EFI/BOOT/BOOTX64.EFI"
	makefs -t msdos -o fat_type=32 -o sectors_per_cluster=1 \
		-o volume_label=EFISYS -s 64m "$IMGDIR/esp.img" "$IMGDIR/esp"

	# File system principale (UFS2) con etichetta BYSSOS, usata in /etc/fstab
	makefs -B little -o label=BYSSOS -o version=2 -b 10% -f 10% \
		"$IMGDIR/root.ufs" "$ROOT"
	MD=$(mdconfig -a -t vnode -f "$IMGDIR/root.ufs")
	tunefs -n enable "/dev/$MD"
	mdconfig -d -u "$MD"
	MD=

	# Disco GPT avviabile in UEFI (partizione efi) e in BIOS (pmbr + gptboot)
	mkimg -s gpt -b "$ROOT/boot/pmbr" \
		-p efi:="$IMGDIR/esp.img" \
		-p freebsd-boot:="$ROOT/boot/gptboot" \
		-p freebsd-ufs:="$IMGDIR/root.ufs" \
		-o "$IMGDIR/$NAME.img"

	log "Compressione"
	xz -T0 -6 -c "$IMGDIR/$NAME.img" >"$OUTDIR/$NAME.img.xz"
	cp "$WORKDIR/packages-installed.txt" "$OUTDIR/$NAME.packages.txt" 2>/dev/null || true
	(cd "$OUTDIR" && sha256sum "$NAME.img.xz" >"$NAME.img.xz.sha256")
	ls -lh "$IMGDIR/$NAME.img" "$OUTDIR"
}

trap cleanup EXIT INT TERM
check_host
fetch_dists
extract_root
update_base
install_packages
apply_overlay
configure_system
make_image
log "Fatto: $OUTDIR/$NAME.img.xz"
