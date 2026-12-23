#!/usr/bin/env bash
#
# Prova di avvio automatica: avvia l'immagine di ByssOS in QEMU e aspetta il
# prompt di login sulla console seriale.
#
# Uso: scripts/test-boot.sh <immagine.img> [bios|uefi]
#
# Richiede qemu-system-x86_64 e, per la modalita' uefi, il firmware OVMF
# (pacchetti Debian/Ubuntu: qemu-system-x86 ovmf).

set -euo pipefail

img=${1:?uso: $0 <immagine.img> [bios|uefi]}
mode=${2:-bios}
timeout_s=${BOOT_TIMEOUT:-900}
log=${SERIAL_LOG:-serial-$mode.log}

firmware=()
case "$mode" in
bios) ;;
uefi)
	ovmf=${OVMF:-/usr/share/ovmf/OVMF.fd}
	[ -f "$ovmf" ] || { echo "firmware OVMF non trovato: $ovmf" >&2; exit 2; }
	firmware=(-bios "$ovmf")
	;;
*) echo "modalita' sconosciuta: $mode" >&2; exit 2 ;;
esac

accel=(-accel tcg)
if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then
	accel=(-accel kvm -cpu host)
fi

: >"$log"
qemu-system-x86_64 "${accel[@]}" -m 2048 -smp 2 "${firmware[@]}" \
	-drive file="$img",format=raw,if=virtio,snapshot=on \
	-netdev user,id=n0 -device virtio-net-pci,netdev=n0 \
	-display none -monitor none -serial file:"$log" &
qemu=$!
trap 'kill "$qemu" 2>/dev/null || true' EXIT

echo "Avvio in $mode (${accel[1]}), attesa del login fino a ${timeout_s}s..."
deadline=$((SECONDS + timeout_s))
while kill -0 "$qemu" 2>/dev/null && [ "$SECONDS" -lt "$deadline" ]; do
	if grep -qa 'ByssOS/amd64 (byssos)' "$log" && grep -qa 'login:' "$log"; then
		echo "OK: ByssOS si avvia in $mode ($((SECONDS))s)"
		tr -d '\r' <"$log" | grep -a -E 'ByssOS|FreeBSD|login:' | tail -n 5
		exit 0
	fi
	sleep 5
done

echo "ERRORE: nessun prompt di login entro ${timeout_s}s in modalita' $mode" >&2
echo "--- ultime righe della console seriale ---" >&2
tr -d '\r' <"$log" | tail -n 60 >&2
exit 1
