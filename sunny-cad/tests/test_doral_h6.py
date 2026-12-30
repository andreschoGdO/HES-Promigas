"""Casa H6 del Condominio Doral: distribución, rutas y materiales."""

import pytest

from engine.planos import casas_doral as cd
from engine.planos import casas_doral_h6 as h6


@pytest.fixture
def d():
    previo = dict(cd.MODO), cd.PASO_FILAS
    yield h6.datos()
    cd.MODO.clear()
    cd.MODO.update(previo[0])
    cd.PASO_FILAS = previo[1]
    cd.configurar_desc("I11")  # la configuración por defecto del módulo


def test_modulos_sin_tapar_la_claraboya_ni_lo_reubicado(d):
    mods = d["mods"]
    assert len(mods) == 9 and d["strings"] == [9]
    libres = [cd.LAMINA, cd.AA_ESQUINA, *(a for _, a in cd.reubicados().values())]
    for i, m in enumerate(mods):
        assert cd.LOSA.contains(m)
        assert all(m.intersection(o).area < 1 for o in libres)
        assert all(m.intersection(q).area < 1 for q in mods[:i])


def test_string_dentro_del_limite_del_inversor(d):
    assert d["voc_tmin"][0] < d["inv"]["tension_max_dc_v"] == 550
    assert d["L"]["dv_dc"] < 2 and d["L"]["dv_ac"] < 2


def test_longitudes_y_materiales_coinciden(d):
    L = d["L"]
    assert L["ac_total"] == pytest.approx(L["ac_nuevo"] + L["ac_interior"])
    mats = {t: n for _, t, _, n, _ in h6.materiales(d)}
    assert not any("UTP" in t for t in mats)
    negro = next(n for t, n in mats.items() if "(negro -)" in t)
    rojo = next(n for t, n in mats.items() if "(rojo +)" in t)
    assert negro >= rojo + L["retorno"]
