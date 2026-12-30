# sunny-cad — Herramienta de diseño 3D y planos para sistemas solares residenciales (proyecto Sunny)

## Objetivo
Cargar la información de una vivienda, generar un modelo 3D editable de la instalación
fotovoltaica con almacenamiento, modificarlo con instrucciones en lenguaje natural y producir
renders y planos PDF con el cajetín corporativo.

## Principio de diseño (no negociable)
- La fuente de verdad es `projects/<vivienda>/proyecto.json`. Nunca se edita a mano un plano, un IFC o un render.
- La IA propone y traduce instrucciones a operaciones sobre el JSON. Los cálculos y la geometría los hace código determinista.
- Todo cambio se aplica primero a una copia, se valida y se muestra la diferencia. Solo se aplica tras aprobación del usuario.
- Los planos son borradores técnicos. Los revisa y firma el ingeniero responsable.

## Estructura del repositorio
- `library/`    componentes (módulos, inversores, baterías, tableros, protecciones, estructuras), un JSON por equipo
- `projects/`   una carpeta por vivienda: insumos/, proyecto.json, salidas/
- `templates/`  cajetín, estilos gráficos, simbología, plantilla de proyecto
- `engine/`     lectura de planos, distribución, cálculo eléctrico, IFC, planos 2D, renders
- `app/`        interfaz web (chat + visor 3D + aprobación de cambios)
- `tests/`      pruebas, con casos calculados a mano

## Convenciones
- Unidades: milímetros para geometría, metros solo en la interfaz. Ángulos en grados. Potencia en W, energía en kWh.
- Ejes: X hacia el este, Y hacia el norte, Z hacia arriba. Origen en la esquina suroeste de la vivienda.
- Identificadores: `modulo-001`, `inversor-01`, `bateria-01`, `tablero-01`; minúsculas, sin tildes ni espacios.
- Idioma: documentación, notas de planos y mensajes al usuario en español. Código y nombres de campos en español sin tildes.
- Python 3.11+, tipado con type hints, pruebas con pytest, formato con ruff.

## Contexto técnico del proyecto Sunny
- Sistemas fotovoltaicos con almacenamiento (BESS) en viviendas en Colombia.
- Tipologías estándar: T1 bifásica (inversor híbrido bifásico, o monofásico conectado entre dos fases como el Huawei SUN2000-LC0) y T2 trifásica (inversor híbrido trifásico). El nivel de tensión de la batería lo define el inversor: los equipos del piloto (LUNA2000, DEYE GB-L) son de alta tensión.
- Arquitecturas: inversor en serie (toda la carga pasa por el inversor) e inversor en paralelo (la carga se alimenta de la red y el inversor entra en respaldo). En serie con punto único de falla exige BYPASS o ATS; en paralelo el ATS (o SmartGuard en Huawei) es indispensable.
- Bloques mínimos de toda instalación: generación FV, inversor híbrido, BESS con BMS, punto de conexión común (PCC) accesible, CT o medidor bidireccional en el PCC, tablero de cargas críticas (EPS) o respaldo total, monitoreo.
- Equipos de referencia del piloto: inversores Huawei SUN2000-10K-LC0, DEYE SUN-15K-SG01HP3-US-AM2 y Livoltek HP3-10KL2 / HP3-15KL2; baterías Huawei LUNA2000-7/14/21-S1, DEYE GB-L y Livoltek BHF; Huawei SmartGuard-63A-S0; módulo JA Solar JAM72D40-595/MB; medidor STAR DTSY23S de riel DIN dentro del tablero; plataforma FusionSolar. No se usa SmartLogger.
- Normativa de referencia: RETIE y NTC 2050. No inventar requisitos normativos: si falta un dato, preguntar.

## Reglas de trabajo para Claude
1. Antes de generar cualquier diseño, listar la información faltante y pedirla.
2. No inventar dimensiones ni datos eléctricos de equipos. Todo dato de componente debe venir de una ficha técnica citada en el campo `fuente`.
3. Cada paso termina con pruebas que pasan y una lista de decisiones que debe confirmar el usuario.
4. No guardar claves, contraseñas ni credenciales en el repositorio. La clave de API se lee de la variable de entorno `ANTHROPIC_API_KEY`.
5. Cambios pequeños y commits frecuentes con mensajes claros en español.
6. No pasar al siguiente paso hasta que el usuario lo apruebe.

## Plan por pasos
1. Entorno, estructura y contratos de datos
2. Biblioteca de componentes
3. Lectura de la vivienda (DXF, PDF, fotos)
4. Motor de distribución de módulos
5. Motor eléctrico
6. Modelo IFC, visor 3D y renders
7. Planos con cajetín y PDF
8. Edición por lenguaje natural con aprobación (`engine/edicion`, ver PROCESO.md §8)
9. Interfaz web
10. Piloto y validación

## Decisiones confirmadas por el usuario
- El proyecto vive en la carpeta `sunny-cad/` del repositorio HES-Promigas.
- Esquemas en `engine/esquemas/`; unidades en el nombre del campo (`_mm`, `_w`, `_deg`…).
- Dimensiones de equipos como en las fichas: ancho × alto × profundidad.
- Azimut desde el norte en sentido horario (180 = sur), indica hacia dónde cae el agua.
- El tipo de cubierta (plana / inclinada) lo indica el usuario en cada vivienda.
- Datos personales (cliente, ingeniero) solo en `projects/<vivienda>/privado/`, fuera de git.
- En `library/fichas/` se guardan solo fichas técnicas, no manuales.
- Cada batería solo se usa con inversores de su misma marca.
- DEYE GB-L con el SUN-15K: hasta 3 torres en paralelo de 4 módulos cada una.
- Se usa el SmartGuard-63A-S0 definitivo (la ficha disponible es la preliminar 04-202311).
- Livoltek BHF G2 (módulo 5,12 kWh): hasta 2 torres de 3 módulos en paralelo (≈ 30 kWh). Livoltek HP3 variante L2 (127/220 V).
- El medidor STAR DTSY23S es de medida directa (sin CT) y se usa tanto en viviendas bifásicas como trifásicas.

- Una vivienda nueva se lee desde fotos y una vista de Google Maps (no hay DWG/DXF). La IA propone el
  trazado en píxeles; el código lo convierte a mm con la escala; el usuario lo revisa sobre la imagen.
- Datos que no se ven quedan en null y en `informacion_faltante`; nunca se suponen.
- Coordenadas: 2 decimales en `proyecto.json`; las exactas, fotos y capturas solo en `privado/`.
- Los planos de "Casa de la Gerente" y "Reserva Pance Casa 2" son ejemplos del resultado esperado.

## Prácticas observadas en instalaciones reales (guía, no norma)
Tomadas de un layout de referencia (Revit, Cali, HP3-15KL2 + BHF 3 módulos) y fotos de obra.
- Módulos coplanares con la cubierta (al ras), sobre lámina metálica trapezoidal, entre pretiles.
- Separación entre módulos de 20 mm; se combinan filas horizontales y verticales según el espacio.
- Un string por campo de módulos (por ejemplo, S1.1 con 12 módulos y S1.2 con 10).
- Inversor, batería, tablero fotovoltaico y tablero con contactor van juntos en un muro exterior
  protegido, cerca del tablero existente. La batería va en el piso, junto al inversor.
- DC en coraza americana de 1" (cable FV 2×4 mm² + tierra); AC en tubo IMC; cajas de paso de
  10×10 cm IP66 y canaleta metálica con doble división hacia el tablero existente.
- Señalización de peligro y de doble fuente en el inversor y los tableros.
- Planos con el cajetín y el logo de Promigas (plano de referencia PRO-ELE-SPEC-DIS-001); códigos `PRO-<disciplina>-<proyecto>-<tipo>-<nnn>`.
- Terraza Riomar, torre Park View (`engine/planos/casas_riomar.py`, usuario 2026-12-29; reemplaza el diseño
  en serie de `proyecto.json`): on-grid sin cargas de respaldo (`unifilar_ongrid.py`): inversor en
  paralelo, puerto LOAD sin uso, tablero FV sin K1, un solo medidor DTSY23S (solar) y METER Livoltek en
  la frontera del cliente, aguas abajo del totalizador; acometida 6 AWG Cu, 17 m. HP3-15KL2, 15
  módulos (12 en la pérgola, 3 en la losa) y 2 módulos BHF (uno solo no llega a la tensión mínima del
  inversor). Pérgola según el plano estructural 1038 (7,95 × 4,34 m, 3,1° al sureste). Equipos en la
  cara noroeste del bloque de la escalera, a la intemperie, detrás del buitrón (1,7 m), que baja dos
  pisos al tablero existente. El plano estructural no dibuja ese bloque y la pérgola lo cruza ≈ 0,33 m:
  verificar en obra. Render: `casas_riomar --escena` y luego `engine/modelo3d/render_riomar.py` (bpy).
- Conjunto Natura (`engine/planos/casas_natura.py`, Barranquilla, usuario 2026-12-30; reemplaza la
  ubicación de equipos de `proyecto.json`, que quedaba frente a la puerta): DEYE 15 kW en serie con
  respaldo total (K1), 12 módulos (2 filas de 5 y 2 más al norte, junto a la claraboya; el usuario amplió
  de 8 a 12; 5° al sur, borde bajo a 0,30 m; strings 6 + 6, el S1.1.1 del lado del cuarto por la sombra)
  y una torre GB-L de 4. Marco local: x = 0 en la cara este del cuarto, y = 0 en su esquina sur. Equipos en los
  3,42 m medidos entre la esquina y la hoja de la puerta: batería, inversor y tablero FV. DC por
  canaleta de piso; AC sobre la puerta (2,65 m), por el brocal de la claraboya, 2 pisos y 3 m a la
  izquierda. Alto del cuarto, puerta, claraboya y contorno estimados de fotos. Los módulos
  pueden cruzar la línea amarilla del piso y ocupar parte del área "102D" (usuario 2026-12-30).
  Render: `casas_natura --escena` y `engine/modelo3d/render_natura.py`; las piezas comunes (materiales,
  tubos, luz, cámaras) están en `engine/modelo3d/blender_base.py`, que también usa Riomar.
- Diseñador en los planos: Santiago Osorio, sin número de tarjeta profesional (guardado en `privado/`).
- El proceso completo para viviendas nuevas está en `PROCESO.md` (y en el skill `.claude/skills/nueva-vivienda`).
- Piso de la terraza continuo; ductería siempre adosada a muros, losas o estructura, nunca en el aire.
- Unifilares por casa (`engine/planos/unifilar_casas.py`): esquema trifásico de la guía DEYE (tablero FV
  con transferencia K1, red aguas arriba del medidor 1, módem alimentado desde la salida de K1); Livoltek
  usa el mismo esquema que DEYE; Huawei bifásico según la guía SSFV_CASA_BIFASICA (SmartGuard,
  autotransformador, Smart Dongle) con dos medidores DTSY23S (usuario 2026-12-28): el 1 (red) antes
  de la protección de red del SmartGuard y el 2 (solar) a la salida del autotransformador.
- Torres Livoltek BHF: hasta 4 módulos en una torre; más de 4, dos torres de 3 + 3 o 3 + 2, con 1 BMS
  y 1 top cover. DEYE: un BMS por torre. Huawei: LUNA2000-7-E1 (bifásicas a 240 V).
- Strings de más de 10 módulos se dividen en dos (un string por MPPT); en Primavera, más de 9 (9 quedan en uno).
  Módulos rotulados 1.<MPPT>.1.<n> (string S1.<MPPT>.1), en serpentina de la cubierta baja a la alta.
- Caja con bornas entre inversor y baterías: Livoltek no la lleva; DEYE solo con dos torres. Con una sola
  torre no se requiere. METER del inversor (medidor en el barraje 1 con cable UTP al puerto METER):
  solo Livoltek; DEYE no lo lleva.
- Bifásicos Huawei: hoja 2 con el plano de comunicaciones (SmartGuard ↔ inversor ↔ torre 1 ↔ torre 2,
  según la guía SSFV_..._COMUNICACIÓN); solo cambia con una o dos torres. Autotransformador con toma
  central (N) hacia el tablero existente; sin línea separada de bypass del neutro.
  La llegada de la red al SmartGuard lleva el conductor de tierra (usuario 2026-12-23), 8 AWG Cu.
- Trifásicos: alimentador hasta el punto final del tablero de conexión en 6 AWG Cu, en todas las casas
  (usuario 2026-12-12: ya no se usa 8 AWG, tampoco en Doral 10 kW). La casa "11" del Excel es la I11.

- Revisión de forma antes de entregar: `python -m engine.planos.revision_forma` regenera los planos y
  unifilares de las casas y reporta textos sobrepuestos, textos que no caben en su recuadro y objetos
  fuera del marco o sobre el cajetín (debe dar 0). Los textos largos reducen la letra antes de
  recortarse; los rótulos de tramos buscan un lugar libre; las notas del cajetín se ajustan para caber.
- Planos de conjuntos (Primavera, Doral): módulos en filas rectas y continuas, alineadas entre filas
  cuando cabe; hoja 4 de detalles con la estructura lastrada en 3D, corte 1:20 y rutas DC/AC con
  tramos numerados, curvas y tabla. Longitudes y curvas de materiales salen de la ruta 3D.
- Estructura lastrada (detalle tipo): rieles a 542 mm de cada borde del módulo (1244 entre rieles),
  soporte trasero 412 mm, 10°; en una sola hilera el bloque trasero va bajo el borde alto (3665 mm
  solo entre filas). Bloques esquemáticos: dimensiones y peso según proveedor.
- Doral H28 (modo `CASAS_CUBIERTO` de `casas_doral.py`): sin patio en el 2° piso; techo liviano
  (≈ 2,8 m) y patio cubierto en el 1° piso. Equipos en el muro del patio (desde el patio: inversor
  sobre baterías a la izquierda/este, puerta al centro, tablero FV a la derecha/oeste); DC baja por la
  fachada y pasa el techo del patio por la esquina este; AC por el muro bajo el techo hasta un
  pasamuro sobre el inversor y canaleta con división hasta el P.C. (cocina, baja junto al primer
  mueble, a nivel de piso por el comedor y sube por el costado derecho del segundo mueble); hoja 5 con la vista interior.
- Doral I11 (modo `CASAS_DESCUBIERTO` de `casas_doral.py`, foto del usuario): equipos en el 1° piso
  en el muro ESTE de la casa (la pared que dobla a la izquierda vista desde el patio; `muro()` lleva el
  alzado a la planta). Visto desde afuera: inversor sobre las baterías a la izquierda (sur), ventana
  de la cocina al centro y tablero FV a la derecha (norte). DC por la losa junto al pretil este,
  baja por la fachada a la izquierda del inversor y entra por debajo; AC del tablero por debajo de la
  ventana, sube entre la ventana y los equipos y pasa sobre el inversor al pasamuro (2,45 m); enlace
  inversor ↔ tablero bajo la ventana. Dentro, canaleta bajo el techo por el muro de la cocina y del
  comedor (≈ 4,5 m) y baja al P.C.; hoja 5 con la vista interior. Medidas supuestas.
- Doral H27 (patio descubierto, `DESC_CASAS` de `casas_doral.py`, fotos del usuario): equipos en el
  muro del patio (cara norte) a los lados de una columna: inversor sobre las baterías a la
  izquierda y tablero FV a la derecha. DC baja por la columna y entra por debajo al inversor; enlace
  inversor ↔ tablero por debajo (0,65 m); AC del tablero sube al pasamuro, junto a la columna; dentro,
  canaleta bajo el techo por la cocina y el comedor (≈ 5,8 m) y baja al P.C.; hoja 5. Medidas supuestas.
- Doral H6 (`casas_doral_h6.py` + `modelo3d/render_doral.py`, usuario 2026-12-30): igual a la H27 y en
  la misma posición; DEYE 15 kW, 9 módulos (un string: 5 + 3 + 1, filas cada 2,3 m) y una torre GB-L
  de 4. Aires, caja y extractor reubicados (letras A, B, C, E); claraboya libre. Retorno del string en
  coraza por delante de los aires. Vistas 3D en render: `--escena` escribe la escena exterior y la
  interior; los renders van en `projects/doral-h6/salidas/`. Medidas de la H27, por verificar en obra.
  Notas de los planos (usuario): solo las que aportan al instalador; no citar otra casa ni el origen
  de los datos.
- Doral C32 (patio descubierto, `DESC_CASAS`, fotos y respuestas del usuario): 12 módulos en 3 filas
  cada 2,3 m (la 2ª sobre la claraboya; parte noroeste de la cubierta libre, sin reubicar aires ni
  caja). Equipos en la pared de la derecha girando la esquina del patio: cara norte de la parte
  oeste, al jardín (≈ 3,15 m; `tipo_muro() == "norte_oeste"`): inversor sobre las baterías DEYE
  (2 torres) a la izquierda, ventana del 1° piso al centro y tablero FV a la derecha; DC junto al
  pretil norte de la parte oeste, baja a la derecha del inversor y entra por debajo; enlace bajo la
  ventana; AC del tablero sube al pasamuro; canaleta interior hasta el P.C. como en la H27.
  Medidas supuestas.
- Alameda de Cañasgorda 21 (`engine/planos/casas_alameda.py`, usuario): medición en Maps
  (≈ 0,115 m/px). De sur a norte: agua 2 (6,9 m, teja a 15°, cae al sur), la división (losa que
  separa las aguas, 2,5 m; no lleva equipos) y el agua 1 (5,6 m, cae a la vía). La losa de equipos
  es una franja lateral de ≈ 1,9 m al oeste del agua 1, con dos niveles: el nivel 1 (equipos) junto
  a la división y el nivel 2, casi 2 m más abajo, hacia la vía sin llegar al fondo (en el 3D no se
  dibuja volumen después del nivel 2, usuario). El nivel 1 está al mismo nivel de la división, 1 m bajo
  la cumbre de las dos aguas, y la ventana va en el escalón, sobre el nivel 2 (usuario 2026-12-14).
  9 módulos verticales en una hilera sobre el agua 2. Equipos Huawei en la pared de la cumbre del
  agua 2 (cara que da a la división, ≈ 1 m de alto; usuario): baterías, inversor y SmartGuard lado
  a lado; no hay muro adicional sobre el nivel 1 (usuario). DC por el borde alto de la teja, baja
  por esa pared entre las baterías y el inversor y entra por debajo; AC del SmartGuard al piso, por
  la división y junto al muro del agua 1 hasta el escalón, baja al nivel 2, pase en la losa y por el
  interior y bajo el techo del 1° piso hasta la cara interior del muro oeste bajo el nivel 1, donde
  van el autotransformador y el P.C. (usuario, 2026-12-14). 3D desde
  el noroeste. Alturas, largos de los niveles y P.C. supuestos.
- Paraíso de la Morada 31 (`engine/planos/casas_morada.py`, usuario): casa de un piso con teja
  española (Maps: 62,78 m² → 16,6 × 3,78 m) a ≈ 15° que cae al norte, borde bajo a ≈ 3 m;
  lavandería baja al extremo este (3 × 3 m, techo plano a 2,6 m, supuestos). 5 módulos verticales en
  una hilera junto al borde alto, hacia el este. Equipos Huawei en el muro sur de la lavandería (al
  frente, piscina) junto a la casa; DC por la teja y baja por la esquina de la casa; AC sube a la
  corona del muro, dobla por la cara este sobre las ventanas hasta un pasamuro y entra al
  autotransformador junto al P.C. (interior). 3D desde el sureste.
- Poblado Villa Campestre 13 (`engine/planos/casas_poblado.py`, Puerto Colombia, usuario
  2026-12-15): no está en el Excel (fila del usuario: DEYE 15 kW trifásico, 8 módulos, 4 baterías,
  1 BMS; coordenadas aproximadas en `privado/insumos/poblado.json`). Cubierta de oeste a este (foto
  y Maps, área y perímetro): teja oeste y teja este de fibrocemento iguales (≈ 8,05 × 3,17 m, no
  reciben carga) y entre ellas el volumen del piso superior, con su losa ≈ 7,15 × 2,76 m alineada
  al norte y ≈ 1 m sobre la teja; al norte, la losa de los aires (≈ 2,4 m, supuesta). Carport de
  acero galvanizado horizontal a nivel de esa losa (usuario) sobre la teja este, ≈ 9,4 m de largo
  (sobresale ≈ 1,2 m sobre la losa de los aires, usuario): vigas C 150×50×3 P1–P6 apoyadas al oeste
  300 mm sobre el borde de la losa (platina P3) y al este en columnas de tubo 100×100×3 sobre la
  corona del muro de la fachada; P7 con dos columnas en la losa de los aires; amarre C 100×50×2,
  riostras en X en los vanos extremos, platina base y anclajes químicos ½"; módulos verticales en
  una fila (predimensionamiento: verificar con ingeniero estructural). Equipos en la fachada este (patio) como el plano de ejemplo Revit; DC 8 m, AC 20 m.
  Genera 5 hojas (hojas 4 y 5 de estructura) y el unifilar.
  Fotomontajes (`engine/planos/fotomontaje_poblado.py`, usuario: "que se vea como algo ya real"):
  carport y módulos sobre las fotos de dron del usuario (cenital y 4 oblicuas: frente, norte,
  suroeste y este), calibrados con la teja
  este; salen en `unifilares/privado/` (con la foto, fuera de git). No son planos.
- Quintas II de Villacampestre 77 (`engine/planos/casas_quintas.py`, Barranquilla, usuario
  2026-12-21; no está en el Excel: Livoltek 10 kW, 7 módulos, 3 baterías BHF, 1 BMS): casa 6 de la
  foto de dron (bloque de abajo a la izquierda, mitad derecha; frente abajo, hacia la vía). Contorno
  amarillo del usuario sobre la foto de dron escalado al perímetro de Maps (46,57 m): ≈ 7,9 × 13,9 m,
  ≈ 110 m², cubierta en losa (2 pisos, ≈ 5,6 m). El recuadro rojo es una parte más alta de la losa
  (usuario); también quedan sin módulos el tanque y un objeto oscuro de la foto. Marco: la foto con
  el fondo arriba (+y al fondo, azimut ≈ 137°; flecha del norte girada en las plantas). 7 módulos
  lastrados a 10° mirando al fondo, en filas 4 + 3 junto a la terraza. Equipos en la primera losa:
  la saliente del costado (terraza del 2° piso, ≈ 1,5 × 4 m): inversor y tablero FV en el muro
  lateral, batería BHF-S15 bajo la ventana de la fachada; DC por la losa y baja por el extremo del
  muro lateral; AC sube junto a la esquina, pasamuro sobre la ventana, techo del 2° piso, closet y
  baja al P.C. del 1° piso (usuario). Ventana, closet y alturas supuestos.
  Casa 78 (usuario, 2026-12-21): la vecina, en espejo respecto al medianero (`espejo` en
  `CASAS`: se calcula como la 77 y se dibujan reflejados plantas, 3D, alzado y corte; norte y
  azimuts iguales); Livoltek 15 kW, 9 módulos (filas 5 + 4 junto a la
  terraza) y 4 módulos BHF con 1 BMS (BHF-S20, torre de 1455 mm; la ventana va sobre ella). El
  módulo elige el menor número de filas seguidas cerca de la terraza (`--casa 77|78`).
- Condominio La Riverita 3 (`engine/planos/casas_riverita.py`, Cali, usuario 2026-12-23; no es
  Portón de la Rivera): Huawei 10 kW bifásico, 6 módulos, 2 baterías. Contorno de Maps (145,89 m²,
  51,01 m; todo el contorno es la casa 3) a ángulos rectos; teja a un agua que cae al fondo (331°,
  15° supuestos), alta en la calle. Módulos 3 + 3 junto al muro lateral, sin tocar el remate central.
  Equipos en ese muro (patio con gradas, foto): inversor sobre baterías y SmartGuard (se reubica la
  condensadora) y autotransformador en gabinete IP bajo los medidores. DC por la esquina con el
  volumen bajo; AC por pasamuro y canaleta bajo el techo al P.C. de la cocina. 3D desde la calle.
  Alturas, pendiente y posición del P.C. supuestas; coordenadas exactas en `privado/insumos`.
  Es la misma "Riberita 3" de las distancias de obra (DC 16 m, AC 6 m).
- Sin el Excel, los datos de cada casa (inversor, módulos, baterías, BMS) están en
  `simulaciones/pvsyst/plan_casas.csv` y las coordenadas a 2 decimales en `sitios_pvgis.csv`.
- Vistas 3D de los planos (usuario 2026-12-29, de ahora en adelante): son renders realistas (Blender), no
  isométricos de líneas, con cotas y rótulos encima, porque son más concretos para el constructor.
  `engine/planos/vista_render.py` pone el render y ubica las cotas con la misma cámara. Modelo a seguir:
  Riomar, hojas 3 (equipos y ruta), 5 (aérea) y 6 (vistas de obra con tabla de medidas). Las plantas,
  alzados y cortes a escala se mantienen en líneas.
- No poner fotos de referencia en los planos (usuario): solo usarlas para dibujar.
- Distancias lineales de obra de Cali (`engine/planos/distancias.py`, usuario): DC (módulos →
  inversor) y AC (tablero FV → punto de conexión) por casa. Reemplazan el trazado 3D en los textos de
  rutas y en materiales; las tablas de tramos muestran "TOTAL TRAZADO" y "LINEAL DE OBRA"; en los
  unifilares van en el string (Coraza 1" L=) y en el alimentador que se tiende hasta el punto de
  conexión (el de la vivienda desde K1; en Huawei, del autotransformador al tablero). El alimentador
  aguas arriba del medidor 1 es existente.
- Pance Campestre 16 (`engine/planos/casas_pance.py`): cubierta tipo sándwich, módulos coplanares
  sobre mini riel (2 por junta, a 542 mm de los bordes, sobre cresta); equipos en la fachada oeste
  sobre la terraza del 2° piso; la AC baja por un buitrón a través de la claraboya del piso de la terraza (frente al listón de
  madera) hasta el tablero del 1° piso.
- Portón de la Rivera 28 (`engine/planos/casas_porton.py`): teja española a 15°; cada agua tiene una
  teja desde el borde alto (muro de ladrillo) y una franja de losa gris de ≈ 1 m en la parte baja; muros
  blancos entre aguas. Módulos verticales solo sobre la teja, una hilera por agua (4 en el bloque
  sur, 3 en el medio) con puente DC sobre el muro blanco; riel completo con anclajes en L; equipos en
  la losa contra el muro de ladrillo; AC por el muro blanco y el cielo falso (≈ 5 m) a la cocina.
  Casa 25: misma tipología (usuario no la distinguió), 6 módulos (4 + 2), equipos Livoltek 10 kW.
  Casa 28 (cambio de equipos, correo del usuario 2026-12-18): 7 módulos JA 595, inversor Livoltek
  HP3-10KL2 y 2 módulos BHF (10,24 kWh), en lugar de DEYE 15 kW con 3 módulos. Sin fotos en los planos.
- Paraíso de Ciudad Jardín 2, casa 19 (`engine/planos/casas_paraiso.py`): cubierta de un piso (≈ 3,2 m;
  solo el patio tiene 2 pisos), losa al borde y teja casi horizontal con
  perfiles metálicos altos de muro a muro (≈ 1 m sobre la teja, casi a la corona) y riel encima; losa
  del borde a un nivel más bajo; 8 módulos verticales en una
  hilera en la franja oeste; muro divisorio de 1,3 m; equipos en el patio del 1° piso; AC entra a la casa
  hasta el tablero existente en el centro (cocina); la DC cruza
  el muro central por su corona, baja por su cara este a la losa, sigue el borde y baja por la esquina.
  Casa 20: misma cubierta (6 módulos); equipos en la cara este del muro central, sobre la teja de
  la franja este; DC baja de la corona al inversor; AC por la teja y entra por la cubierta al tablero.
- Prado Verde (`engine/planos/casas_pradoverde.py`): misma tipología de Primavera (reutiliza
  `casas_primavera` con su configuración de conjunto); Huawei bifásico: conexión en el SmartGuard-63A-S0
  y, a su salida, autotransformador Victron 120/240 V 50 A (460×214×110 mm, IP21: bajo techo o en gabinete).
  Casa 110 (manzana I): equipos sobre la losa del 1° piso contra el muro del volumen alto; DC baja
  por ese muro; AC cruza la ventana de la esquina; autotransformador y medidor al otro lado (interior)
  y baja al tablero de la cocina (modo `equipos: losa1`). Equipos según fichas (inversor sobre la
  batería, SmartGuard al lado); hoja 3 con el corte por la ventana hasta el P.C. (sin fotos).
  Casa 174 (manzana P, modo `equipos: fachada` de `casas_primavera`, fotos y respuestas del usuario
  2026-12-15): misma distribución de módulos; equipos en la cara lateral del muro de la bajante
  (muro delgado de ≈ 15 cm perpendicular a la fachada hacia el patio, mirando a la puerta;
  saliente de 2 m y 2,8 m de alto supuestos), vistos desde la puerta: SmartGuard (afuera), inversor sobre la batería y trafo
  (gabinete IP) junto a la fachada. DC baja por la fachada al otro lado del muro, cruza por su
  corona (2,9 m) y baja por la cara de los equipos entre el inversor y el SmartGuard, lejos del
  pasamuro (sin cruzarse con la AC), y entra por debajo; ejes: AC a 90 mm del muro, DC a 230 mm; canaleta
  inferior con división une los equipos; AC del trafo sube a 2,45 m y entra por un pasamuro en la
  fachada; adentro, canaleta metálica con división adosada al techo del comedor, frente a la
  columna, junto al muro de la escalera y baja al P.C., que está en ese muro mirando a la cocina;
  toda la AC en canaleta. Hoja 5: vista interior en perspectiva desde el comedor (patio a la
  izquierda, escalera de 9 pasos a la derecha subiendo hacia el fondo).
  Casa 137 (manzana N, modo `equipos: lateral`, fotos, croquis y marcas del usuario 2026-12-15):
  todo el patio bajo techo (guadua, ≈ 2,7 m). Equipos en el muro corto del patio junto a la cocina
  (perpendicular a la casa, ≈ 3,5 m; "pared equipos" del usuario); el muro largo, paralelo a la
  casa, es la "pared". Vistos desde el patio: inversor sobre las 2 baterías en la esquina con el
  muro largo (derecha) y SmartGuard hacia la casa. DC baja por la fachada, va sobre el techo del
  patio por el muro de equipos y baja en la esquina al inversor (por debajo); canaleta inferior une
  SmartGuard e inversor; AC en canaleta con división bajo el techo del patio hasta la fachada, baja
  al autotransformador (en la fachada, bajo techo, sin gabinete, antes de la puerta de la cocina) y
  entra por un pasamuro sobre esa puerta (2,3 m); P.C. como en la 174. 3D desde el noroeste local.
  Puerta de la cocina y posiciones supuestas.
  Demás casas de Prado Verde (usuario 2026-12-16: "toma el plano base"): plano base de la 110
  (`BASE` / `CONJUNTO_BASE` de `casas_pradoverde.py`), sin manzana ni posición en el mapa hasta
  tenerlas. En el plano base caben 7 módulos (lo limitan los aires de la cubierta baja); con más de
  7 (usuario: "mover el tanque") se usan las cubiertas de Primavera (`techo: dos_cubiertas`): tanque
  en la esquina de la cubierta alta y aires en su borde norte, y caben todos (13 en la 209).
  Si faltan los insumos privados (mapa del conjunto, json de coordenadas), la hoja 1 deja el
  recuadro del mapa con aviso y usa las coordenadas de la casa.
- Primavera: todas las casas con la tipología casa 60, techo en dos cubiertas (usuario): una fila de hasta
  9 módulos verticales/portrait en la cubierta baja (fondo 2,9 m) y una fila de hasta 7 en la alta; el
  tanque en una esquina de la alta y los aires en su borde norte (posiciones supuestas), sin reubicar
  nada; ambas filas pegadas al lado del balcón (equipos), lo más cerca del inversor. Todas quedan
  con los módulos previstos (81 = 16, 31 = 13). "d381" del Excel es la casa 381.
- Primavera, casas del centro (plano tipo, equipos en el balcón): inversor y baterías en el muro del
  fondo del balcón (el de la casa, donde baja la DC), tablero FV en el muro lateral hacia el volumen
  alto. DC baja por la esquina del balcón (muro del fondo) y llega por encima al inversor; AC por los
  muros a 2,35 m sobre el piso del balcón, por encima de los equipos (el inversor sube a una caja de
  paso), hasta la fachada, baja, pase en la cubierta del patio, pasamuro y por el interior (bajo el
  techo) hasta el tablero P.C. en la cocina, en el centro de la casa (supuesto). Detalle 2 de la
  hoja 3: alzado ESC 1:40 del muro del fondo y del lateral desplegado, con las cotas del 3D.
  Posiciones calculadas desde el balcón de cada casa (con o sin espejo); 3D desde el noreste (con
  espejo) o el noroeste (sin espejo).
- Primavera 31 (modo `equipos: callejon`): callejón cubierto a lo largo del costado sur de la casa
  (fuera del lote del plano tipo; ancho supuesto 2,5 m); el patio sigue siendo el patio. Equipos a
  mitad del callejón en el muro sur (1° piso): baterías con el inversor encima a la izquierda (oeste),
  tablero FV y pasamuro a la derecha. DC por la cubierta junto al borde sur hasta la esquina sureste,
  baja por esa esquina sin perforar la cubierta (teja) del callejón y la dobla bajo ella hasta el
  inversor; AC en IMC hasta el pasamuro a la cocina, bajo el techo hasta la columna, segundo
  pasamuro y baja al P.C.; hoja 5 con la vista interior de la cocina.
- Primavera 423 (modo `equipos: patio1`, usuario): mismo modelo de la 31 (callejón cubierto al
  costado sur). Patio descubierto; equipos en el muro del frente del patio, el que forma la L con la
  casa, desde la esquina: inversor, tablero FV y baterías. DC por el borde de la cubierta hacia el
  patio hasta antes del balcón, baja por el muro de la casa, llega a la esquina de la L y sigue por el
  muro del frente al inversor; AC por el muro del frente a la esquina y por el muro de la casa a un
  pasamuro a la cocina, por el cielo falso hasta la columna y baja al P.C.; hoja 5 con la
  vista interior (como la 31).
- Torres de baterías en los dibujos (alzados y 3D): una caja por torre con sus módulos. Livoltek BHF:
  hasta 4 en una torre, más de 4 en 3 + 2 o 3 + 3. DEYE GB-L: hasta 4 por torre y torres iguales
  (3 + 3, 4 + 4); torre de 540 mm de ancho y 220 mm por módulo (ficha) + BMS esquemático.
