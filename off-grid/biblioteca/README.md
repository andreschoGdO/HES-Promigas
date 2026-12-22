# Biblioteca de equipos off-grid

Un JSON por equipo y su ficha en `fichas/<fabricante>/`. Todo dato sale de la ficha citada en `fuente`; lo que no aparece queda en `informacion_faltante`. Consulta: 2026-12-22.

## Baterías (gabinetes con PCS integrado)

| | Livoltek BES-P125X261**U** | Livoltek BES-P125X261**E** | Sungrow ST255CS-2H-LM | Huawei LUNA2000-241-2S1 |
|---|---|---|---|---|
| Energía nominal | 261,2 kWh | 261,2 kWh | 257 kWh | 241 kWh |
| Potencia AC nominal | 125 kW | 125 kW | 99,9 kW | 108 kW |
| Tensión AC | **277/480 V** | 220/380, 230/400 V | 400 V | 380/400/415 V |
| Off-grid en ficha | Sí | Sí | Sí | Sí* |
| Paralelo off-grid | 10 | 10 | 20 | pendiente |
| Sobrecarga off-grid 1 min / 10 s | 172,5 / 180 kW | 143,8 / 151,6 kW | no indicada | pendiente |
| Medidas (an × al × prof) | 1000×2195×1350 mm | igual | 1150×2450×1610 mm | 1150×2100×1800 mm |
| Peso | 2350 kg | 2350 kg | ≤ 2900 kg | < 2800 kg |
| Sin reducción hasta | 40 °C | 40 °C | 45 °C | 50 °C |
| Protección | IP55, C3/C5 | IP55, C3/C5 | IP55, C5 | IP55 |

\* La ficha da la distorsión de tensión off-grid. La compatibilidad con el SUN2000-100KTL-M2 viene del manual Microgrid de Huawei, leído solo en resultados de búsqueda: confirmar.

- Ninguna ficha de baterías muestra entrada FV en DC: los paneles necesitan un **inversor FV aparte**, acoplado en AC.
- Controlador de microrred de Livoltek (FV + BESS + planta): HXEM 100, ficha en `fichas/livoltek/`.

## Inversores FV

| id | Potencia AC | Tensión AC | MPPT × entradas | I máx. / Isc por MPPT | Rango MPPT | Vdc máx. |
|---|---|---|---|---|---|---|
| `huawei-sun2000-100ktl-m2` | 100 kW | 400 V | 10 × 2 | 30 / 40 A | 200–1000 V | 1100 V |

Con módulos de unos 17 A va **un string por MPPT**: dos superan los 30 A. `dimensionar.py` lo comprueba.

## Módulos FV

Cada JSON corresponde a una potencia de la ficha; las demás están en el PDF.

| id | Wp | η % | Voc V | Isc A | Vmp V | Imp A | γ Pmax %/°C | Medidas mm | kg | kg/m² | Bifac. % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `jinko-jkm545m-72hl4-bdvp` | 545 | 21.13 | 49.92 | 13.95 | 41.32 | 13.19 | -0.35 | 2274×1134×30 | 34.3 | 13.3 | 70 |
| `jinko-jkm600n-72hl4-bdv` | 600 | 23.23 | 53.3 | 14.19 | 44.45 | 13.5 | -0.29 | 2278×1134×30 | 31 | 12.0 | 80 |
| `jinko-jkm650n-78hl4-bdv` | 650 | 23.25 | 57.6 | 14.1 | 48.33 | 13.45 | -0.29 | 2465×1134×30 | 34 | 12.2 | 80 |
| `jinko-jkm665n-66ql6-bdv` | 665 | 24.62 | 50.55 | 16.24 | 42.85 | 15.52 | -0.26 | 2382×1134×30 | 32.5 | 12.0 | 85 |
| `jinko-jkm725n-66hl5-bdv` | 725 | 23.34 | 49.2 | 18.74 | 41.0 | 17.69 | -0.29 | 2384×1303×33 | 37.5 | 12.1 | 80 |
| `longi-lr5-72hth-575m` | 575 | 22.3 | 52.06 | 14.14 | 43.91 | 13.1 | -0.29 | 2278×1134×35 | 27.5 | 10.6 | — |
| `longi-lr7-72hvd-665m` | 665 | 24.6 | 54.52 | 15.35 | 45.17 | 14.72 | -0.26 | 2382×1134×30 | 33.5 | 12.4 | 70 |
| `longi-lr8-66hyd-670m` | 670 | 24.8 | 50.12 | 16.86 | 41.38 | 16.19 | -0.26 | 2382×1134×30 | 33.5 | 12.4 | 75 |
| `trina-tsm-665deg21c-20` | 665 | 21.4 | 46.1 | 18.5 | 38.3 | 17.39 | -0.34 | 2384×1303×33 | 38.3 | 12.3 | 70 |
| `trina-tsm-720neg21c-20` | 720 | 23.2 | 49.4 | 18.49 | 41.3 | 17.44 | -0.29 | 2384×1303×33 | 38.3 | 12.3 | 80 |
| `trina-tsm-745neg21c-20q` | 745 | 24.0 | 50.3 | 18.58 | 42.3 | 17.62 | -0.26 | 2384×1303×33 | 37.0 | 11.9 | 85 |

- `jinko-jkm665n-66ql6-bdv`: la ficha y el `.PAN` no coinciden (Vmp 42,85 V contra 41,92 V). Confirmar con Jinko antes de simular.
- `trina-tsm-745neg21c-20q`: 37,0 kg en la ficha y 38,3 kg en el `.PAN`.
- Archivos PVsyst en `pvsyst/`.

## Agregar un equipo

Copiar un JSON del mismo tipo, llenarlo desde la ficha, guardar el PDF y correr `python off-grid/validar.py`.
