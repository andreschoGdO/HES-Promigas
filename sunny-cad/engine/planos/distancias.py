"""Distancias lineales de obra (DC y AC) dadas por el usuario para las casas de Cali.

Reemplazan las longitudes estimadas del trazado 3D en los textos de rutas, la lista de materiales
y los unifilares. DC: de los módulos al inversor; AC: del tablero FV al punto de conexión.
"""

from __future__ import annotations

import re
import unicodedata

# (fragmento del nombre del proyecto sin tildes ni espacios, casa) -> (DC m, AC m)
# Fuente: usuario, 2026-12-09 (conjuntos de Cali).
DISTANCIAS: dict[tuple[str, str], tuple[float, float]] = {
    ("PARAISODECIUDADJARDIN", "20"): (4.0, 6.0),
    ("PARAISODECIUDADJARDIN", "19"): (16.0, 10.0),
    ("PANCECAMPESTRE", "16"): (14.0, 12.0),
    ("PORTONDELARI", "28"): (5.0, 22.0),  # Portón de la Ribera / Rivera
    ("PORTONDELARI", "25"): (5.0, 22.0),
    ("RIBERITA", "3"): (16.0, 6.0),
    ("RIVERITA", "3"): (16.0, 6.0),  # misma casa: el usuario la escribe de las dos formas
    ("ROSALESDELCASTILLO", "55"): (7.0, 12.0),
    ("ALAMEDADECANASGORD", "21"): (6.0, 14.0),
    ("PARAISODELAMORADA", "31"): (7.0, 9.0),
    ("POBLADO", "13"): (8.0, 20.0),  # Poblado Villa Campestre (plano de ejemplo, 2026-12-15)
}


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]", "", s).upper()


def distancias(proyecto: str, casa: str) -> tuple[float, float] | None:
    """(DC, AC) en metros lineales de obra, o None si el usuario no las ha dado."""
    p, c = _slug(proyecto), _slug(casa)
    for (frag, casa_), v in DISTANCIAS.items():
        if frag in p and c == casa_:
            return v
    return None


def _m(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def texto_l(v: float) -> str:
    return f"L= {_m(v)} metros"
