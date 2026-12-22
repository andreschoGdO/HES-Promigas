# Thermo King: refrigeración off-grid

**Estado:** prefactibilidad. Datos en [`proyecto.json`](proyecto.json).

## Hay dos casos distintos

| | A. Cold storage (MAGNUM PLUS) | B. Vehículo eléctrico (EV-200 a EV-600) |
|---|---|---|
| Alimentación | 460 V AC, trifásica, 60 Hz | DC, entre 210 y 750 V según el modelo |
| Consumo | 3,7–11,55 kW | 1,48–3,33 kW (unidad por confirmar) |
| Baterías de la biblioteca | Sí aplican | **No aplican**: pesan más de 2 t y entregan AC |
| Camino | Paneles + BESS + respaldo en sitio | Batería propia del vehículo o una batería DC a bordo |

## Caso A: primera estimación para un equipo

Funcionamiento **continuo a plena carga**, o sea el techo de consumo. El consumo real suele ser menor porque el compresor cicla.

| | Refrigeración (retorno 1,7 °C) | Congelación (retorno −17,8 °C) |
|---|---|---|
| Potencia | 11,03 kW | 7,57 kW |
| Energía | 265 kWh/día | 182 kWh/día |
| Autonomía con 1 gabinete Livoltek (223 kWh útiles) | 20 h | 29 h |
| Autonomía con 1 gabinete Sungrow (219 kWh útiles) | 20 h | 29 h |
| Paneles necesarios | 78 kWp (106 de 745 W) | 54 kWp (73 de 745 W) |

Supuestos **por confirmar**: 4,5 horas sol pico, rendimiento 0,75, descarga al 90 % y eficiencia de descarga √0,90, batería nueva y sin contar el consumo propio del gabinete.

**Lecturas:**

1. **Manda la energía, no la potencia.** Un gabinete entrega 100–125 kW y el equipo pide unos 11. Conviene agrupar varios reefers por gabinete o buscar una batería más pequeña en potencia.
2. **Los paneles no caben sobre la carga.** 106 módulos ocupan unos 330 m². Hace falta cubierta, carport o terreno.
3. **La tensión favorece a Livoltek "U".** Su salida de 277/480 V queda dentro del nivel de la carga de 460 V. Sungrow y Huawei entregan 400 V y necesitan transformador. Confirmar con Thermo King la tolerancia a 480 V.
4. **Falta un equipo:** el inversor FV, porque estos gabinetes no reciben paneles directamente.
5. **Sin red ni planta de respaldo**, varios días nublados dejan la carga sin frío.

## Riesgo si el sistema se traslada

Son gabinetes estacionarios, anclados a una base. El manual de Livoltek pide evitar sitios con vibración fuerte. Antes de montarlos en un remolque o moverlos entre sitios se necesita **aprobación escrita del fabricante** que mantenga la garantía.

## Preguntas para avanzar

Están en `informacion_faltante`. Las tres primeras definen la arquitectura: caso de uso, sitio y número de equipos.
