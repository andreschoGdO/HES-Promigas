"""Revisión de forma de las láminas: textos sobrepuestos, fuera de su recuadro o del marco."""

from __future__ import annotations

from pathlib import Path

from engine.planos import lamina
from engine.planos.lamina import Lamina, a_pdf


def _revisar(lam: Lamina, tmp_path: Path) -> list[str]:
    lamina.REVISAR_FORMA.update(activo=True, problemas=[])
    try:
        a_pdf([lam], tmp_path / "prueba.pdf")
        return list(lamina.REVISAR_FORMA["problemas"])
    finally:
        lamina.REVISAR_FORMA.update(activo=False, problemas=[])


def _marco(lam: Lamina) -> None:
    """Marco y una celda del cajetín (marcados como cajetín)."""
    n0 = len(lam.primitivas)
    lam.rect(10, 10, 400, 277, "MARCO")
    lam.rect(10, 10, 100, 40, "CAJETIN")
    for p in lam.primitivas[n0:]:
        p["cajetin"] = True


def test_lamina_limpia_sin_problemas(tmp_path) -> None:
    lam = Lamina(1, "X-01", "Prueba")
    _marco(lam)
    lam.rect(150, 150, 40, 10, "TEXTO")
    lam.texto((170, 155), "Cabe bien", 2.0, "TEXTO", "centro")
    assert _revisar(lam, tmp_path) == []


def test_detecta_textos_sobrepuestos(tmp_path) -> None:
    lam = Lamina(1, "X-01", "Prueba")
    _marco(lam)
    lam.texto((150, 150), "Primer texto largo", 2.0)
    lam.texto((155, 150.5), "Segundo texto", 2.0)
    probs = _revisar(lam, tmp_path)
    assert any("sobrepuestos" in p for p in probs)


def test_detecta_texto_que_no_cabe_en_su_recuadro(tmp_path) -> None:
    lam = Lamina(1, "X-01", "Prueba")
    _marco(lam)
    lam.rect(150, 150, 10, 5, "TEXTO")
    lam.texto((155, 152.5), "Texto demasiado largo", 2.0, "TEXTO", "centro")
    assert any("no cabe" in p for p in _revisar(lam, tmp_path))


def test_detecta_objetos_fuera_del_marco_o_sobre_el_cajetin(tmp_path) -> None:
    lam = Lamina(1, "X-01", "Prueba")
    _marco(lam)
    lam.texto((2, 150), "Fuera", 2.0)
    lam.rect(50, 30, 20, 10, "EQUIPO")
    probs = _revisar(lam, tmp_path)
    assert any("se sale del marco" in p for p in probs)
    assert any("sobre el cajetín" in p for p in probs)


def test_rotulo_libre_esquiva_textos() -> None:
    from engine.planos.casas_primavera import ajustar, etiqueta_tramo

    lam = Lamina(1, "X-01", "Prueba")
    lam.texto((100, 102.9), "OCUPADO", 1.5, "TEXTO", "centro")
    etiqueta_tramo(lam, (90, 100), (110, 100), "DC-1: 2.0 m", "DC")
    rot = next(p for p in lam.primitivas if p["t"] == "texto" and p["s"] == "DC-1: 2.0 m")
    assert rot["p"] != (100, 102.9)
    # ajustar: reduce la letra antes de recortar
    t, h = ajustar("1234567890", 8.0, 1.2)
    assert t == "1234567890" and h < 1.2
