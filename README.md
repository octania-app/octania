# OctanIA

Previsión del precio medio de la gasolina y el diésel en España a **1, 2, 3, 7 y 14 días**.
Gratis, sin registro, sin claves de API y sin base de datos externa.

La versión publicada en GitHub Pages es **pública y gratuita**:
https://octania-app.github.io/octania/ . Solo se entra por esa dirección: no hay
clave ni enlace privado. Ver «Publicar gratis (sitio estático en GitHub
Pages)» más abajo.

> **Estimación, no una seguridad del 100 %.** Todas las cifras son una previsión con
> margen de error. No es asesoramiento financiero y no garantiza el precio de ninguna
> gasolinera.

- Interfaz web con identidad propia («aguja y chispa»): **tema de día y de noche**, tarjetas grandes, números protagonistas, tipografía editorial serena (Instrument Serif, Instrument Sans y DM Mono, autoalojadas con licencia OFL), cinta de mercado, estado de frescura de los datos y ficha por gasolinera en `http://127.0.0.1:8077`
- **Marca OctanIA**: emblema de una «O» con aguja de medidor y chispa, logotipo completo en `app/static/logo-octania.svg` y juego de iconos (SVG y PNG 192, 512, maskable y Apple)
- **App instalable (PWA)** con manifiesto, iconos y service worker: se puede añadir a la pantalla de inicio y abrir sin conexión con la última previsión guardada
- **Mapa de gasolineras** (Leaflet y OpenStreetMap, sin claves y copiado dentro de la app): puntos de la zona coloreados de verde (más barata) a rojo (más cara); al tocar uno se ve su precio, su precio esperado y sus probabilidades, y se abre su ficha. La ficha incluye un mapa de la estación con sus competidoras cercanas y un botón «Cómo llegar» (Google Maps)
- **Gasolineras cerca de mí**: con la ubicación del navegador (geolocalización) ordena las 25 más cercanas por distancia, con su rumbo, precio de hoy, precio esperado y probabilidades, y las marca en el mapa junto a tu posición. La geolocalización exige HTTPS o `localhost`
- **Enlaces directos** a cada vista (combustible, zona, plazo y ficha de gasolinera) y botón para compartir la ficha o abrirla en OpenStreetMap
- **Actualización automática** en segundo plano cada 15 minutos mientras el servidor está encendido: prensa y mercado siempre; precios oficiales cuando tienen más de 30 minutos; serie histórica y crudo cada 6 horas; histórico de gasolineras y resolución de predicciones. El botón «Actualizar datos» fuerza la descarga completa. El intervalo se cambia con `OCTANIA_AUTO_MINUTES`
- **Aprendizaje en vivo**: cada predicción guardada se compara con el precio real cuando llega su fecha (nunca el mismo día de crearla) y se muestra su error y su acierto a ±2 céntimos. La versión estática guarda la previsión nacional de cada día en `data/octania.sqlite` y la comprueba en la primera compilación en que el precio oficial ya ha salido; con esas predicciones comprobadas se ajusta el peso de la prensa
- **Modelo de gasolineras con LightGBM**: 162 variables por estación, 366 días de histórico (un año), ancla en la previsión de la zona **ya con prensa y agenda** (si la gasolina sube 6 céntimos por impuestos, las gasolineras lo reflejan) y probabilidades de **baja / igual / sube** para cada gasolinera y plazo; la ficha enseña los tres casos posibles con su precio (si baja, si se queda igual y si sube)
- **Radiografía de la zona**: gasolinera más barata, más cara, diferencia en un depósito de 50 L y mayor bajada prevista
- Filtro de gasolineras abiertas 24 h y orden por precio previsto, mayor bajada esperada o mayor probabilidad de baja/sube
- API JSON propia
- Datos oficiales del Ministerio (MITECO) + Brent y EUR/USD en vivo de Yahoo Finance (FRED de respaldo) + noticias
- La web se refresca sola: mercado cada minuto, prensa cada diez minutos y previsión cuando cambia la señal
- Laboratorio que prueba 600 configuraciones y deja la mejor por combustible y plazo
- Mezcla de cuatro modelos (cambio, nivel, robusto y "reciente") más la deriva
- Se reentrena en cada actualización y aprende de sus propios aciertos
- Pruebas automáticas (`python -m unittest discover -s tests -t .`) y auditoría forense (`python -m scripts.audit`)
- Listón de dirección: no da "sube" o "baja" si el cambio previsto no supera el
  corte que, medido en días que no vio, acierta el 84 %. Consigue el 84-88 % a 2 y
  3 días; a 14 días se queda en el 70 % y la web lo dice

## Arrancar

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.server:app --host 127.0.0.1 --port 8077
```

Abre `http://127.0.0.1:8077`. La primera carga descarga unos 25 MB de datos
(histórico de 19 años) y tarda entre 10 y 40 segundos.

## Actualizar a mano o con el Programador de tareas

```bash
python scripts/update.py
```

En Windows, Programa de tareas → Crear tarea básica → Diario → Iniciar un programa
→ `python` → argumentos: `scripts\update.py` → Iniciar en: la carpeta del proyecto.

## Probar el modelo

```bash
python -m experiments.lab                    # 600 configuraciones en ~10 min
python -m unittest discover -s tests -t .     # pruebas unittest
```

El laboratorio elige la mejor configuración para cada combustible y plazo, la
guarda en `data/model_config.json` y escribe el informe en `experiments/RESULTS.md`.
La app lee ese fichero: no hay que reiniciar nada.

## API

| Ruta | Devuelve |
| --- | --- |
| `GET /api/forecast?fuel=g95e5&scope=nacional` | Previsión completa, serie de 120 días, métricas, noticias |
| `GET /api/forecast?fuel=g95e5&scope=ccaa&ccaa=cataluna` | Lo mismo para una comunidad autónoma |
| `GET /api/forecast?fuel=gasoleo-a&scope=provincia&provincia=madrid` | Lo mismo para una provincia |
| `GET /api/stations?fuel=g95e5&scope=ccaa&ccaa=galicia&horizon=14` | Cada gasolinera de la zona: precio de hoy, precio previsto y probabilidades `prob_down`, `prob_stay`, `prob_up` |
| `GET /api/station/{ideess}?fuel=g95e5&horizon=14` | Ficha de una gasolinera: previsión, banda, confianza, probabilidades, motivos, histórico y competidoras (con mapa de la estación y sus vecinas) |
| `GET /api/nearby?lat=40.4168&lng=-3.7038&fuel=g95e5&horizon=1&limit=25` | Gasolineras más cercanas a un punto (máximo 60, hasta 200 km): distancia, rumbo, precio de hoy, precio esperado y probabilidades |
| `GET /api/regions?fuel=g95e5` | Precio medio de hoy y número de gasolineras de las 19 comunidades |
| `GET /api/accuracy` | Acierto real de las predicciones ya comprobadas (`hit1`, `hit2`, `mae`, `direction_acc`) |
| `GET /api/status` | Frescura de precios, prensa, mercado, modelo, histórico y próxima actualización automática |
| `GET /api/news` | Titulares y señal de noticias (`?force=1` vuelve a descargar y reacciona si cambia) |
| `GET /api/live` | Mercado en vivo (Brent, euro-dólar, coste del crudo), prensa reciente y señal |
| `GET /api/market` | Brent y euro-dólar ahora mismo (Yahoo Finance, con FRED de respaldo) |
| `POST /api/refresh` | Fuerza descarga, recálculo y guardado |
| `GET /api/health` | Estado |
| `GET /api/docs` | Documentación automática |
| `GET /manifest.webmanifest` | Manifiesto de la app instalable |
| `GET /sw.js` | Service worker (interfaz sin conexión; la API siempre va a la red) |

Combustibles: `g95e5`, `gasoleo-a`, `g98e5`, `gasoleo-premium`.
Ámbitos: `nacional`, `ccaa` (las 19 comunidades) y `provincia` (las 52 provincias).

## Comunidades y gasolineras

Cada comunidad autónoma tiene su propia serie de precios y su propio modelo, con
la misma validación caminante que el nacional. La lista de comunidades está en
`app/config.py` (`CCAA`), con el código que usa el Ministerio.

La tabla de gasolineras sale del volcado oficial del Ministerio
(`EstacionesTerrestres`), que trae todas las estaciones con su precio en vigor.
La app guarda ese volcado y muestra, por cada estación, el precio de hoy y su
propio precio previsto.

### Una previsión por gasolinera (LightGBM, 366 días)

Cada estación tiene su propio **precio esperado** (media ponderada por sus
probabilidades de baja/igual/sube y el tamaño medio real de cada cambio), su
**precio más probable** (la opción con más probabilidad, usado para medir el
acierto exacto) y sus probabilidades. El modelo usa 162 variables calculadas solo
con datos conocidos hasta ese día: hueco con su provincia, comunidad, España, sus
vecinas (< 5 km), low-cost cercanas y su marca; cambios propios y de su zona a 1,
2, 3, 4, 5, 7, 10, 14, 21, 28 y 60 días; días sin cambiar el precio, días desde
la última subida y desde la última bajada; frecuencia, tamaño y dirección de sus
cambios; volatilidad, recorrido y posición en su recorrido de 60 días; proporción
de subidas; margen frente al crudo y su cambio; Brent y euro-dólar a varios
plazos y su volatilidad; calendario, fin de mes, verano, Navidad y festivos;
posición de su precio en su provincia, comunidad y España; cambios de su marca; y
una previsión nacional como ancla con su pendiente. La ficha muestra además los
tres casos posibles (si baja, si se queda igual, si sube) con su probabilidad y su
precio, usando el tamaño medio real de las bajadas y subidas de los 366 días.

Entrenado con 366 volcados diarios del Ministerio (2025-12-16 a 2026-12-16,
11.633 estaciones). Se excluyen los orígenes cuyo objetivo cruza un salto fiscal
imprevisto (> 6 céntimos en un día en la media nacional). La previsión es
ancla nacional + corrección propia de la estación; el clasificador de 3 clases
da las probabilidades de baja / igual / sube, ajustadas con el ancla.

Validación caminante en 3 bloques de 30 días (últimos 90 días), con hueco igual
al plazo: ninguna fila de entrenamiento tiene su objetivo en el tramo de prueba.
La banda del 90 % se mide dejando un pliegue fuera. Resultados completos por
plazo en `experiments/GBM.md` y en `data/gbm_metrics.json`. A 1 día: 68,5 % de
precio exacto (suponer que no cambia ya acierta el 69,3 %), 93,2 % a ±2 céntimos,
73,3 % en baja/igual/sube y 92,6 % de acierto cuando la confianza es alta (38,3 %
de los casos). En gasolina el error medio mejora un 6,2 % a 3 días, un 21,5 % a 7
días y un 26,6 % a 14 días frente a suponer que no cambia; en diésel las mejoras
son del 11,3 % y el 9,2 % a 7 y 14 días (a 1-3 días el error es igual o algo peor
que suponer que no cambia). El precio exacto baja con el plazo y la web muestra el
número real de cada plazo. No se infla ninguna cifra.

La versión 2 (162 variables) se comparó con la versión 1 (84 variables) en la
misma prueba: a 1 día el exacto apenas cambia en gasolina (68,4 % → 68,5 %) y baja
en diésel (65,9 % → 64,1 %); a 2 días baja en gasolina (40,0 % → 38,2 %) y sube en
diésel (32,3 % → 39,4 %); a 3 días sube en ambos (19,1 % → 22,4 % y 23,5 % →
25,0 %); a 7 y 14 días el exacto sigue muy bajo (2,5 %, 1,0 %, 7,4 % y 2,1 %).
La banda del 90 % cubre ahora entre el 89,7 % y el 91,1 % (antes 84,8 %-90,6 %).
Más variables no rompen el techo: el acierto exacto a 1 día sigue por debajo de
suponer que no cambia. El cambio que sí se nota en la web es que la ficha enseña
los tres casos (baja, igual, sube) con su probabilidad y su precio.

```bash
python -m scripts.backfill_history  # descarga los volcados diarios que falten
python -m scripts.build_station_cache  # caché compacta de 366 días
python -m app.zone_anchor            # ancla nacional walk-forward
python -m scripts.gbm_lab --quick    # prueba rápida de un plazo
python -m scripts.gbm_lab --save     # entrena los 10 modelos (2 carburantes × 5 plazos)
python -m scripts.station_lab        # modelo anterior ridge (respaldo)
python -m scripts.audit              # auditoría por comunidad, marca, día y volatilidad
python -m scripts.make_icons         # regenera los iconos PNG de la app instalable
pip install fonttools brotli         # solo para regenerar el logotipo
python -m scripts.make_logo          # regenera el logotipo SVG con trazados
```

El precio esperado se calcula con las probabilidades calibradas de cada estación
y el tamaño medio de los cambios de los 366 días (`move_sizes` en
`data/station_gbm/meta.json`). El precio más probable y la banda se validan con
las reglas de `experiments/GBM.md`; el acierto exacto se mide sobre el precio más
probable. La ficha de cada gasolinera muestra su predicción a medida para los 5
plazos.

Los modelos finales se guardan en `data/station_gbm/`. Si falta LightGBM o algún
modelo, la app usa automáticamente el modelo anterior (`station_model.apply`).
El volcado diario se guarda en `data/hist/`. Al pulsar una gasolinera se abre su
ficha con precio, previsión, banda, confianza, probabilidades, motivos y
competidoras. La tabla de la zona se ordena también por probabilidad de baja o
subida.

### Mapa y gasolineras cercanas

El mapa usa Leaflet 1.9.4 (archivos copiados en `app/static/vendor/`, sin CDN ni
clave) y teselas gratuitas de OpenStreetMap. En la zona elegida (comunidad o
provincia) marca cada gasolinera con coordenadas: verde si es de las más baratas,
ámbar si está en el medio y rojo si es de las más caras. Al tocar un punto se abre
una ventana con el precio de hoy, el esperado, las probabilidades y botones para
abrir la ficha o ver la ruta. La ficha de una estación añade un mapa con la
estación (rojo) y sus competidoras más cercanas (verde).

El botón «Gasolineras cerca de mí» pide la ubicación al navegador y llama a
`/api/nearby`. La respuesta se calcula con el modelo de árboles de cada estación,
sin recalcular la previsión de ninguna comunidad, así que responde rápido aunque
el punto esté lejos de la zona seleccionada. Se descarta la estación que el
Ministerio publica con coordenadas (0, 0) y cualquier punto a más de 200 km.

Para que el navegador permita usar la ubicación, la web debe abrirse con HTTPS
(Render ya lo da) o en `localhost`. Si se deniega el permiso, la app lo explica y
propone buscar el municipio en el cuadro de búsqueda.

## Publicar gratis (sitio estático en GitHub Pages)

El servidor completo necesita 1,8–2,2 GB de RAM y no cabe en los planes gratuitos de
hosting de backend. La versión pública es un **sitio estático** generado a partir de
la app:

- `scripts/build_static.py` calcula las previsiones y los paquetes de gasolineras y
escribe el sitio en `dist/`. Si falta el Ministerio, descarga la hoja oficial
del Geoportal de Precios de Carburantes (`app/geoportal.py`). Alarga la serie
con las medias diarias reales de `data/hist/` y reconstruye la extensión.
- `app/static/static_api.js` hace que la web funcione sin servidor Python.
- `app/static/access.js` mantiene el acceso público: solo se entra por la
dirección de la web y quita de la barra cualquier clave antigua (`#k=...`). Los
datos se publican sin cifrar. La portada y las páginas legales llevan
`robots.txt` abierto, `sitemap.xml`, canónica y son indexables.
- El service worker (`app/static/sw.js`) usa rutas relativas, funciona en la
subcarpeta de GitHub Pages y permite instalar la app desde el navegador. Las
previsiones no se guardan en la caché: se piden siempre a la red.
- `.github/workflows/pages.yml` reconstruye y publica el sitio cada 15 minutos
(00, 15, 30 y 45 de cada hora UTC) en GitHub Pages. El paso de latido reintenta
el empuje y no bloquea la publicación si falla; escribe un latido diario y
guarda los volcados históricos, la amplitud de gasolineras, el archivo de
prensa, la caché de validación y `data/octania.sqlite` (predicciones guardadas
y comprobadas: es la memoria con la que aprende el peso de la prensa).

### Modelo de previsión (S7 + árboles)

- `app/features.py` calcula 75 variables (`S7`): precios pasados, Brent,
euro-dólar, margen, estacionalidad, festivos, racha sin cambios y amplitud de
las 11.000 gasolineras (`app/breadth.py`: cuántas suben, bajan o cambian cada
día).
- `app/model.py` mezcla varios modelos ridge (`delta`, `hub`, `deriva`) y, donde
la validación lo mejora, árboles LightGBM sobre el cambio de precio.
- `experiments/ai_eval.py` y `experiments/ai_select.py` validan con caminata de
730 días; `data/model_config.json` guarda el conjunto y la mezcla elegidos por
carburante y plazo.
- `app/eval_cache.py` guarda la validación caminante en `data/eval_cache.sqlite`
para que cada compilación de 15 minutos solo reajuste el modelo final con los
datos nuevos. Para refrescar la caché: `python -m scripts.build_eval_cache`.
- La prensa se archiva por día en `data/news_history.json`; el ajuste de prensa
(tono, impulso y agenda con fecha) se suma a cada plazo y se enseña en la web.
- **Motor de prensa**: los cambios anunciados con fecha y cifra usan la cifra
publicada completa («subirá 6,05 céntimos» → 6,05 c, no un Valor por defecto
recortado), separados por carburante (una subida de la gasolina no se aplica
al diésel; «mantiene/conserva la rebaja» no es una rebaja nueva) y sin noticias
de precio de otros países. El tono y el impulso llevan un tope prudente; el
cambio con fecha y cifra entra aparte, con su tamaño real hasta ±8 céntimos.
Las gasolineras usan como ancla la previsión nacional ya con ese ajuste.

### Acceso público

La web publicada es siempre pública y solo se entra por
https://octania-app.github.io/octania/ . El build no usa clave ni enlace privado
(aunque exista el secreto `OCTANIA_SITE_KEY`, se ignora). Los anuncios de
AdSense se activan con la variable `OCTANIA_ADSENSE_CLIENT` (`ca-pub-...`) y,
opcionalmente, `OCTANIA_ADSENSE_SLOT_TOP`, `_MID` y `_BOTTOM`.

Pasos y detalles en [`DEPLOY_FREE.md`](DEPLOY_FREE.md). Para probar en local:

```bash
python -m scripts.build_static --out dist --jobs 8
python -m http.server 8080 --directory dist
# abrir http://127.0.0.1:8080/
```

## Modo empresa (transporte y flotas)

La app incluye un **modo empresa** para transportistas y flotas pequeñas. Se usa
en la misma web y no necesita registro: entra quien quieras, cada persona en su
navegador. Como opción, se puede crear una cuenta con correo y contraseña para
guardar la libreta en la nube y abrirla en otro dispositivo (ver «Cuenta en la
nube» más abajo).

- **Flota**: vehículos con matrícula, tipo (camión, autobús, furgoneta, turismo,
  taxi…), combustible, consumo objetivo y depósito.
- **Repostajes**: alta manual o importación desde CSV de tarjetas u hojas de
  cálculo (detecta duplicados y explica las filas con error), con fecha, litros,
  precio, kilómetros, estación y depósito lleno o parcial.
- **Consumo real** (L/100 km entre llenos, acumulando parciales), coste/km y
  comparación con el objetivo.
- **Ahorro frente al mercado**: compara lo pagado con la media y la estación más
  barata de hoy en la provincia elegida (API `/api/stations`), y calculadora de
  ahorro anual.
- **Gasóleo profesional**: resumen por vehículo y año (litros, importe, km) con
  estimación a 49 €/1.000 L, exportable a CSV. Es un apoyo para la gestoría, no
  una declaración oficial.
- **Alertas de precio** por gasolinera y umbral, con comprobación al abrir la app,
  botón «Comprobar ahora» y aviso del navegador si se permite.
- **Informes y copias**: informe imprimible, exportación CSV de vehículos,
  repostajes y alertas, y copia/restauración JSON. Si se borra el navegador sin
  copia, la libreta se pierde.

Sin cuenta, los datos de empresa (clave `octania-empresa-v1` en `localStorage`) se
guardan **solo en el navegador** y no se envían a ningún servidor. La venta, el
alta y el soporte se hacen por correo (`octaniacontacto@gmail.com`). Páginas:
`empresas.html` (oferta), `condiciones-empresa.html` y `seguridad.html`. Límites
actuales: sin conexión directa con tarjetas (solo CSV) y sin avisos por
correo/WhatsApp. Pruebas: `tests/test_empresa.py`.

## Cuenta en la nube (opcional) del modo empresa

`app/static/cuenta.js` añade un inicio de sesión opcional con correo y contraseña
(Firebase Authentication) y guarda la libreta en Cloud Firestore, en el documento
`empresas/{uid}` (campos `store`, `email`, `updatedAt`, `lastLoginAt` y
`expireAt`). El inicio de sesión solo se activa si `app/static/firebase_config.js`
tiene la configuración pública del proyecto; si no, la libreta sigue siendo local
y la caja de cuenta lo indica. Estado actual: activado con el proyecto de
Firebase `octania-app`, cuya configuración pública está en
`app/static/firebase_config.js`.

Cómo funciona:

- Al entrar o crear la cuenta, los datos locales se suben a la nube. Si ya hay
  datos en la cuenta y en el navegador, se juntan por identificador (sin duplicar
  vehículos, repostajes ni alertas).
- Cada cambio se guarda primero en el navegador y se sube a la nube ~1 s después.
  Si no hay conexión, queda pendiente y se sube al reconectar. Solo se sube si
  hay cambios: volver a la pestaña sin tocar nada no gasta escrituras.
- `expireAt` (45 días) se renueva como mucho una vez al día, al entrar o al
  volver a la pestaña con la sesión iniciada. Si no entras en 45 días, tus
  datos se borran: `cuenta.js` trata un documento caducado como borrado y lo
  elimina al entrar de nuevo. Si el proyecto tiene activada además la política
  TTL de Firestore (requiere el plan Blaze de pago por uso), el documento se
  borra solo aunque no vuelvas a entrar.
- «Borrar todos los datos de empresa» borra también la copia de la nube si hay
  sesión. «Cerrar sesión» borra la copia del navegador y deja los datos en la
  cuenta; si la subida falla (sin conexión, cuota o tamaño), no se cierra la
  sesión ni se borra la libreta local.
- Tamaño: la libreta entera va en un documento (límite 1 MiB de Firestore, unos
  5.900 repostajes de ~177 bytes cada uno). A partir de ~750 KB se avisa; a
  partir de ~900 KB no se sube y se explica en la caja de cuenta (los cambios
  siguen en el navegador). Si se supera la cuota diaria gratuita, el mensaje lo
  dice y se reintenta al volver a la pestaña o al reconectar.
- El plan Flota llega a 50 vehículos. La app no bloquea: al pasar de 50 avisa de
  que hace falta el plan «A medida».

Activarla una sola vez (gratis, sin tarjeta):

1. Entra en <https://console.firebase.google.com> con una cuenta de Google y crea
   un proyecto (plan Spark).
2. **Compilación → Authentication → Comenzar → Correo electrónico/contraseña**:
   habilítalo y guarda.
3. **Configuración del proyecto → Tus apps → Web (`</>`)**: registra la app y copia
   el objeto `firebaseConfig`. Opcional: añade `octania-app.github.io` en
   Authentication → Settings → Dominios autorizados.
4. **Compilación → Firestore Database → Crear base de datos**: modo producción y
   una ubicación europea.
5. **Firestore → Reglas**: pega estas reglas y publica:

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /empresas/{uid} {
      allow read, delete: if request.auth != null && request.auth.uid == uid;
      allow create, update: if request.auth != null && request.auth.uid == uid
        && request.resource.data.expireAt is timestamp
        && request.resource.data.expireAt > request.time;
    }
  }
}
```

6. **Firestore → TTL → Crear política** (opcional): grupo de colecciones
   `empresas`, campo `expireAt`. Firestore borra los documentos caducados en las
   24 h siguientes. En el plan Spark gratuito esta política no se puede crear
   (da error 403 «billing disabled»); sin ella el borrado a los 45 días se hace
   igualmente al entrar de nuevo, como se explica arriba.
7. Pasa la configuración al sitio de una de estas formas:
   - Edita `app/static/firebase_config.js` y pon
     `window.OCTANIA_FIREBASE = { ...firebaseConfig };`.
   - O crea en GitHub **Settings → Secrets and variables → Actions → Variables**
     la variable `OCTANIA_FIREBASE_CONFIG` con el JSON de `firebaseConfig`.
   - O crea las variables sueltas `OCTANIA_FIREBASE_API_KEY`,
     `OCTANIA_FIREBASE_AUTH_DOMAIN`, `OCTANIA_FIREBASE_PROJECT_ID`,
     `OCTANIA_FIREBASE_STORAGE_BUCKET`, `OCTANIA_FIREBASE_MESSAGING_SENDER_ID` y
     `OCTANIA_FIREBASE_APP_ID`.
8. Si usas las variables de GitHub, relanza «Publicar OctanIA (sitio estático)».
   `scripts/build_static.py` (`firebase_config_js`) escribe entonces
   `dist/static/firebase_config.js` en cada compilación. Las claves web de
   Firebase son públicas; la seguridad está en las reglas de Firestore.

Límites: un documento de Firestore admite 1 MiB (miles de repostajes caben de
sobra); no hay recuperación de contraseña distinta del correo de Firebase ni
borrado automático de la cuenta de Authentication (solo de sus datos).

## Estructura

```
app/
  config.py     constantes, combustibles, comunidades y provincias
  brands.py     normalización de rótulos y segmentos comerciales
  station_model.py  modelo anterior por gasolinera (historia diaria, vecinos, banda) y respaldo
  station_features.py  162 variables por estación y día (sin fuga de futuro)
  zone_anchor.py  ancla nacional walk-forward (19 años + histórico reciente)
  station_gbm.py  carga LightGBM, predice por estación y da probabilidades
  sources.py    descarga y caché (MITECO, FRED, 30 medios RSS y 68 búsquedas de Google News)
  geoportal.py  descarga alternativa de precios (hoja oficial del Geoportal)
  market.py     Brent y euro-dólar en vivo (Yahoo Finance, respaldo FRED)
  features.py   las 50 variables del modelo
  model.py      ridge, pérdida robusta, mezcla y validación caminante
  service.py    orquesta: predice, guarda, aprende
  db.py         SQLite (predicciones, aciertos, noticias)
  server.py     FastAPI
  static/       interfaz (HTML, CSS, JS sin frameworks, Leaflet copiado en static/vendor/,
                access.js para la clave y sw.js para instalar la app)
experiments/lab.py  búsqueda de la mejor configuración
experiments/GBM.md  resultados medidos del modelo de árboles
experiments/ANALISIS_MODELO.md  notas del análisis, saltos fiscales y límites
scripts/gbm_lab.py  entrenamiento y validación del modelo de árboles
scripts/backfill_history.py  descarga de volcados diarios
scripts/build_station_cache.py  caché compacta de 366 días
scripts/update.py   tarea diaria
scripts/make_icons.py  iconos PNG de la PWA
tests/             pruebas unittest (ver README: se ejecutan con discover)
PLAN.md            el plan completo
```

## Sobre el 90%

El 90 % no se puede garantizar como acierto exacto del precio para todos los días
y todas las gasolineras. Medido fuera de muestra, a 1 día el precio exacto al
milésimo de €/L sale el 68,5 % de las veces, pero suponer que no cambia ya acierta
el 69,3 %. Incluso un oráculo que siempre acertara si sube, baja o sigue igual y
elecciona el tamaño de cambio más frecuente solo llegaría al 78,7 % a 1 día
(gasolina 95) y al 11,2 % a 14 días. El cálculo completo está en
`experiments/ANALISIS_MODELO.md`. A 7 y 14 días el exacto es aún más bajo. Lo que sí se acerca al 90 % es:

- la **banda del 90 %**: el precio real cae dentro de ella en torno a 9 de cada
  10 veces (medido dejando un pliegue fuera; a 1 día 89,7 %);
- el acierto en **baja / igual / sube** sube frente a la clase mayoritaria en
  1-3 días (gasolina 73,3 % frente a 69,3 % a 1 día, 62,7 % frente a 53,2 % a 2
  días y 61,3 % frente a 48,2 % a 3 días; diésel 72,2 %, 61,0 % y 56,2 % frente a
  68,3 %, 52,5 % y 45,5 %). A 7 días en gasolina acierta el 73,7 % frente al
  70,5 % de la clase mayoritaria. En diésel a 7 y 14 días la tendencia bajista del
  tramo de prueba hace que "decir siempre baja" sea una base fuerte (59,9 % frente
  a 63,2 % y 66,8 % frente a 74,7 %) y el clasificador queda por debajo; en
gasolina a 14 días empata con esa base (89,5 %). El informe lo dice sin taparlo;
- en el subconjunto de **confianza alta** (probabilidad ≥ 85 % de la opción
  elegida), a 1 día acierta el 92,6 % de las veces, pero solo cubre el 38,3 % de
  los casos. La web muestra ese porcentaje de cobertura para no engañar.

El modelo nacional de 19 años mantiene además su listón de dirección y su
validación propia (`experiments/RESULTS.md`). Los números medidos de cada plazo
del modelo de gasolineras están en `experiments/GBM.md`.

`python scripts/validate.py` comprueba el listón nacional en 5 ventanas seguidas
por combustible y plazo, calibrando el corte solo con el pasado: **27 de 80
comprobaciones** pasan el 84 %. A 14 días el error medio es de unos 2 % y el acierto no llega al 80 %:
probado con más variables, con un clasificador, con tendencia amortiguada, con
vuelta a la media y con el desacuerdo entre modelos, el techo honesto está en el
70-73 %. Cualquier proyecto que prometa 90 % exacto te está engañando.

## Datos y licencias

- Precios: Geoportal de Precios de Carburantes (MITECO), reutilizados según la Ley 40/2015, agregados por [puntomuerto.es](https://puntomuerto.es/api).
- Brent (`BZ=F`) y EUR/USD (`EURUSD=X`): Yahoo Finance en vivo, con FRED (`DCOILBRENTEU`, `DEXUSEU`) como respaldo diario.
- Noticias: RSS abiertos de 30 medios (Expansión, Cinco Días, El País, Europa Press,
  ABC, La Vanguardia, El Mundo, El Periódico, elDiario.es, El Confidencial,
  BolsaMania, Investing, OilPrice, El Periódico de la Energía, Transporte3 y más) y 68
  búsquedas de Google News. Solo titulares y enlaces: hasta 2.000 titulares de los
  últimos 7 días por actualización, sin repetir. La prensa mueve la previsión desde el
  primer día, con un peso inicial de 0,02 € por unidad de señal que luego se aprende solo.

No es asesoramiento financiero.
