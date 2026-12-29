"""Terraza Riomar: geometría de la pérgola, rutas y unifilar on-grid (calculado a mano)."""

import math

import pytest

from engine.planos import casas_riomar as cr
from engine.planos.unifilar_casas import laminas_casa

FECHA = "2026-12-29"


@pytest.fixture(scope="module")
def d():
    return cr.datos()


def textos(lam):
    return [p["s"] for p in lam.primitivas if p["t"] == "texto"]


def test_datos_electricos(d) -> None:
    assert d["strings"] == [8, 7]
    assert d["kwp"] == pytest.approx(15 * 0.595, abs=0.006)
    # Caída de la acometida: √3 · 39,4 A · 0,02097 · 17 m / 13,3 mm² / 220 V
    esperado = 100 * math.sqrt(3) * 39.4 * 0.02097 * 17 / 13.3 / 220
    acometida = next(t for t in d["ongrid"]["tramos"] if t[0].startswith("Tablero FV"))
    assert float(acometida[4].replace(",", ".")) == pytest.approx(esperado, abs=0.006)


def test_modulos_dentro_de_la_estructura() -> None:
    mods = cr.modulos()
    perg = [q for q in mods if q["zona"] == "pergola"]
    assert (len(perg), len(mods)) == (12, 15)
    # la pendiente sigue a la estructura: (3020 - 2590) / 7950 = 3,1°
    q = perg[0]
    assert math.degrees(math.atan((q["z1"] - q["z0"]) / (q["x1"] - q["x0"]))) == pytest.approx(
        3.1, abs=0.05
    )
    assert min(m["x0"] for m in perg) >= cr.PX0 and max(m["x1"] for m in perg) <= cr.PX1


def test_acometida_llega_al_buitron_y_suma_17_m() -> None:
    x, y, _ = cr.rutas()["ac"][-1]
    x0, x1, y0, y1 = cr.BUITRON[:4]
    assert x0 <= x <= x1 and y0 <= y <= y1
    assert cr.L_AC == 17.0


def test_unifilar_ongrid(d) -> None:
    lam = laminas_casa(d, FECHA, "")[0]
    t = " ".join(textos(lam))
    assert "METER" in t and "FRONTERA DEL CLIENTE" in t and "SIN USO" in t
    assert not any(x.strip().startswith("K1") for x in textos(lam))  # sin transferencia
    assert sum("DTSY23S (SOLAR)" in x for x in textos(lam)) == 1


def test_proyector_de_render() -> None:
    from engine.planos.vista_render import proyector

    # Cámara a 10 m mirando a +y con lente de 36 mm: 1 m equivale a 1/10 del ancho de la imagen
    P = proyector({"posicion": (0, 0, 0), "objetivo": (0, 1000, 0), "lente": 36}, (0, 0, 160, 100))
    assert P(0, 10000, 0) == pytest.approx((80, 50))
    assert P(1000, 10000, 500) == pytest.approx((96, 58))
    with pytest.raises(ValueError):
        P(0, -1, 0)


def test_las_vistas_3d_son_renders(d) -> None:
    lams = cr.laminas(d, FECHA)
    n = [sum(p["t"] == "imagen" and "render_" in p["ruta"] for p in x.primitivas) for x in lams]
    assert n == [0, 0, 2, 0, 1, 4]
