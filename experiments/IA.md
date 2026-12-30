# Nuevo modelo de previsión (S7 + amplitud + árboles)

Fecha de validación: 2026-12-30 · datos hasta el último día disponible · validación caminante de 730 días (solo datos pasados) en la serie nacional.

## Qué cambia

- **75 variables (S7)** frente a 50 (S6): se añaden 25 variables de contexto profundo y **7 de amplitud** de las ~11.000 gasolineras (`data/breadth.json`): cuántas suben, bajan o cambian, su proporción y su variación reciente, por España, comunidad y provincia.
- **Mezcla de modelos**: ridge/Huber sobre el cambio, deriva de 4 semanas y **árboles LightGBM** (160 árboles pequeños, semilla fija) donde la validación lo mejora.
- **Prensa**: 90 búsquedas de Google News y 35 medios abiertos (555 medios distintos en la última descarga), bloqueo de titulares extranjeros, tono, impulso y agenda con fecha; archivo diario en `data/news_history.json`.
- **Caché de validación** (`data/eval_cache.sqlite`): cada compilación de 15 minutos reajusta el modelo final con los datos nuevos sin repetir la caminata completa.

## Resultados por carburante y plazo

| Carburante | Plazo | Antes MAE (€/L) | Después MAE (€/L) | Cambio MAE | Antes dir. | Después dir. | Cobertura 90 % | Modelo |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| g95e5 | 1 d | 0.0023 | 0.0023 | se mantiene | 68.5 % | 68.5 % | 89.9 % | S2 (anterior) |
| g95e5 | 2 d | 0.0043 | 0.0042 | +2.3 % | 78.1 % | 78.2 % | 89.9 % | S7 + GBM |
| g95e5 | 3 d | 0.0065 | 0.0064 | +1.5 % | 80.0 % | 80.1 % | 89.6 % | S7 + GBM |
| g95e5 | 7 d | 0.0161 | 0.0157 | +2.5 % | 76.8 % | 77.4 % | 90.7 % | S7 + GBM |
| g95e5 | 14 d | 0.0333 | 0.0307 | +7.8 % | 66.3 % | 71.6 % | 89.7 % | S7 + GBM |
| gasoleo-a | 1 d | 0.0028 | 0.0027 | +3.6 % | 72.1 % | 71.9 % | 89.2 % | S7 + GBM |
| gasoleo-a | 2 d | 0.0054 | 0.0051 | +5.6 % | 81.0 % | 81.0 % | 90.0 % | S7 + GBM |
| gasoleo-a | 3 d | 0.0079 | 0.0075 | +5.1 % | 82.9 % | 82.7 % | 89.7 % | S7 + GBM |
| gasoleo-a | 7 d | 0.0184 | 0.0175 | +4.9 % | 76.8 % | 79.7 % | 90.1 % | S7 + GBM |
| gasoleo-a | 14 d | 0.0368 | 0.0356 | +3.3 % | 71.5 % | 72.2 % | 89.0 % | S7 + GBM |
| g98e5 | 1 d | 0.0030 | 0.0030 | se mantiene | 63.8 % | 63.8 % | 89.3 % | S3 (anterior) |
| g98e5 | 2 d | 0.0049 | 0.0048 | +2.0 % | 73.7 % | 73.8 % | 88.9 % | S7 + ridge |
| g98e5 | 3 d | 0.0071 | 0.0069 | +2.8 % | 75.2 % | 75.5 % | 90.0 % | S7 + ridge |
| g98e5 | 7 d | 0.0161 | 0.0160 | +0.6 % | 73.4 % | 73.7 % | 90.0 % | S7 + ridge |
| g98e5 | 14 d | 0.0323 | 0.0305 | +5.6 % | 63.6 % | 67.7 % | 90.0 % | S7 + GBM |
| gasoleo-premium | 1 d | 0.0031 | 0.0030 | +3.2 % | 69.2 % | 69.6 % | 89.9 % | S7 + GBM |
| gasoleo-premium | 2 d | 0.0057 | 0.0054 | +5.3 % | 78.5 % | 78.2 % | 90.1 % | S7 + GBM |
| gasoleo-premium | 3 d | 0.0081 | 0.0077 | +4.9 % | 82.7 % | 82.1 % | 90.0 % | S7 + GBM |
| gasoleo-premium | 7 d | 0.0185 | 0.0176 | +4.9 % | 76.8 % | 81.2 % | 89.7 % | S7 + GBM |
| gasoleo-premium | 14 d | 0.0364 | 0.0353 | +3.0 % | 68.8 % | 73.4 % | 90.5 % | S7 + ridge |

## Resumen

- **18 de 20** combinaciones mejoran el error medio (MAE).
- Reducción media del MAE en las que cambian: **3.83 %** (mediana 3.42 %).
- Mejora media de acierto de dirección: **+1.26 puntos** porcentuales.
- Mejores casos: gasolina 95 a 14 días **−7,8 % de MAE y +5,3 puntos de dirección**; gasolina 98 a 14 días **−5,6 % y +4,1 puntos**; gasóleo A a 7 días **−4,9 % y +2,9 puntos**; diésel premium a 7 días **−4,9 % y +4,4 puntos**.
- Se mantienen dos casos de 1 día (gasolina 95 con S2 y gasolina 98 con S3) porque el modelo nuevo no mejoraba su dirección.

## Límites honestos

- El error medio va de ~0,23 céntimos/litro a 1 día a ~3 céntimos/litro a 14 días. **Ningún modelo puede garantizar cero errores**: el precio depende de decisiones de las petroleras, impuestos y noticias no previstas.
- El acierto de dirección va del 64 % al 83 % según plazo y carburante; cuando la banda es pequeña la web dice «se queda igual».
- La validación mostrada es nacional; cada zona tiene su propia validación caminante guardada en la caché, pero no se ha validado una por una en este informe.
- El archivo de prensa tiene 17 días: no alcanza para demostrar estadísticamente que el ajuste de prensa mejore el MAE. Por eso el ajuste es prudente, con tope por plazo y visible en cada previsión.
- Yahoo Finance devuelve «Too Many Requests» desde esta máquina; el respaldo FRED funciona. GDELT está limitado por peticiones y no se usa.

