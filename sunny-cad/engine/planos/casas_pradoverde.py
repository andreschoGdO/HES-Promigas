"""Plano tipo de Prado Verde (Turbaco): Huawei bifásico con SmartGuard y autotransformador.

La tipología de vivienda es la misma de Prado Verde Primavera (usuario; la medición en Maps de la
casa 110 da 51,01 m² y 29,96 m de perímetro), así que se reutiliza `casas_primavera` con:
conexión en el SmartGuard-63A-S0 (tablero común) y, a su salida, el autotransformador Victron
120/240 V 50 A (ficha del usuario: 460 × 214 × 110 mm, 11,5 kg, IP21).

Uso: python -m engine.planos.casas_pradoverde <excel> [--casa 110] [--fecha AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from engine import validar
from engine.planos import casas_primavera as cp
from engine.planos.lamina import a_pdf
from engine.planos.unifilar_casas import SALIDA, _disenador, _slug, datos_casa
from engine.simulacion import pvsyst

CONJUNTO = {
    "titulo": "PRADO VERDE",
    "mapa": "pradoverde_viviendas.webp",
    "mapa_px": (934, 509),
    "json": "pradoverde.json",
    "techo": None,
    "equipos": "losa1",
    "fotos": [
        ("pradoverde110_muro.jpg", "Muro de equipos (rojo)", (900, 1600)),
        ("pradoverde110_dron.jpg", "Losa del 1° piso (gris oscuro)", (1280, 960)),
        ("pradoverde110_ventana.jpg", "Ventana: AT y medidor", (900, 1600)),
    ],
    "supuestos": [
        "Geometría de la vivienda tomada del plano tipo de Prado Verde Primavera (casa 60); "
        "medición en Maps de la casa 110: 51,01 m² y 29,96 m de perímetro.",
        "Equipos sobre la losa del 1° piso contra el muro del volumen alto; acometida por la "
        "ventana de la esquina; autotransformador y medidor al otro lado; tablero en la cocina.",
    ],
}
# Casas de Prado Verde: manzana, lado (espejo si el frente da a la izquierda del mapa) y posición
# en el plano de viviendas del usuario (píxeles de pradoverde_viviendas.webp)
CASAS = {
    "110": {"manzana": "I", "espejo": False, "lote": "pequeno", "mapa": (347, 309)},
    # 174 (usuario, 2026-12-15): manzana P; equipos en la fachada hacia el patio, junto a la
    # puerta; DC baja por esa fachada; AC al pasamuro y canaleta interior hasta el P.C.
    "174": {"manzana": "P", "espejo": False, "lote": "pequeno", "mapa": (606, 205),
            "equipos": "fachada"},
    # 137 (usuario, 2026-12-15): manzana N; equipos en el muro lateral del patio techado;
    # autotransformador junto a la puerta de la cocina; P.C. como en la 174
    "137": {"manzana": "N", "espejo": False, "lote": "pequeno", "mapa": (515, 165),
            "equipos": "lateral"},
}  # fmt: skip
# Configuración por casa que reemplaza la del conjunto (la 174 no usa el modo de la losa)
CONJUNTO_CASA = {
    "137": {
        "equipos": None,
        "fotos": [],
        "supuestos": [
            "Plano tipo de Prado Verde (casa 60); techo del patio a 2,7 m (supuestos).",
        ],
    },
    "174": {
        "equipos": None,
        "fotos": [],
        "supuestos": [
            "Geometría de la vivienda tomada del plano tipo de Prado Verde Primavera (casa 60).",
            "Equipos en la fachada hacia el patio (1° piso), junto a la puerta, bajo la "
            "polisombra; autotransformador en gabinete IP; P.C. en el muro de la escalera.",
        ],
    },
}


# Casas sin fotos ni ubicación propias (usuario, 2026-12-16): plano base de la casa 110 (equipos
# sobre la losa del 1° piso y paso por la ventana); manzana y posición en el mapa por confirmar
BASE = {"manzana": None, "espejo": False, "lote": "pequeno"}
CONJUNTO_BASE = {
    "fotos": [],
    "supuestos": [
        "Plano base de Prado Verde (tipología casa 60 y equipos como en la casa 110): equipos "
        "sobre la losa del 1° piso, AC por la ventana de la esquina hasta el tablero de la cocina.",
        "Ubicación en el conjunto, orientación y medidas por verificar en sitio.",
    ],
}


# Más de 7 módulos (usuario, 2026-12-16: "mover el tanque"): cubiertas como en Primavera, con el
# tanque en la esquina de la cubierta alta y los aires en su borde norte, para dos filas completas
MAX_BASE = 7
CONJUNTO_BASE_GRANDE = {
    **CONJUNTO_BASE,
    "techo": "dos_cubiertas",
    "supuestos": [
        CONJUNTO_BASE["supuestos"][0],
        "Tanque reubicado en la esquina de la cubierta alta y aires en su borde norte para dar "
        "espacio a los módulos; ubicación y medidas por verificar en sitio.",
    ],
}


def config_casa(casa: str, modulos: int = 0) -> tuple[dict, dict]:
    """Datos de la casa en el conjunto y configuración que reemplaza la del conjunto."""
    if casa in CASAS:
        return CASAS[casa], CONJUNTO_CASA.get(casa, {})
    return dict(BASE), CONJUNTO_BASE_GRANDE if modulos > MAX_BASE else CONJUNTO_BASE


def laminas(d, fecha: str, disenador: str = ""):
    """Láminas con la configuración del conjunto Prado Verde (se restaura la de Primavera)."""
    previo = dict(cp.CONJUNTO)
    casa = str(d["casa"])
    info, extra = config_casa(casa, int(d["modulos"]))
    cp.CONJUNTO.update(CONJUNTO)
    cp.CONJUNTO.update(extra)
    for k, v in CASAS.items():
        cp.CASAS[k] = v
    cp.CASAS[casa] = info
    try:
        return cp.laminas(d, fecha, disenador)
    finally:
        cp.CONJUNTO.clear()
        cp.CONJUNTO.update(previo)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_pradoverde")
    p.add_argument("excel", type=Path)
    p.add_argument("--casa", default="110")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    casas = pvsyst.leer_casas(args.excel)
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan(casas, modulo)
    sel = [(c, f) for c, f in zip(casas, filas, strict=True)
           if _slug(c["proyecto"]) == _slug("Prado verde")
           and _slug(str(c["casa"])) == _slug(args.casa)]  # fmt: skip
    if not sel:
        print("Casa no encontrada en Prado Verde.")
        return 1
    d = datos_casa(*sel[0], bib)
    ruta = a_pdf(laminas(d, args.fecha, _disenador()),
                 SALIDA / f"PRO-ELE-PRADOVERDE-C{_slug(args.casa)}-PLANOS.pdf")  # fmt: skip
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
