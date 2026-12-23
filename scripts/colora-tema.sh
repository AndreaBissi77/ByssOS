#!/bin/sh
# Ricava la base del tema GTK di ByssOS da Qogir-Dark, sostituendo i colori.
#
# Uso: scripts/colora-tema.sh <cartella-dei-temi>
#
# Legge Qogir-Dark/gtk-3.0/gtk.css e scrive ByssOS/gtk-3.0/base.css, che
# ByssOS/gtk-3.0/gtk.css importa prima delle proprie regole.

set -eu
temi=${1:?uso: $0 <cartella-dei-temi>}

sed -E \
	-e 's/#(282[Aa]33|32343[Dd]|2[Ff]3039)/#0c2135/g' \
	-e 's/#(21232[Aa]|1[Ff]2127)/#071524/g' \
	-e 's/#(2[Cc]2[Ff]39|333641)/#12304a/g' \
	-e 's/#44464[Ff]/#1c4260/g' \
	-e 's/#5294[Ee]2/#7fe9d6/g' \
	-e 's/#68[Aa]2[Ee]6/#a6f2e4/g' \
	-e 's/#3[Dd]5[Ff]8[Bb]/#3d7f7a/g' \
	-e 's/#[Ee]0[Ee]5[Ee][Bb]/#e6f4f6/g' \
	-e 's/rgba\(40, 42, 51,/rgba(12, 33, 53,/g' \
	-e 's/rgba\(33, 35, 42,/rgba(7, 21, 36,/g' \
	-e 's/rgba\(82, 148, 226,/rgba(127, 233, 214,/g' \
	-e 's#url\((["'\'']?)assets/#url(\1../../Qogir-Dark/gtk-3.0/assets/#g' \
	"$temi/Qogir-Dark/gtk-3.0/gtk.css" >"$temi/ByssOS/gtk-3.0/base.css"
