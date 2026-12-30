"""Conjunto Natura: espacio de equipos, campo de módulos, rutas y unifilar (calculado a mano)."""

import math

import pytest
from shapely.geometry import Polygon, box

from engine.planos import casas_natura as cn
from engine.planos.unifilar_casas import laminas_casa

FECHA = "2026-12-30"


@pytest.fixture(scope="module")
def d():
    return cn.datos()


def test_equipos_en_los_342_m_sin_solaparse() -> None:
    orden = [cn.BATERIA, cn.INVERSOR, cn.TABLERO]
    assert orden[0][2] >= 0 and orden[-1][3] <= cn.Y_LIBRE == 3420
    for a, b in zip(orden[:-1], orden[1:], strict=True):
        assert b[2] - a[3] > 300  # paso para las tuberías
    # la hoja abierta (0,90 m) cierra el espacio disponible
    assert cn.PUERTA[0] - cn.HOJA == cn.Y_LIBRE


def test_campo_de_modulos() -> None:
    mods = cn.modulos()
    assert len(mods) == 12
    # 5 × 1134 + 4 × 30 = 5790 mm; (3 × 2278 + 60) × cos 5° = 6867,8 mm
    assert max(q["x1"] for q in mods) - min(q["x0"] for q in mods) == pytest.approx(5790)
    largo = (3 * 2278 + 60) * math.cos(math.radians(5))
    assert max(q["y1"] for q in mods) - min(q["y0"] for q in mods) == pytest.approx(largo)
    assert mods[0]["z0"] == 300
    alto = max(q["z1"] for q in mods)
    assert alto == pytest.approx(300 + 6894 * math.sin(math.radians(5)), abs=0.1)
    # ninguno se repite, ni pisa la claraboya, ni sale de la terraza; queda paso a la pared
    assert len({(q["x0"], q["y0"]) for q in mods}) == 12
    terraza, clara = Polygon(cn.TERRAZA), cn.CLARABOYA
    for q in mods:
        g = box(q["x0"], q["y0"], q["x1"], q["y1"])
        assert terraza.contains(g)
        assert not g.intersects(box(clara[0], clara[2], clara[1], clara[3]).buffer(400))
    assert min(q["x0"] for q in mods) - cn.BATERIA[1] > 1000


def test_rutas_llegan_y_no_cruzan_la_puerta() -> None:
    r = cn.rutas()
    assert r["dc"][-1][2] == cn.INVERSOR[4] and r["ac"][0][2] == cn.TABLERO[5]
    y0, y1, alto = cn.PUERTA
    for a, b in zip(r["ac"][:-1], r["ac"][1:], strict=True):
        if a[0] < 200 and b[0] < 200 and min(a[1], b[1]) < y1 and max(a[1], b[1]) > y0:
            assert min(a[2], b[2]) > alto + 200
    # entra al vacío de la claraboya y termina a 3 m de su borde, dos pisos abajo
    x, y, _ = r["ac"][7]
    cx0, cx1, cy0, cy1, _h = cn.CLARABOYA
    assert cx0 < x < cx1 and cy0 < y < cy1
    assert r["ac"][-1][1] - cy1 == 3000


def test_unifilar_en_serie_con_k1(d) -> None:
    assert d["strings"] == [6, 6] and d["kwp"] == pytest.approx(7.14)
    assert max(d["voc_tmin"]) < 550 and min(d["vmp_60"]) > 150
    assert d["bat"]["torres"] == [4]
    t = " ".join(p["s"] for p in laminas_casa(d, FECHA, "")[0].primitivas if p["t"] == "texto")
    assert "K1" in t and "RESPALDO TOTAL" in t and "SUN-15K-SG01HP3-US-AM2" in t


def test_las_vistas_3d_son_renders(d) -> None:
    lams = cn.laminas(d, FECHA)
    n = [sum(p["t"] == "imagen" and "render_" in p["ruta"] for p in x.primitivas) for x in lams]
    assert n == [0, 0, 2, 1, 0, 2]
