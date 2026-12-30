"""Render realista del conjunto Natura con Blender (módulo bpy), desde la escena de los planos.

    python -m engine.planos.casas_natura --escena escena.json
    <python con bpy> engine/modelo3d/render_natura.py escena.json <salida> [ancho muestras vistas]

Marco local en metros: x = 0 en la pared del cuarto, +x hacia la terraza, +y hacia la puerta. El
cuarto, la puerta, la claraboya, los módulos y los equipos son los de los planos; el contorno de la
terraza, las condensadoras y la ciudad son ambientación según las fotos.
"""

import math
import random

import bpy
from blender_base import (
    ALU,
    AMAR,
    BLANCO,
    GALV,
    GRIS,
    NEGRO,
    PANEL,
    RAL,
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

G1, G2, JUNTA = (0.30, 0.255, 0.215), (0.19, 0.16, 0.135), (0.33, 0.29, 0.25)
LAD = ladrillo(G1, G2, JUNTA, ancho=0.39, hilada=0.065, desfase=0.38)
# ladrillos parados de la corona y el dintel
SOGA = ladrillo((0.25, 0.21, 0.18), (0.17, 0.145, 0.12), JUNTA, 0.068, 0.23, 0.0)
PISO = con_ruido(material("manto", (0.03, 0.27, 0.25), 0.55), (0.018, 0.2, 0.19),
                 (0.045, 0.31, 0.285), 0.7, 0.7, 5)  # fmt: skip
PANETE = con_ruido(material("panete", (0.4, 0.39, 0.38), 0.95), (0.33, 0.325, 0.32),
                   (0.45, 0.44, 0.42), 1.5, 0.6, 35)  # fmt: skip
CONC = con_ruido(material("concreto", (0.5, 0.5, 0.48), 0.8), (0.42, 0.41, 0.39),
                 (0.54, 0.53, 0.51), 3, 0.2)  # fmt: skip
INTERIOR = material("interior", (0.75, 0.74, 0.7), 0.9)
BALDOSA = material("baldosa", (0.55, 0.5, 0.44), 0.35)
VIDRIO = material("vidrio", (0.5, 0.6, 0.58), 0.04, 0.0, Alpha=0.3)
ARCILLA = material("arcilla", (0.5, 0.17, 0.08), 0.9)
LINEA = material("linea", (0.75, 0.42, 0.02), 0.7)
PVC = material("pvc", (0.7, 0.7, 0.66), 0.4)

# --- terraza (el piso deja el hueco de la claraboya)
T = [mm(p) for p in E["terraza"]]
h_p, e_p = mm(E["pretil"])
cx0, cx1, cy0, cy1, hc = mm(E["claraboya"])
qx, qy = mm(E["quiebre"])
xo, ys, xe, yn = T[0][0], T[0][1], T[1][0], T[-1][1]
for c in ((xo, xe, ys, cy0), (xo, cx0, cy0, yn), (cx1, qx, cy0, yn), (cx0, cx1, cy1, yn)):
    caja("piso", *c, -0.5, 0, PANETE, PISO)
Z_S = -11.0
caja("edificio1", xo - e_p, xe + e_p, ys - e_p, qy + e_p, Z_S, -0.5, PANETE)
caja("edificio2", xo - e_p, qx + e_p, qy, yn + e_p, Z_S, -0.501, PANETE)
# (x0, x1, y0, y1, lado interior): el manto sube solo por la cara interior
muros = [
    (xo - e_p, xe + e_p, ys - e_p, ys, "y1"),
    (xe, xe + e_p, ys, qy + e_p, "x0"),
    (qx, xe, qy, qy + e_p, "y0"),
    (qx, qx + e_p, qy + e_p, yn + e_p, "x0"),
    (xo - e_p, qx, yn, yn + e_p, "y0"),
    (xo - e_p, xo, ys, yn, "x1"),
]
for x0, x1, y0, y1, lado in muros:
    caja("pretil", x0, x1, y0, y1, -0.5, h_p, PANETE, bisel=0.01)
    largo_x = x1 - x0 > y1 - y0
    n = int(max(x1 - x0, y1 - y0) / 2.3)
    for k in range(n):  # pilastras
        t = (k + 0.5) / n
        if largo_x:
            px = x0 + t * (x1 - x0)
            caja("pilastra", px - 0.15, px + 0.15, y0 - 0.07, y1 + 0.07, -0.5, h_p - 0.002, PANETE)
        else:
            py = y0 + t * (y1 - y0)
            caja("pilastra", x0 - 0.07, x1 + 0.07, py - 0.15, py + 0.15, -0.5, h_p - 0.002, PANETE)
    c = {"x0": x0, "x1": x1, "y0": y0, "y1": y1}
    v = c[lado]
    op = lado[0] + ("1" if lado[1] == "0" else "0")
    c[lado], c[op] = (v - 0.09, v) if lado[1] == "0" else (v + 0.09, v)
    x_, X_, y_, Y_ = *sorted((c["x0"], c["x1"])), *sorted((c["y0"], c["y1"]))
    caja("zocalo", x_, X_, y_, Y_, 0, 0.13, PISO, bisel=0.03)

# --- cuarto de ladrillo con el vano de la puerta
lc, fc, h = mm(E["cuarto"])
p0, p1, hp = mm(E["puerta"])
z_s = h - 0.23
caja("m_sur", -fc, 0, 0, 0.15, 0, z_s, LAD)
caja("m_norte", -fc, 0, lc - 0.15, lc, 0, z_s, LAD)
caja("m_oeste", -fc, -fc + 0.15, 0.15, lc - 0.15, 0, z_s, LAD)
caja("m_e1", -0.15, 0, 0.15, p0, 0, z_s, LAD)
caja("m_e2", -0.15, 0, p1, lc - 0.15, 0, z_s, LAD)
caja("m_e3", -0.15, 0, p0, p1, hp + 0.2, z_s, LAD)
caja("dintel", -0.149, 0.002, p0, p1, hp, hp + 0.2, SOGA)
prisma("corona", [(-fc, 0), (0, 0), (0, lc), (-fc, lc)], z_s, h, SOGA, PANETE)
caja("piso_c", -fc + 0.15, 0, 0.15, lc - 0.15, 0, 0.03, BALDOSA)
caja("int_o", -2.6, -2.55, 0.16, lc - 0.16, 0.03, z_s - 0.05, INTERIOR)
caja("int_t", -2.6, -0.16, 0.16, lc - 0.16, z_s - 0.1, z_s - 0.01, INTERIOR)
for a, b in ((0, p0), (p1, lc)):  # el manto sube por la pared
    caja("zocalo_c", 0, 0.03, a, b, 0, 0.12, PISO, bisel=0.012)
caja("zocalo_s", -fc, 0.03, -0.03, 0, 0, 0.12, PISO, bisel=0.012)
for a, b, c, d in ((p0, p0 + 0.04, 0.03, hp), (p1 - 0.04, p1, 0.03, hp),
                   (p0 + 0.04, p1 - 0.04, hp - 0.04, hp)):  # fmt: skip
    caja("marco_p", -0.06, 0.012, a, b, c, d, BLANCO, bisel=0.003)
tubo("pararrayos", [(-0.1, 0.1, h), (-0.1, 0.1, h + 0.75)], 0.006, GALV, grapas=False)

# hoja abierta contra la pared, con persianas de aluminio
w = E["hoja"] / 1000
HOJA = material("hoja_al", (0.6, 0.63, 0.65), 0.4, 0.5)
x_a, x_b = 0.05, 0.16  # bisagra y borde libre


def hoja(y0, y1, z0, z1, e, dx=0.0):
    f = [(x_a + (x_b - x_a) * (p0 - y) / w + dx, y) for y in (y0, y1)]
    prisma("hoja", [f[0], f[1], (f[1][0] + e, y1), (f[0][0] + e, y0)], z0, z1, HOJA)


for a, b, c, d in ((p0 - w, p0 - w + 0.08, 0.05, hp), (p0 - 0.09, p0 - 0.01, 0.05, hp),
                   (p0 - w + 0.08, p0 - 0.09, 0.05, 0.16),
                   (p0 - w + 0.08, p0 - 0.09, 1.02, 1.12),
                   (p0 - w + 0.08, p0 - 0.09, hp - 0.09, hp)):  # fmt: skip
    hoja(a, b, c, d, 0.045)
for z0, z1 in ((0.16, 1.02), (1.12, hp - 0.09)):
    n = int((z1 - z0) / 0.05)
    for k in range(n):
        z = z0 + k * (z1 - z0) / n
        hoja(p0 - w + 0.08, p0 - 0.09, z, z + 0.043, 0.02, 0.012)
caja("manija", 0.2, 0.24, p0 - w + 0.02, p0 - w + 0.15, 1.05, 1.07, GALV, bisel=0.004)

# --- claraboya: brocal con el manto, vacío y vidrios con juntas
for c in (
    (cx0, cx1, cy0, cy0 + 0.15),
    (cx0, cx1, cy1 - 0.15, cy1),
    (cx0, cx0 + 0.15, cy0 + 0.15, cy1 - 0.15),
    (cx1 - 0.15, cx1, cy0 + 0.15, cy1 - 0.15),
):
    caja("brocal", *c, -0.5, hc, PISO, bisel=0.012)
caja("vacio", cx0 + 0.001, cx1 - 0.001, cy0 + 0.001, cy1 - 0.001, -3.2, -3.1, BALDOSA)
for c in ((cx0, cx0 + 0.02, cy0, cy1), (cx1 - 0.02, cx1, cy0, cy1),
          (cx0, cx1, cy0, cy0 + 0.02), (cx0, cx1, cy1 - 0.02, cy1)):  # fmt: skip
    caja("vacio_m", *c, -3.1, -0.5, INTERIOR)
g = 0.06
caja("vidrio", cx0 - g, cx1 + g, cy0 - g, cy1 + g, hc + 0.03, hc + 0.042, VIDRIO)
xm, ym = (cx0 + cx1) / 2, (cy0 + cy1) / 2
for c in ((cx0 - g, cx1 + g, ym - 0.02, ym + 0.02), (xm - 0.02, xm + 0.02, cy0 - g, cy1 + g)):
    caja("junta", *c, hc - 0.02, hc + 0.05, ALU, bisel=0.004)
for c in ((cx0, cx1, cy0, cy0 + 0.05), (cx0, cx1, cy1 - 0.05, cy1), (cx0, cx0 + 0.05, cy0, cy1),
          (cx1 - 0.05, cx1, cy0, cy1)):  # fmt: skip
    caja("perfil", *c, hc, hc + 0.03, ALU)
for k in range(3):  # tubos de PVC entre la pared y la claraboya (foto)
    xx = 0.18 + 0.14 * k
    tubo("pvc", [(xx, 7.0 + 0.1 * k, 0), (xx, 7.0 + 0.1 * k, 0.28), (xx, 8.4, 0.28)], 0.04, PVC,
         grapas=False)  # fmt: skip

# --- líneas amarillas junto a la pared (foto)
lin = [(0.75, -2.9), (0.75, 3.35), (1.15, 3.35), (1.15, 5.15), (2.4, 5.15)]
for i, ((xa, ya), (xb, yb)) in enumerate(zip(lin[:-1], lin[1:], strict=True)):
    s = 0.025
    z = 0.004 + 0.0008 * (i % 2)
    caja("linea", min(xa, xb) - s, max(xa, xb) + s, min(ya, yb) - s, max(ya, yb) + s, 0, z,
         LINEA)  # fmt: skip

# --- condensadoras contra el pretil del fondo, sobre ladrillos (foto)
for yc in (0.2, 1.4, 4.3):
    x0, x1 = xe - 0.75, xe - 0.42
    for y in (yc - 0.3, yc + 0.3):
        caja("lad", x0 - 0.02, x1 + 0.02, y - 0.1, y + 0.1, 0, 0.14, ARCILLA, bisel=0.004)
    caja("cond", x0, x1, yc - 0.42, yc + 0.42, 0.14, 0.72, BLANCO, bisel=0.02)
    for r, mat, dx in ((0.24, GRIS, 0.004), (0.225, NEGRO, 0.006), (0.06, GRIS, 0.012)):
        bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=0.01, vertices=48,
                                            location=(x0 - dx, yc + 0.1, 0.43),
                                            rotation=(0, math.pi / 2, 0))  # fmt: skip
        bpy.context.object.data.materials.append(mat)


# --- módulos, rieles, patas y bloques
def modulo(q):
    x0, x1, y0, y1, z0, z1, e = (q[k] / 1000 for k in ("x0", "x1", "y0", "y1", "z0", "z1", "e"))
    a = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1)]
    t = [(x, y, z + e) for x, y, z in a]
    malla("marco", a + t, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                           (3, 0, 4, 7)], [ALU], bisel=0.002)  # fmt: skip
    f, s = 0.011, (z1 - z0) / (y1 - y0)

    def cara(dz):
        return [
            (x, y, z0 + (y - y0) * s + dz)
            for x, y in ((x0 + f, y0 + f), (x1 - f, y0 + f), (x1 - f, y1 - f), (x0 + f, y1 - f))
        ]

    malla("vidrio_m", cara(e + 0.0012), [(0, 1, 2, 3)], [PANEL],
          uvs=[[(0, 0), (1, 0), (1, 1), (0, 1)]])  # fmt: skip
    malla("reverso", cara(-0.0012), [(3, 2, 1, 0)], [BLANCO])


for q in E["modulos"]:
    modulo(q)
bl = mm(E["bloque"])
R4 = []
for *c, px in E["rieles"]:
    xa, xb, y, z, hr = mm(c)
    px = mm(px)
    R4.append((y, z, px))
    barra("riel", (xa, y, z + hr), (xb, y, z + hr), 0.04, hr, ALU, 0.003)
    for x in px:
        caja("caucho", x - bl[0] / 2 - 0.02, x + bl[0] / 2 + 0.02, y - bl[1] / 2 - 0.02,
             y + bl[1] / 2 + 0.02, 0, 0.008, NEGRO)  # fmt: skip
        caja("bloque", x - bl[0] / 2, x + bl[0] / 2, y - bl[1] / 2, y + bl[1] / 2, 0.008, bl[2],
             CONC, bisel=0.01)  # fmt: skip
        caja("platina", x - 0.05, x + 0.05, y - 0.05, y + 0.05, bl[2], bl[2] + 0.006, GALV)
        caja("pata", x - 0.02, x + 0.02, y - 0.02, y + 0.02, bl[2], z, ALU, bisel=0.003)
    fila = [q for q in E["modulos"] if q["y0"] / 1000 < y < q["y1"] / 1000]
    fila = [q for q in fila if xa < q["x0"] / 1000 + 0.1 < xb]
    for q in fila:
        for x in (q["x0"] / 1000 - 0.005, q["x1"] / 1000 + 0.005):
            caja("grapa", x - 0.018, x + 0.018, y - 0.03, y + 0.03, z + hr + 0.028, z + hr + 0.036,
                 ALU)  # fmt: skip
for (ya, _za, px), (yb, zb, _p) in zip(R4[::2], R4[1::2], strict=True):
    for x in (px[0], px[-1]):
        barra("riostra", (x + 0.03, ya, bl[2] + 0.06), (x + 0.03, yb, zb - 0.03), 0.006, 0.035,
              ALU, 0)  # fmt: skip

# --- equipos: el frente mira a +x
x0, x1, y0, y1, z0, z1 = mm(E["inversor"])
yc = (y0 + y1) / 2
caja("inv_s", 0, x0 + 0.06, y0 + 0.05, y1 - 0.05, z0 + 0.05, z1 - 0.05, GALV)
caja("inversor", x0 + 0.05, x1, y0, y1, z0, z1, BLANCO, bisel=0.018)
caja("inv_b", x0 + 0.06, x1 - 0.02, y0 + 0.02, y1 - 0.02, z0 - 0.012, z0 + 0.01, GRIS)
caja("inv_m", x1, x1 + 0.004, yc - 0.13, yc + 0.13, z0 + 0.36, z0 + 0.53, NEGRO, bisel=0.002)
caja("inv_p", x1 + 0.004, x1 + 0.006, yc - 0.07, yc + 0.07, z0 + 0.41, z0 + 0.5,
     material("lcd", (0.05, 0.2, 0.28), 0.2))  # fmt: skip
for k in range(4):
    a = yc - 0.075 + k * 0.045
    caja("inv_l", x1 + 0.004, x1 + 0.007, a, a + 0.014, z0 + 0.38, z0 + 0.39, VERDE)
x0, x1, y0, y1, z0, z1 = mm(E["bateria"])
caja("bat_base", x0 + 0.02, x1 - 0.02, y0 + 0.02, y1 - 0.02, 0, 0.1, NEGRO)
for k in range(4):
    a = 0.1 + k * 0.22
    caja(f"bat{k}", x0, x1, y0, y1, a + 0.002, a + 0.218, BLANCO, bisel=0.012)
caja("bms", x0, x1, y0, y1, 0.982, z1, GRIS, bisel=0.012)
caja("bms_l", x1, x1 + 0.003, y0 + 0.08, y0 + 0.2, 1.032, 1.038, VERDE)
x0, x1, y0, y1, z0, z1 = mm(E["tablero"])
caja("tablero", 0, x1 - 0.02, y0, y1, z0, z1, RAL, bisel=0.006)
caja("tab_p", x1 - 0.018, x1, y0 + 0.004, y1 - 0.004, z0 + 0.004, z1 - 0.004, RAL, bisel=0.006)
zc = (z0 + z1) / 2
caja("tab_c", x1, x1 + 0.014, y1 - 0.05, y1 - 0.03, zc - 0.05, zc + 0.05, NEGRO, bisel=0.004)
yc, zc = (y0 + y1) / 2, z1 - 0.2
malla("riesgo", [(x1 + 0.002, yc - 0.06, zc - 0.05), (x1 + 0.002, yc + 0.06, zc - 0.05),
                 (x1 + 0.002, yc, zc + 0.054)], [(0, 1, 2)], [AMAR])  # fmt: skip
malla("rayo", [(x1 + 0.003, yc + 0.012, zc + 0.02), (x1 + 0.003, yc - 0.016, zc - 0.012),
               (x1 + 0.003, yc - 0.002, zc - 0.012), (x1 + 0.003, yc - 0.012, zc - 0.04),
               (x1 + 0.003, yc + 0.018, zc - 0.004), (x1 + 0.003, yc + 0.003, zc - 0.004)],
      [(0, 1, 2, 3, 4, 5)], [NEGRO])  # fmt: skip
R = {k: [mm(q) for q in v] for k, v in E["rutas"].items()}
dc = R["dc"]
tubo("dc", dc, 0.0165, NEGRO)
caja("canaleta", 0.06, dc[1][0], dc[1][1] - 0.06, dc[1][1] + 0.06, 0.002, 0.075, GALV, bisel=0.012)
q = dc[0]
caja("paso", q[0] - 0.05, q[0] + 0.05, q[1] - 0.05, q[1] + 0.05, q[2] - 0.09, q[2], RAL,
     bisel=0.005)  # fmt: skip
tubo("ac", R["ac"][:8], 0.03, GALV)
tubo("enlace", R["enlace"], 0.0245, NEGRO, 0.07, False)
tubo("bat_c", R["bat"], 0.016, NEGRO, 0.06, False)

# --- contexto: casas bajas, mucha arboleda y dos torres blancas (fotos)
suelo = bruma(con_ruido(material("suelo", (0.1, 0.12, 0.06), 1), (0.07, 0.1, 0.035),
                        (0.17, 0.15, 0.1), 0.05))  # fmt: skip
caja("suelo", -1500, 1500, -1500, 1500, Z_S - 1, Z_S, suelo)
HOJAS = bruma(con_ruido(material("copa", (0.05, 0.09, 0.03), 0.9), (0.025, 0.055, 0.015),
                        (0.085, 0.135, 0.045), 0.6))  # fmt: skip
COL = [(0.62, 0.6, 0.55), (0.45, 0.3, 0.2), (0.66, 0.64, 0.6), (0.5, 0.42, 0.33)]
CASAS = [bruma(material(f"c{i}", c, 0.9)) for i, c in enumerate(COL)]
TEJA = bruma(material("teja", (0.35, 0.13, 0.07), 0.9))
VENT = bruma(material("ventana", (0.08, 0.1, 0.12), 0.2))
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1)
copa = bpy.context.object
for v in copa.data.vertices:
    v.co *= 1 + 0.22 * math.sin(7 * v.co.x + 3) * math.sin(6 * v.co.y) + random.uniform(-0.05, 0.05)
copa.data.materials.append(HOJAS)
for pol in copa.data.polygons:
    pol.use_smooth = True
copa.location.z = -200
for _ in range(420):
    r, a = 32 + 560 * random.random() ** 1.4, random.uniform(0, 2 * math.pi)
    x, y, m = r * math.cos(a), r * math.sin(a), random.randrange(4)
    lx, ly, hz = random.uniform(8, 18), random.uniform(8, 16), random.uniform(3.5, 9)
    if random.random() < 0.06 and r > 200:
        lx, ly, hz = 18, 16, random.uniform(20, 38)
    caja("casa", x - lx / 2, x + lx / 2, y - ly / 2, y + ly / 2, Z_S, Z_S + hz, CASAS[m],
         TEJA if random.random() < 0.4 and hz < 10 else CASAS[m])  # fmt: skip
for _ in range(3200):
    r, a = 27 + 520 * random.random() ** 1.25, random.uniform(0, 2 * math.pi)
    o = bpy.data.objects.new("arbol", copa.data)
    s = random.uniform(2.2, 4.8)
    o.location = (r * math.cos(a), r * math.sin(a), Z_S + s * 1.2)
    o.scale, o.rotation_euler[2] = (s, s, s * 0.95), random.uniform(0, 6)
    esc.collection.objects.link(o)
for x, y in ((300, -95), (315, -140)):
    caja("torre", x, x + 22, y, y + 24, Z_S, Z_S + 62, CASAS[2])
    for k in range(19):
        caja("franja", x - 0.2, x + 22.2, y + 3, y + 21, Z_S + 3 + k * 3.1, Z_S + 4.6 + k * 3.1,
             VENT)  # fmt: skip

iluminar(118.0, 42.0)  # sol de la mañana: ilumina la pared de los equipos
renderizar()
