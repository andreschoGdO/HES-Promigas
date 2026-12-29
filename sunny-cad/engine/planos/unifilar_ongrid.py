"""Lado AC del unifilar on-grid: inversor en paralelo con la red, sin cargas de respaldo (usuario).

Sin transferencia K1, sin circuito de control y con el puerto LOAD sin uso. Un solo medidor DTSY23S
(energía solar) en el tablero FV y el METER del inversor en la frontera del cliente, unido por cable
UTP. Lo dibuja `unifilar_casas.dibujar` cuando los datos de la casa traen `ongrid`:

    d["ongrid"] = {"tramos": [(tramo, conductor, canalización, L m, caída %)], "l_ac": 17.0,
                   "l_meter": 17.0, "acometida": [líneas], "punto": texto de la frontera}
"""

from __future__ import annotations

from typing import Any

from engine.planos.lamina import Lamina


def _tabla_tramos(lam: Lamina, x: float, y: float, filas, notas) -> None:
    """Cuadro de conductores con las distancias de cada tramo."""
    from engine.planos.casas_primavera import ajustar

    cols = [("TRAMO", 29), ("CONDUCTOR", 37), ("CANALIZACIÓN", 17), ("L (m)", 8), ("ΔV %", 8)]
    h = 3.4
    ancho = sum(c for _, c in cols)
    lam.rect(x, y - h, ancho, h, "CAJETIN", relleno="#d9d9d9")
    lam.texto((x + ancho / 2, y - h / 2), "CUADRO DE CONDUCTORES Y DISTANCIAS", 1.6, "TEXTO",
              "centro", negrita=True)  # fmt: skip
    y -= h
    for i, f in enumerate([[t for t, _ in cols], *filas]):
        xx = x
        for (_, cw), v in zip(cols, f, strict=True):
            lam.rect(xx, y - h, cw, h, "CAJETIN", relleno="#efefef" if i == 0 else None)
            t, tam = ajustar(str(v), cw - 1.2, 1.15, 0.7)
            centro = i == 0 or cw < 10
            lam.texto((xx + (cw / 2 if centro else 0.6), y - h / 2), t, tam, "TEXTO",
                      "centro" if centro else "izq_medio", negrita=i == 0)  # fmt: skip
            xx += cw
        y -= h
    for k, t in enumerate(notas):
        lam.texto((x, y - 2.4 - k * 1.9), t, 1.05, "NOTA")


def lado_ac(lam: Lamina, d: dict[str, Any], ix, iy, iw, centros, y_red) -> None:
    from engine.planos import unifilar_casas as uc
    from engine.planos.distancias import texto_l

    fam, og = d["fam"], d["ongrid"]
    br = fam["breakers"]
    # Puerto LOAD: sin uso (no hay cargas de respaldo)
    xl = centros["LOAD AC"]
    lam.linea((xl - 1.6, iy + 0.4), (xl + 1.6, iy + 3.6), "ROJO")
    lam.linea((xl - 1.6, iy + 3.6), (xl + 1.6, iy + 0.4), "ROJO")
    lam.texto((xl, iy - 2.6), "SIN USO", 1.4, "ROJO", "centro", negrita=True)
    lam.texto((xl, iy - 4.8), "(sin respaldo)", 1.1, "ROJO", "centro")

    # ------------------------------------------------------------------ tablero FV
    tx, ty, tw, th = 204, 118, 122, 116
    for k, t in enumerate(["TABLERO FOTOVOLTAICO AC (ON-GRID)", fam["tablero"][1],
                           "Sin transferencia: inversor en paralelo con la red"]):  # fmt: skip
        lam.texto((tx, ty + th + 7.4 - k * 2.6), t, 1.7, "TEXTO", negrita=k == 0)
    lam.rect(tx, ty, tw, th, "AC")
    bx = tx + 40
    lam.rect(bx - 1, y_red - 24, 2.2, ty + th - 14 - y_red + 24, "BARRA", relleno="#2a6fb5")
    for k, t in enumerate(["Bornas de barraje", "100 A · 220 V · 60 Hz", "5H (3F + N + T)"]):
        lam.texto((bx + 3, ty + th - 17 - k * 2.6), t, 1.5, "TEXTO")
    # Inversor → interruptor del inversor → barraje
    lam.linea((ix + iw, y_red), (tx + 14, y_red), "UNIFILAR")
    uc._marcas_fases(lam, ix + iw + 8, y_red)
    uc._alimentador(lam, ix + iw + 2, y_red - 3, fam["alim_inversor"], 1.0)
    lam.texto((ix + iw + 2, y_red + 2.6), "GRID", 1.6, "TEXTO", negrita=True)
    uc._breaker(lam, tx + 14, y_red, br["red"])
    lam.texto((tx + 20, y_red + 4), "INV", 1.3, "TEXTO", "centro")
    lam.linea((tx + 26, y_red), (bx, y_red), "UNIFILAR")
    # DPS
    y_dps = ty + th - 22
    lam.linea((tx + 6, y_dps), (tx + 20, y_dps), "PROTECCION")
    lam.rect(tx + 9, y_dps - 1, 5, 2, "PROTECCION")
    for k in range(3):
        lam.linea((tx + 6 - k * 0.7, y_dps - 1.4 + k * 0.4),
                  (tx + 6 - k * 0.7, y_dps + 1.4 - k * 0.4), "TIERRA")  # fmt: skip
    uc._breaker(lam, tx + 20, y_dps, br["dps"], ics="")
    lam.linea((tx + 32, y_dps), (bx, y_dps), "UNIFILAR")
    for k, t in enumerate(["DPS Tipo 1+2", "Limp 12.5 kA (10/350)", "In ≥ 20 kA (8/20)",
                           "Imax ≥ 50 kA (8/20)", "Uc 220 V"]):  # fmt: skip
        lam.texto((tx + 2, y_dps - 4 - k * 1.9), t, 1.1, "TEXTO")
    lam.texto((tx + 2, y_dps + 5), "8 AWG Cu (3F + N + T)", 1.1, "TEXTO")
    # Medidor solar y salida
    mx = bx + 26
    lam.linea((bx + 1, y_red), (mx, y_red), "UNIFILAR")
    uc._marcas_fases(lam, bx + 12, y_red)
    uc._kwh(lam, mx, y_red - 3)
    for k, t in enumerate(["MEDIDOR INELCA", "DTSY23S (SOLAR)", "medida directa"]):
        lam.texto((mx + 4.5, y_red + 9.4 - k * 2.2), t, 1.35, "TEXTO", "centro", negrita=k < 2)
    lam.texto((mx - 1, y_red - 2), "FUENTE", 1.1, "TEXTO", "der")
    lam.texto((mx + 10, y_red - 2), "CARGA", 1.1, "TEXTO")
    xs = tx + tw - 14
    lam.linea((mx + 9, y_red), (xs - 14, y_red), "UNIFILAR")
    uc._breaker(lam, xs - 14, y_red, br["red"])
    lam.texto((xs - 8, y_red + 4), "SALIDA A RED", 1.3, "TEXTO", "centro")
    # Módem (lee el medidor solar) alimentado desde el barraje
    ox, oy = bx + 24, ty + 8
    lam.rect(ox, oy, 14, 9, "PROTECCION")
    lam.texto((ox + 7, oy + 6), "MODEM", 1.3, "TEXTO", "centro", negrita=True)
    lam.texto((ox + 7, oy + 3), "IN1043-INELCA", 1.0, "TEXTO", "centro")
    lam.linea((mx + 4.5, y_red - 3), (mx + 4.5, oy + 9), "COMUNIC", trazo="discontinuo")
    rs485 = ["RS485 apantallado", "A: azul · B: blanco azul", "Modem - medidor, L= 1 m"]
    for k, t in enumerate(rs485):
        lam.texto((mx + 6, oy + 20 - k * 2), t, 1.1, "TEXTO")
    ybm = y_red - 20
    lam.linea((bx, ybm), (bx + 8, ybm), "UNIFILAR")
    lam.linea((bx + 8, ybm), (bx + 8, oy + 17), "UNIFILAR")
    lam.linea((bx + 8, oy + 12), (bx + 8, oy + 4.5), "UNIFILAR")
    lam.linea((bx + 8, oy + 4.5), (ox, oy + 4.5), "UNIFILAR")
    lam.rect(bx + 5.6, oy + 12, 4.8, 5, "PROTECCION", relleno="#ffffff")
    lam.texto((bx + 8, oy + 14.5), "5 V", 1.1, "TEXTO", "centro")
    for k, t in enumerate(["Adaptador 110 VAC - 5 VDC", "Encauchetado 2x14 AWG (F+N)"]):
        lam.texto((bx + 4.4, oy + 16 - k * 2), t, 1.1, "TEXTO", "der")
    # Tierra del tablero
    lam.linea((bx - 20, ty + 4), (tx + 4, ty + 4), "TIERRA")
    lam.linea((bx - 20, ty + 4), (bx - 20, ty + 8), "TIERRA")
    lam.texto((bx - 18, ty + 5), "Barra T equipotencial · 8 AWG Cu verde", 1.1, "TIERRA")

    # ------------------------------------------------------------------ frontera del cliente
    rx, fx, fw, fy, fh = 380, 334, 72, 97, 128
    lam.rect(rx - 13, 250, 26, 1.4, "UNIFILAR", relleno="#000000")
    lam.texto((rx, 253.4), "RED EN BAJA TENSIÓN EXISTENTE (OR)", 1.5, "TEXTO", "centro")
    lam.linea((rx, 250), (rx, 245), "UNIFILAR")
    uc._kwh(lam, rx - 4.5, 239, capa="UNIFILAR")
    for k, t in enumerate(["Medidor del OR", "(existente)"]):
        lam.texto((rx - 6, 243 - k * 2), t, 1.2, "TEXTO", "der")
    lam.texto((rx + 2, 229.5), "Acometida existente", 1.1, "TEXTO")
    lam.texto((rx + 2, 227.5), "3F + N + T", 1.1, "TEXTO")
    lam.linea((rx, 239), (rx, 216), "UNIFILAR")
    uc._marcas_fases(lam, rx - 1.4, 234)
    lam.rect(fx, fy, fw, fh, "PROTECCION", trazo="discontinuo")
    lam.texto((fx + 1.5, fy + fh - 3), "FRONTERA DEL CLIENTE", 1.6, "PROTECCION", negrita=True)
    for k, t in enumerate(["Tablero general existente", *og["punto"]]):
        lam.texto((fx + 1.5, fy + fh - 6 - k * 2), t, 1.1, "TEXTO")
    # Totalizador existente
    lam.linea((rx, 216), (rx - 2, 211), "UNIFILAR")
    lam.circulo((rx, 210.6), 0.5, "UNIFILAR")
    lam.texto((rx - 4, 213.5), "TOTALIZADOR EXISTENTE", 1.15, "TEXTO", "der")
    lam.texto((rx - 4, 211.5), "(capacidad por confirmar)", 1.05, "ROJO", "der")
    lam.linea((rx, 210), (rx, 203), "UNIFILAR")
    # METER del inversor: ve todo el intercambio con la red
    lam.rect(rx - 6, 194, 12, 9, "AC", relleno="#eaf1fb")
    lam.texto((rx, 200), "METER", 1.6, "TEXTO", "centro", negrita=True)
    lam.texto((rx, 197), "LIVOLTEK", 1.1, "TEXTO", "centro")
    for k, t in enumerate(["METER del inversor", "Mide importación y", "exportación de toda",
                           "la vivienda"]):  # fmt: skip
        lam.texto((rx + 7.4, 201.4 - k * 2), t, 1.05, "TEXTO")
    yb = 142
    lam.linea((rx, 194), (rx, yb), "UNIFILAR")
    # Barraje existente, conexión FV y cargas
    lam.rect(fx + 5, yb - 0.7, fw - 10, 1.4, "UNIFILAR", relleno="#000000")
    lam.texto((fx + fw - 4.5, yb + 2), "Barraje existente 220 V", 1.2, "TEXTO", "der")
    xc = fx + 9
    lam.linea((xs - 2, y_red), (xc, y_red), "UNIFILAR")
    uc._marcas_fases(lam, tx + tw + 2, y_red)
    lam.linea((xc, y_red), (xc, 163), "UNIFILAR")
    lam.rect(xc - 1.6, 155, 3.2, 8, "PROTECCION", relleno="#ffffff")
    lam.linea((xc - 1.6, 155), (xc + 1.6, 163), "PROTECCION")
    lam.linea((xc, 155), (xc, yb), "UNIFILAR")
    for k, t in enumerate(["INTERRUPTOR FV NUEVO", f"{br['red']} · 10 kA · 220 V",
                           "PUNTO DE CONEXIÓN"]):  # fmt: skip
        lam.texto((xc + 3.4, 160.6 - k * 2.3), t, 1.3, "TEXTO", negrita=k != 1)
    n = 7
    for k in range(n):
        x = fx + 9 + k * (fw - 18) / (n - 1)
        uc._ramal(lam, x, yb, 116)
        lam.polilinea([(x - 0.9, 117), (x + 0.9, 117), (x, 115)], "PROTECCION", cerrada=True,
                      relleno="#e67e22")  # fmt: skip
    lam.texto((fx + fw / 2, 110), "CARGAS EXISTENTES DE LA VIVIENDA", 1.4, "TEXTO", "centro",
              negrita=True)  # fmt: skip
    lam.texto((fx + fw / 2, 107.4), "Alimentadas siempre desde la red y el FV en paralelo", 1.05,
              "TEXTO", "centro")  # fmt: skip
    lam.texto((fx + fw / 2, 105.4), "(no quedan respaldadas si falla la red)", 1.05, "ROJO",
              "centro")  # fmt: skip
    # Acometida FV: rótulo entre los dos tableros, dentro del tablero FV
    y0 = y_red - 11.5
    lam.texto((tx + tw - 1.5, y0), "ACOMETIDA FV", 1.4, "TEXTO", "der", negrita=True)
    for k, t in enumerate([*og["acometida"], texto_l(og["l_ac"])]):
        lam.texto((tx + tw - 1.5, y0 - 2.3 - k * 2), t, 1.1, "TEXTO", "der",
                  negrita=k == len(og["acometida"]))  # fmt: skip
    # Cable de comunicación del METER hasta la frontera
    xm, y_utp = centros["METER"], iy - 11
    x_u = fx + 3
    lam.polilinea([(xm, iy + 2), (xm, y_utp), (x_u, y_utp), (x_u, 198.5), (rx - 6, 198.5)],
                  "CONTROL")  # fmt: skip
    lam.texto((206, y_utp + 1), f"CABLE UTP CAT 6 APANTALLADO · PUERTO METER → METER EN LA "
              f"FRONTERA · {texto_l(og['l_meter'])} · CORAZA ¾\"", 1.25, "TEXTO")  # fmt: skip

    _tabla_tramos(lam, 158, 95, og["tramos"], og["notas"])
