"""Render realista de la terraza Riomar con Blender (módulo bpy), desde la escena de los planos.

    python -m engine.planos.casas_riomar --escena escena.json
    <python con bpy> engine/modelo3d/render_riomar.py escena.json <salida> [ancho muestras vistas]

Marco local en metros: +x noroeste, +y suroeste, z = 0 en el piso de la terraza. Mobiliario, ciudad
y mar son ambientación; la terraza, la pérgola, los módulos y los equipos son los de los planos.
"""

import math
import random

import bpy
from blender_base import (
    ACERO,
    ALU,
    AMAR,
    BLANCO,
    GALV,
    GRIS,
    MADERA,
    NEGRO,
    PANEL,
    RAL,
    TELA,
    VERDE,
    E,
    barra,
    bruma,
    caja,
    con_ruido,
    esc,
    iluminar,
    ladrillo,
    malla,
    material,
    mm,
    prisma,
    renderizar,
    tubo,
)

LAD = ladrillo()
PANETE = con_ruido(material("panete", (0.4, 0.27, 0.21), 0.9), (0.36, 0.235, 0.185),
                   (0.42, 0.285, 0.225), 1.3, 0.25)  # fmt: skip
PISO = con_ruido(material("piso", (0.5, 0.46, 0.4), 0.85), (0.33, 0.29, 0.24),
                 (0.56, 0.51, 0.44), 0.55, 0.35, 45)  # fmt: skip
LOSA = con_ruido(material("losa", (0.5, 0.5, 0.48), 0.9), (0.4, 0.39, 0.37), (0.55, 0.54, 0.52),
                 0.8, 0.2)  # fmt: skip
CONC = con_ruido(material("concreto", (0.5, 0.5, 0.48), 0.8), (0.42, 0.41, 0.39),
                 (0.54, 0.53, 0.51), 3, 0.2)  # fmt: skip


def muro_con_franja(nombre, c, z1, franja=0.38):
    """Volumen de ladrillo con la franja de concreto pañetado en la corona (foto)."""
    x0, x1, y0, y1 = mm(c)
    caja(nombre, x0, x1, y0, y1, -0.05, z1 - franja, LAD)
    caja(nombre + "_franja", x0 - 0.05, x1 + 0.05, y0 - 0.05, y1 + 0.05, z1 - franja, z1, PANETE,
         LOSA, bisel=0.008)  # fmt: skip


# --- terraza y volúmenes existentes
T = [(x / 1000, y / 1000) for x, y in E["terraza"]]
prisma("piso", T, -0.5, 0, PANETE, PISO)
h_p = E["pretil"][0] / 1000
prisma("pretil", [mm(q) for q in E["pretil_planta"]], 0, h_p, LAD)
prisma("albardilla", [mm(q) for q in E["tapa_planta"]], h_p, h_p + 0.06, PANETE)
za, zb = E["z_alta"] / 1000, E["z_baja"] / 1000
muro_con_franja("alta", E["alta"], za)
for k, c in enumerate(E["bajas"]):
    muro_con_franja(f"baja{k}", c, zb, 0.3)
b = E["bloque"]
muro_con_franja("escalera", [b[0], b[1], b[2] - 60, b[3]], za + 0.001)
m = mm(E["murete"])
caja("murete", *m, 0, h_p, LAD)
caja("murete_c", m[0] - 0.03, m[1], m[2] - 0.03, m[3] + 0.03, h_p, h_p + 0.06, PANETE)
# celosía de la foto en el muro de la terraza alta
cx0, cx1, cz0, cz1 = 5.45, 6.55, 1.45, 2.15
caja("celosia_f", cx0, cx1, -0.02, 0.012, cz0, cz1, NEGRO)
for k in range(12):
    z = cz0 + 0.03 + k * (cz1 - cz0 - 0.06) / 11
    barra("celosia", (cx0 + 0.03, 0.035, z), (cx1 - 0.03, 0.035, z), 0.035, 0.012, ALU, 0)
marco = [(cx0 - 0.03, cx0 + 0.02, cz0 - 0.03, cz1 + 0.03)]
marco += [(cx1 - 0.02, cx1 + 0.03, cz0 - 0.03, cz1 + 0.03)]
marco += [(cx0, cx1, cz0 - 0.03, cz0 + 0.02), (cx0, cx1, cz1 - 0.02, cz1 + 0.03)]
for c in marco:
    caja("celosia_m", c[0], c[1], 0, 0.06, c[2], c[3], ALU, bisel=0.003)
# buitrón con tapa y rejilla
x0, x1, y0, y1, z1 = mm(E["buitron"])
caja("buitron", x0, x1, y0, y1, 0, z1 - 0.2, PANETE, bisel=0.006)
caja("buitron_n", x0 + 0.06, x1 - 0.06, y0 + 0.06, y1 - 0.06, z1 - 0.2, z1, NEGRO)
for xx in (x0, x1 - 0.08):
    for yy in (y0, y1 - 0.08):
        caja("buitron_p", xx, xx + 0.08, yy, yy + 0.08, z1 - 0.2, z1, PANETE)
for k in range(4):
    z = z1 - 0.17 + k * 0.045
    caja("rejilla", x0 + 0.02, x1 - 0.02, y0 + 0.02, y1 - 0.02, z, z + 0.012, GRIS)
caja("buitron_t", x0 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1, z1, z1 + 0.09, CONC, bisel=0.01)

# --- pérgola
for x, y, dado, zt in E["columnas"]:
    x, y, dado, zt = x / 1000, y / 1000, dado / 1000, zt / 1000
    if dado:
        caja("dado", x - 0.225, x + 0.225, y - 0.225, y + 0.225, 0, dado, CONC, bisel=0.008)
    caja("placa", x - 0.15, x + 0.15, y - 0.15, y + 0.15, dado, dado + 0.0254, ACERO, bisel=0.003)
    for i in (-0.1, 0, 0.1):  # 8 pernos por placa
        for j in (-0.1, 0, 0.1):
            if i or j:
                caja("perno", x + i - 0.011, x + i + 0.011, y + j - 0.011, y + j + 0.011,
                     dado + 0.0254, dado + 0.06, GALV, bisel=0.004)  # fmt: skip
    caja(
        "columna",
        x - 0.075,
        x + 0.075,
        y - 0.075,
        y + 0.075,
        dado + 0.02,
        zt + 0.02,
        ACERO,
        bisel=0.012,
    )
for k, (xa, ya, zv, xb, yb, zw, an, al) in enumerate(E["vigas"]):
    q = 0.0006 * (k % 3)  # evita caras coincidentes en los nudos
    barra("viga", (xa / 1000, ya / 1000, zv / 1000 - q), (xb / 1000, yb / 1000, zw / 1000 - q),
          an / 1000, al / 1000, ACERO, 0.008)  # fmt: skip
    if ya == 0 and xa == xb:  # ménsula al muro
        w = 0.5 if an == 150 else 0.28
        zb_ = (zv - al) / 1000
        caja("mensula_p", xa / 1000 - w / 2, xa / 1000 + w / 2, 0, 0.019, zb_ - 0.24, zb_, ACERO)
        caja("mensula_a", xa / 1000 - w / 2, xa / 1000 + w / 2, 0, 0.25, zb_ - 0.012, zb_, ACERO)
        for s in (-1, 1):
            xc = xa / 1000 + s * (an / 2000 - 0.005)
            xf = xc + 0.0095
            z_c, z_d = zb_ - 0.012, zb_ - 0.2
            v = [(k, y, z) for k in (xc, xf) for y, z in ((0.02, z_c), (0.24, z_c), (0.02, z_d))]
            caras = [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)]
            malla("cartela", v, caras, [ACERO])

# --- módulos, rieles y grapas
for x, ya, yb, z in E["rieles"]:
    x, ya, yb, z = x / 1000, ya / 1000, yb / 1000, z / 1000
    barra("riel", (x, ya, z + 0.05), (x, yb, z + 0.05), 0.04, 0.05, ALU, 0.003)


def modulo(q):
    x0, x1, y0, y1 = (q[k] / 1000 for k in ("x0", "x1", "y0", "y1"))
    z0, z1, e = q["z0"] / 1000, q["z1"] / 1000, q["e"] / 1000
    a = [(x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0)]
    t = [(x, y, z + e) for x, y, z in a]
    malla("marco", a + t, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                           (3, 0, 4, 7)], [ALU], bisel=0.002)  # fmt: skip
    f = 0.011
    s = (z1 - z0) / (x1 - x0)

    def p(x, y, dz):
        return (x, y, z0 + (x - x0) * s + e + dz)

    v = [p(x0 + f, y0 + f, 0.0012), p(x1 - f, y0 + f, 0.0012), p(x1 - f, y1 - f, 0.0012),
         p(x0 + f, y1 - f, 0.0012)]  # fmt: skip
    largo_x = (x1 - x0) > (y1 - y0)
    uv = [(1, 0), (1, 1), (0, 1), (0, 0)] if largo_x else [(0, 0), (1, 0), (1, 1), (0, 1)]
    malla("vidrio", v, [(0, 1, 2, 3)], [PANEL], uvs=[uv])
    # caja de conexión y reverso
    v = [p(x0 + f, y0 + f, -e - 0.0012), p(x1 - f, y0 + f, -e - 0.0012),
         p(x1 - f, y1 - f, -e - 0.0012), p(x0 + f, y1 - f, -e - 0.0012)]  # fmt: skip
    malla("reverso", v, [(3, 2, 1, 0)], [BLANCO])


losa = [q for q in E["modulos"] if q["zona"] == "losa"]
for q in E["modulos"]:
    modulo(q)
for yy in (0.542, 2.278 - 0.542):  # soporte de los 3 módulos de la losa
    y = losa[0]["y0"] / 1000 + yy
    ini, fin = min(losa, key=lambda q: q["x0"]), max(losa, key=lambda q: q["x1"])
    xa, xb, z_a, z_b = ini["x0"] / 1000, fin["x1"] / 1000, ini["z0"] / 1000, fin["z1"] / 1000
    barra("riel_losa", (xa, y, z_a), (xb, y, z_b), 0.04, 0.05, ALU, 0.003)
    for t in (0.08, 0.5, 0.92):
        x, z = xa + t * (xb - xa), z_a + t * (z_b - z_a) - 0.05
        caja("pata", x - 0.02, x + 0.02, y - 0.02, y + 0.02, za, z, ALU)
        caja("lastre", x - 0.2, x + 0.2, y - 0.1, y + 0.1, za, za + 0.08, CONC, bisel=0.008)
perg = [q for q in E["modulos"] if q["zona"] == "pergola"]
for x, _ya, _yb, _z in E["rieles"]:  # grapas entre módulos
    fila = [q for q in perg if q["x0"] <= x <= q["x1"]]
    for q in fila:
        z = (q["z0"] + (x - q["x0"]) / (q["x1"] - q["x0"]) * (q["z1"] - q["z0"]) + q["e"]) / 1000
        for y in (q["y0"] / 1000 - 0.005, q["y1"] / 1000 + 0.005):
            caja("grapa", x / 1000 - 0.03, x / 1000 + 0.03, y - 0.018, y + 0.018, z, z + 0.006, ALU)

# --- equipos
x0, x1, y0, y1, z0, z1 = mm(E["inversor"])
caja("inversor", x0 + 0.03, x1, y0, y1, z0, z1, BLANCO, bisel=0.022)
caja("inv_s", x0, x0 + 0.03, y0 + 0.08, y1 - 0.08, z0 + 0.05, z1 - 0.05, GALV)
caja("inv_b", x0 + 0.04, x1 + 0.0015, y0 + 0.03, y1 - 0.03, z0 + 0.03, z0 + 0.1, GRIS, bisel=0.006)
yc = (y0 + y1) / 2
caja("inv_d", x1, x1 + 0.003, yc - 0.075, yc + 0.075, z0 + 0.25, z0 + 0.34, NEGRO, bisel=0.001)
for k in range(3):
    caja(
        "inv_l",
        x1,
        x1 + 0.004,
        yc - 0.05 + k * 0.04,
        yc - 0.038 + k * 0.04,
        z0 + 0.2,
        z0 + 0.206,
        VERDE,
    )
x0, x1, y0, y1, z0, z1 = mm(E["bateria"])
caja("bat_base", x0 + 0.015, x1 - 0.015, y0 + 0.02, y1 - 0.02, 0, 0.09, NEGRO)
for k, (a, c) in enumerate(((0.09, 0.40), (0.404, 0.714))):
    caja(f"bat{k}", x0, x1, y0, y1, a, c, BLANCO, bisel=0.014)
caja("bms", x0, x1, y0, y1, 0.718, z1, GRIS, bisel=0.014)
caja("bms_l", x1, x1 + 0.003, y0 + 0.1, y0 + 0.2, 0.79, 0.796, VERDE)
x0, x1, y0, y1, z0, z1 = mm(E["tablero"])
caja("tablero", x0, x1 - 0.02, y0, y1, z0, z1, RAL, bisel=0.006)
caja("tab_p", x1 - 0.018, x1, y0 + 0.004, y1 - 0.004, z0 + 0.004, z1 - 0.004, RAL, bisel=0.006)
caja(
    "tab_c",
    x1,
    x1 + 0.014,
    y1 - 0.05,
    y1 - 0.03,
    (z0 + z1) / 2 - 0.05,
    (z0 + z1) / 2 + 0.05,
    NEGRO,
    bisel=0.004,
)
yc, zc = (y0 + y1) / 2, z1 - 0.2
malla("riesgo", [(x1 + 0.002, yc - 0.06, zc - 0.05), (x1 + 0.002, yc + 0.06, zc - 0.05),
                 (x1 + 0.002, yc, zc + 0.054)], [(0, 1, 2)], [AMAR])  # fmt: skip
malla("rayo", [(x1 + 0.003, yc + 0.012, zc + 0.02), (x1 + 0.003, yc - 0.016, zc - 0.012),
               (x1 + 0.003, yc - 0.002, zc - 0.012), (x1 + 0.003, yc - 0.012, zc - 0.04),
               (x1 + 0.003, yc + 0.018, zc - 0.004), (x1 + 0.003, yc + 0.003, zc - 0.004)],
      [(0, 1, 2, 3, 4, 5)], [NEGRO])  # fmt: skip
R = {k: [mm(q) for q in v] for k, v in E["rutas"].items()}
tubo("dc", R["dc"], 0.0165, NEGRO)
tubo("ac", R["ac"], 0.0245, GALV)
tubo("enlace", R["enlace"], 0.0245, NEGRO, 0.07, False)
tubo("bat_c", R["bat"], 0.016, NEGRO, 0.06, False)
q = R["dc"][0]
caja(
    "paso",
    q[0] - 0.05,
    q[0] + 0.05,
    q[1] - 0.05,
    q[1] + 0.05,
    q[2] - 0.045,
    q[2] + 0.045,
    RAL,
    bisel=0.005,
)

# --- ambientación: comedor bajo la pérgola
mx, my = 1.2, 4.35
caja("mesa", mx - 1.1, mx + 1.1, my - 0.48, my + 0.48, 0.71, 0.75, MADERA, bisel=0.006)
for sx in (-0.98, 0.98):
    for sy in (-0.38, 0.38):
        caja(
            "mesa_p", mx + sx - 0.03, mx + sx + 0.03, my + sy - 0.03, my + sy + 0.03, 0, 0.71, ACERO
        )
for k in range(3):
    for s in (-1, 1):
        cx, cy = mx - 0.7 + k * 0.7, my + s * 0.72
        caja("silla", cx - 0.23, cx + 0.23, cy - 0.23, cy + 0.23, 0.42, 0.48, TELA, bisel=0.02)
        y_r = cy + s * 0.22
        caja("silla_r", cx - 0.23, cx + 0.23, min(y_r, y_r + s * 0.04), max(y_r, y_r + s * 0.04),
             0.5, 0.86, TELA, bisel=0.015)  # fmt: skip
        for i in (-0.2, 0.2):
            for j in (-0.2, 0.2):
                h = 0.8 if j * s > 0 else 0.42
                caja(
                    "silla_p",
                    cx + i - 0.012,
                    cx + i + 0.012,
                    cy + j - 0.012,
                    cy + j + 0.012,
                    0,
                    h,
                    ACERO,
                )

# --- torre, ciudad y mar (contexto esquemático, con bruma por distancia)
prisma("torre", T + [(9.2, -14), (-6, -14)], -74.3, -0.5, PANETE, LOSA)


Z_S = -74.3
calle = bruma(material("calle", (0.11, 0.11, 0.112), 0.95))
caja("calle", -1000, 1000, -1000, 1000, Z_S - 1, Z_S, calle)
agua = bruma(material("mar", (0.025, 0.085, 0.115), 0.2), 4500)
caja("mar", -14000, 14000, -14000, 14000, Z_S - 3, Z_S - 2, agua)
COL = [
    (0.50, 0.48, 0.44),
    (0.30, 0.17, 0.12),
    (0.60, 0.59, 0.56),
    (0.33, 0.33, 0.33),
    (0.40, 0.30, 0.22),
]
CASAS = [bruma(material(f"c{i}", c, 0.9)) for i, c in enumerate(COL)]
JARDIN = bruma(material("jardin", (0.075, 0.115, 0.04), 1))
HOJA = bruma(con_ruido(material("hoja", (0.05, 0.09, 0.03), 0.9), (0.025, 0.055, 0.015),
                       (0.085, 0.135, 0.045), 0.6))  # fmt: skip
lotes = {i: ([], []) for i in range(len(CASAS))}
arboles = []


def lote(i, x0, x1, y0, y1, z):
    v, c = lotes[i]
    n = len(v)
    v += [(x0, y0, Z_S), (x1, y0, Z_S), (x1, y1, Z_S), (x0, y1, Z_S), (x0, y0, z), (x1, y0, z),
          (x1, y1, z), (x0, y1, z)]  # fmt: skip
    c += [(n + a, n + b, n + c_, n + d) for a, b, c_, d in
          ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]  # fmt: skip


BX, BY = 84.0, 48.0  # manzanas: lotes a los dos lados, antejardín y andenes
for i in range(-10, 10):
    for j in range(-17, 17):
        cx, cy = i * BX + 40, j * BY + 20
        if math.hypot(cx, cy) > 820 or (abs(cx) < 45 and abs(cy) < 30):
            continue
        caja("manzana", cx - 37, cx + 37, cy - 19, cy + 19, Z_S, Z_S + 0.15, JARDIN)
        if random.random() < 0.07:  # parque
            arboles += [
                (cx + random.uniform(-34, 34), cy + random.uniform(-16, 16)) for _ in range(24)
            ]
            continue
        torre = random.random() < 0.06
        for lado in (-1, 1):
            x = cx - 36
            while x < cx + 30:
                w = random.uniform(8, 13) if not torre else 24
                z = Z_S + (random.uniform(5.5, 10.5) if not torre else random.uniform(28, 58))
                f0, f1 = sorted((cy + lado * 1.5, cy + lado * random.uniform(12.5, 15.5)))
                k = random.randrange(len(CASAS))
                x1 = min(x + w - 0.3, cx + 37)
                lote(k, x, x1, f0, f1, z)
                if not torre and random.random() < 0.6:  # segundo volumen o tanque
                    a = random.uniform(2, 4)
                    lote(2, x + 1, x + 1 + a, f0 + 2, f0 + 2 + a, z + random.uniform(1, 2.6))
                x += w + (10 if torre else 0)
            arboles += [(cx + random.uniform(-36, 36), cy + lado * 17.6) for _ in range(5)]
for i, (v, c) in lotes.items():
    malla(f"lotes{i}", v, c, [CASAS[i]])
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1)
copa = bpy.context.object
for v in copa.data.vertices:
    v.co *= 1 + 0.22 * math.sin(7 * v.co.x + 3) * math.sin(6 * v.co.y) + random.uniform(-0.07, 0.07)
copa.data.materials.append(HOJA)
for x, y in arboles:
    o = bpy.data.objects.new("arbol", copa.data)
    r = random.uniform(1.8, 3.8)
    o.location, o.scale = (x, y, Z_S + r * 1.25), (r, r, r * 0.9)
    o.rotation_euler[2] = random.uniform(0, 6)
    esc.collection.objects.link(o)
copa.location.z = -200

iluminar(262.0, 40.0)  # sol de la tarde (ilumina el muro de los equipos)
renderizar()
