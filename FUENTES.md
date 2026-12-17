# Fuentes de datos y referencias visuales

Orden de confianza para decidir la forma de algo en el mapa:
**OSM → huellas abiertas (Microsoft / Overture) o satélite abierto → tus propias fotos → Mapillary → Google (solo mirar)**.

## 1. OpenStreetMap: la geometría base
- Se descarga con `python scripts\descargar_osm.py`. El resultado queda en `datos\` y el diagnóstico en `datos\resumen.md`.
- Para verlo: arrastra `datos\osm_zona.geojson` a https://geojson.io o ábrelo en QGIS (gratis, desde qgis.org).
- **Qué le falta a esta zona** (descarga del 15/12/2026):
  - Hay 352 edificios en 59 ha y el 81 % no tiene tipo.
  - La mediana es de 223 m² por edificio. Las manzanas residenciales de Independencia y Los Olivos están casi sin lotes individuales: faltan probablemente más de mil casas.
  - Avenidas, el mall, colegios y parques sí están bien mapeados.

## 2. Completar edificios que faltan
| Opción | Qué es | Licencia | Notas |
|---|---|---|---|
| **Microsoft Global ML Building Footprints** | Huellas detectadas por IA en imágenes satelitales; cubre Perú | ODbL | En manzanas de casas pegadas suele fusionar varios lotes en uno solo |
| **Overture Maps (tema *buildings*)** | Fusión de OSM + Microsoft + Google Open Buildings | ODbL / CDLA según la fuente | Se descarga con la herramienta `overturemaps` (requiere instalar un paquete de Python) |
| **Trazar tú mismo en OSM** | En openstreetmap.org → *Editar* (editor iD) usando las capas satelitales *Esri World Imagery* o *Bing*, que tienen permiso para editar OSM | ODbL (y ayudas a la comunidad) | Unos 10–20 s por huella: 1.500 lotes ≈ 5–8 h. Luego vuelves a ejecutar el script con `--forzar` |
| **Subdividir manzanas por script** (paso 3) | Partir cada manzana en lotes de ~8×20 m | — | Instantáneo y aproximado; lo corriges a mano viendo el satélite |

Satélite abierto para *mirar*:
- **Esri World Imagery:** se agrega en QGIS como capa XYZ.
- **Sentinel-2:** su resolución de 10 m solo sirve para manchas de vegetación, no para edificios.

## 3. Datos públicos del Perú (si OSM no alcanza)
- **GEO IDEP** (geoidep.gob.pe): catálogo nacional de datos geoespaciales; busca "manzanas", "lotes" o "catastro".
- **INEI**: cartografía censal de manzanas, útil para validar el trazado de las manzanas.
- **Municipalidades de Independencia y Los Olivos**: el catastro de lotes rara vez se publica. Se puede pedir por **solicitud de acceso a la información pública (Ley 27806)**.
- Revisa la licencia de cada dataset antes de usarlo. Si no dice nada, úsalo solo como referencia visual.

## 4. Mapillary: fotos a nivel de calle (gratis)
1. Entra a https://www.mapillary.com/app y busca "MegaPlaza Lima Norte". Las líneas verdes indican dónde hay fotos.
2. Filtra por fecha (icono de filtro) para ver fachadas recientes.
3. Inventario automático: `python scripts\mapillary_fotos.py` genera `datos\mapillary_fotos.csv` con enlaces por celda. Necesita un token gratuito en `MAPILLARY_TOKEN` (instrucciones al inicio del script).
4. **Lo más valioso: tus propias fotos.** Vives en Lima; una caminata con el celular por las avenidas alrededor del mall te da fachadas, rejas, paraderos y letreros actuales, sin problemas de licencia.
   - Si quieres, súbelas con la app de Mapillary para ayudar a otros.
   - Anota la dirección de la cámara.

Qué observar en cada fachada para pasarla a TileZed:
- número de pisos y ancho del frente;
- color de la pared;
- reja o puerta enrollable;
- tienda en el primer piso con vivienda arriba;
- tanques de agua y fierros de construcción expuestos en el techo;
- muro perimétrico;
- jardinera en la vereda.

## 5. Google Maps / Street View: solo referencia visual
- **Permitido:** mirarlo para entender estilos, colores y alturas.
- **No permitido:** calcar su geometría, copiar capturas al mod ni importar datos. Sus condiciones de uso lo prohíben, y OSM no acepta nada derivado de Google.
- Si ves algo en Street View que falta en OSM, confírmalo con Esri o Bing, o con tus propias fotos, antes de trazarlo.
