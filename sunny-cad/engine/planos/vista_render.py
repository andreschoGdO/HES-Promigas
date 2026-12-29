"""Renders realistas dentro de las láminas, con cotas y rótulos ubicados por la misma cámara.

El render (Blender) y la lámina comparten la cámara de cada vista: `posicion` y `objetivo` en mm y
`lente` en mm (sensor de 36 mm de ancho). Así un punto 3D cae en su sitio exacto sobre la imagen.
Regla del usuario (2026-12-29): las vistas 3D de los planos son renders, no isométricos de líneas.
"""

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

from engine.planos.lamina import CAPAS, Lamina

CAPAS.setdefault("RENDER_GUIA", (8, "#ffffff", 0.45))
CAPAS.setdefault("RENDER_COTA", (3, "#0a6b1f", 0.3))
SENSOR = 36.0
Punto = tuple[float, float, float]


def _u(v: Any) -> Punto:
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)  # type: ignore[return-value]


def _x(a: Any, b: Any) -> Punto:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def proyector(vista: dict[str, Any], area: tuple) -> Callable[..., tuple[float, float]]:
    """Función (x, y, z) en mm → punto en la lámina, para un render puesto en area (x, y, w, h)."""
    ojo = vista["posicion"]
    f = _u([b - a for a, b in zip(ojo, vista["objetivo"], strict=True)])
    der = _u(_x(f, (0, 0, 1) if abs(f[2]) < 0.9999 else (0, 1, 0)))
    arr = _x(der, f)
    ax, ay, w, h = area
    k = vista["lente"] / SENSOR * w

    def P(x: float, y: float, z: float) -> tuple[float, float]:
        d = (x - ojo[0], y - ojo[1], z - ojo[2])
        prof = sum(a * b for a, b in zip(d, f, strict=True))
        if prof <= 0:
            raise ValueError(f"el punto {(x, y, z)} queda detrás de la cámara")
        u, v = (sum(a * b for a, b in zip(d, e, strict=True)) for e in (der, arr))
        return ax + w / 2 + k * u / prof, ay + h / 2 + k * v / prof

    return P


def poner(lam: Lamina, ruta: Path, vista: dict[str, Any], area: tuple) -> Callable:
    """Coloca el render en el área (proporción 16:10) y devuelve su proyector."""
    lam.imagen(ruta, *area)
    lam.rect(*area, "CAJETIN")
    return proyector(vista, area)


def _etiqueta(lam: Lamina, p: tuple, textos: list[str], capa: str, h: float) -> None:
    ancho = max(len(t) * (0.93 if i == 0 else 0.86) for i, t in enumerate(textos)) * h + 2.4
    alto = len(textos) * (h + 0.8) + 0.9
    x, y = p[0] - ancho / 2, p[1] - alto / 2
    lam.rect(x, y, ancho, alto, "CAJETIN", relleno="#ffffff")
    for i, t in enumerate(textos):
        yy = y + alto - 0.85 - h / 2 - i * (h + 0.8)
        lam.texto((p[0], yy), t, h, capa, "centro", negrita=i == 0)


def rotulo(lam: Lamina, a: tuple, b: tuple, textos: str | list[str], capa="TEXTO", h=1.3) -> None:
    """Rótulo centrado en b con guía hasta el punto a (ambos en la lámina)."""
    lam.linea(b, a, "RENDER_GUIA")
    lam.circulo(a, 0.7, "RENDER_GUIA", relleno="#c0392b")
    _etiqueta(lam, b, [textos] if isinstance(textos, str) else textos, capa, h)


def cota(lam: Lamina, a: tuple, b: tuple, texto: str, h=1.3, pos=0.5) -> None:
    """Cota entre dos puntos ya proyectados, con su valor sobre la línea."""
    lam.linea(a, b, "RENDER_GUIA")
    lam.linea(a, b, "RENDER_COTA")
    lg = math.dist(a, b)
    n = (-(b[1] - a[1]) / lg * 1.1, (b[0] - a[0]) / lg * 1.1)
    for p in (a, b):
        lam.linea((p[0] - n[0], p[1] - n[1]), (p[0] + n[0], p[1] + n[1]), "RENDER_COTA")
    q = (a[0] + (b[0] - a[0]) * pos, a[1] + (b[1] - a[1]) * pos)
    _etiqueta(lam, q, [texto], "RENDER_COTA", h)
