"""Calcolo delle posizioni delle finestre. Nessuna dipendenza da GTK."""

MODI = {
    "principale": "Principale",
    "colonne": "Colonne",
    "una": "Una sola",
    "libera": "Libera",
}


def _dividi(inizio, lunghezza, parti, spazio):
    """Divide un segmento in parti uguali; i pixel di resto vanno alle prime."""
    utile = lunghezza - spazio * (parti - 1)
    base, resto = divmod(utile, parti)
    out, pos = [], inizio
    for i in range(parti):
        dim = base + (1 if i < resto else 0)
        out.append((pos, dim))
        pos += dim + spazio
    return out


def disponi(modo, n, area, spazio):
    """Rettangoli (x, y, larghezza, altezza) per n finestre dentro area.

    Restituisce una lista vuota in modo "libera": decide l'utente.
    """
    if n <= 0 or modo == "libera":
        return []
    x, y, w, h = area
    if n == 1 or modo == "una":
        return [area] * n
    if modo == "colonne":
        colonne = min(n, 3)
        gruppi = [n // colonne] * colonne
        for i in range(n % colonne):
            gruppi[-1 - i] += 1
        out = []
        for (cx, cw), righe in zip(_dividi(x, w, colonne, spazio), gruppi):
            out += [(cx, ry, cw, rh) for ry, rh in _dividi(y, h, righe, spazio)]
        return out
    sinistra = round((w - spazio) * 0.575)
    destra = w - spazio - sinistra
    return [(x, y, sinistra, h)] + [
        (x + sinistra + spazio, ry, destra, rh)
        for ry, rh in _dividi(y, h, n - 1, spazio)
    ]
