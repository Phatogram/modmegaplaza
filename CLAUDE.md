# Proyecto: mapa Megaplaza para Project Zomboid B42 (traspaso entre sesiones)

Lee este archivo completo antes de hacer nada. Después lee `README.md`, `datos\resumen.md`, `FUENTES.md` y `ATRIBUCION.md`.

## Objetivo
Mapa custom 2D de tiles del área de **MegaPlaza Lima Norte** (Independencia, límite con Los Olivos, Lima, Perú), con el mayor parecido posible a Google Maps. Se hace con **TileZed + WorldEd + BuildingEd**, Build 42.
**Fuera de alcance por ahora:** la IA de zombies y el MCP (carpetas `D:\mod\LimaZ`, `D:\mod\python`, `D:\mod\.mcp.json`, de un proyecto anterior) y el mod de primera persona Viewpoint. No los toques salvo que el usuario lo pida.

## Cómo trabajar con este usuario (reglas que pidió)
- Responder **en español**.
- Va **paso a paso**: entregar un paso completo y **esperar su confirmación** antes de pasar al siguiente.
- **Preguntar lo que falte antes de asumir**, sobre todo versiones y rutas.
- Código **completo y comentado**.
- **Señalar lo que puede estar desactualizado en B42**: muchos tutoriales son de B41. Decir también cómo verificarlo.
- Ser **honesto con el esfuerzo**: lo automático da el esqueleto; el parecido sale del trabajo manual en TileZed. Si algo no es posible o es demasiado manual, decirlo y proponer una alternativa.
- **Instalaciones: revisar siempre que sean seguras, sin malware.** Solo fuentes oficiales (enlaces de The Indie Stone o PyPI). Calcular el SHA-256, escanear con Windows Defender y explicar qué contiene antes de ejecutar. Pedir permiso antes de descargar.
- Nunca hizo un mapa de PZ, pero sabe programar.

## Datos fijos (ya verificados o dados por el usuario)
- Juego: **Build 42.23, rama stable**, en Steam: `C:\Program Files (x86)\Steam\steamapps\common\ProjectZomboid`.
- Carpeta de usuario del juego: `C:\Users\todo_\Zomboid` (los mods locales van en `Zomboid\mods`).
- **TileZed / WorldEd / BuildingEd (portables, B42):** en `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\bin\` (fork comunitario GPLv2 `Unjammer/PZ_Mapping_Tools`, build 20261205; no hay binarios oficiales B42 de TIS). Se ejecutan **dentro del sandbox Sandboxie-Plus `PZTools`** (sin red, sin admin, escritura aislada). No están instalados en `Program Files`.
- Python 3.14 con Pillow 12 instalado. `requests` no se usa: los scripts solo usan la librería estándar.
- B42: **celda = 256×256 tiles** (B41 = 300×300); **chunk = 8×8** (B41 = 10×10). Convención: **1 tile ≈ 1 m**.

## Decisiones tomadas
| Tema | Decisión |
|---|---|
| Tamaño | **3×3 celdas** = 768×768 m, construido por fases |
| Escala | **1:1** (no comprimir; si hace falta, recortar el área) |
| Tipo de mapa | **Independiente** (no pegado a Kentucky); "luego ya veremos" |
| Celda de prueba | La **central (col 1, fila 1)**: validar todo el flujo con una celda antes de las 9 |
| Megaplaza | Interior completo = semanas. Plan: casco exterior completo + 3–5 interiores jugables (supermercado ancla, patio de comidas, cine, algunas tiendas); el resto, fachadas cerradas con persianas |
| Licencias | OSM (ODbL) se cita; `datos\` no va dentro del mod; Mapillary solo como referencia; Google solo para mirar; sin logotipos reales |

## Estado (17-dic-2026, tarde): 9 celdas con cascos de edificios INSTALADAS, falta probarlas en el juego
**Punto exacto de retoma:** preguntar qué vio el usuario al probar la versión 0.0.2 (hace falta una partida NUEVA: las guardadas conservan el terreno viejo). Si falla, leer `C:\Users\todo_\Zomboid\console.txt`.
- **Prueba anterior (0.0.1, solo celda 1,1): OK** en 42.23.0. Carga, spawn, suelo, césped, agua y árboles se ven bien. **Los placeholders de `vegetation_trees_01`/`vegetation_groundcover_01` no afectan al juego:** no hace falta descargar tilesheets.
- **`scripts\generar_edificios.py` (nuevo):** lee huellas, alturas y entradas de OSM y crea 342 `.tbx` en `proyecto\edificios\` (310 con muros + 32 techos sueltos), los TMX de las otras 8 celdas (desde la plantilla 1,1, sin usar BMP To TMX) y los `<lot>` del `.pzw`. Los `.tbx` se editan en BuildingEd; el script no sobrescribe los editados a mano salvo con `--forzar` (hashes en `_generados.json`).
- **No ejecutar BMP To TMX ni editar/guardar edificios desde WorldEd sin copiar el `.pzw` al host:** el script reescribe los `<cell>` del `.pzw`.
- **Generate Lots de las 9 celdas hecho:** 206 edificios, 519 habitaciones, 0 incidencias. Celda 1,1 vista en WorldEd: muros y techos correctos.
- **Flujo para repetir:** `python scripts\generar_edificios.py` → copiar `proyecto\megaplaza.pzw` al overlay del sandbox (tapa al del host) → WorldEd en `PZTools` > File > Generate Lots 8x8 > All Cells > OK (~3 min) → copiar `lots\` del overlay al host → `python scripts\empaquetar_mod.py --instalar`.
- **Limitaciones:** interiores vacíos, sin escaleras ni loot; fachadas y colores aproximados (no salen de fotos); muros en diagonal salen en zigzag (PZ solo tiene muros N/O); solo 13 de 23 entradas de OSM quedaron a menos de 8 tiles de un muro exterior, el resto de edificios tiene una puerta puesta por el script. Los lotes de vivienda (63) aún no tienen casa.
- **Celdas 1,2 y 2,2 con 0 lotes: explicado, no es un error.** Sus huecos son franjas junto a avenidas (`secondary`), que no están en `VIAS_PARA_LOTES`, o terrenos de más de 12.000 m².
- **Siguiente (paso 4):** mejorar fachadas y entradas del mall y hacer 1 interior jugable. Conviene tener fotos de referencia.
- **Control de pantalla (computer use):** el usuario lo activó y pidió apagarlo cuando él lo diga. Pedir acceso con el nombre `pzworlded.exe`.
- **Mod:** `python scripts\empaquetar_mod.py --instalar` crea `mod\MegaPlazaLima` y lo copia a `C:\Users\todo_\Zomboid\mods\MegaPlazaLima`. Contiene las 9 celdas. Spawn en 382,379 (patio central del mall, fuera de edificios).
- **Formato B42.23 comprobado en el juego** (`projectzomboid.jar` y mapas vanilla): `42/mod.info` + `common/media/maps/<mapa>/` con `map.info`, `spawnpoints.lua` (`posX/posY/posZ` absolutos, clave `unemployed`) y los lots. Sin `lots=` en `map.info` = mapa independiente (esperado, no probado).
- **9 celdas:** imágenes generadas en `salida_3x3\` (base, veg, guía y `mosaico_*.png`); bordes continuos en el mosaico de guía; la 1,1 es idéntica a la ya exportada. 63 lotes de vivienda generados en total, muchos menos que los >1000 estimados.
- El usuario tiene poco saldo de tokens: evitar capturas y exploraciones largas.

### Dónde nos quedamos (leer esto primero al retomar)
- **Hecho hasta ahora:** pasos 1 y 2 (OSM y datos), paso 3a (BMP de la celda 1,1 y lógica de lotes probada), herramientas aisladas en Sandboxie (`PZTools`), 585 hojas extraídas de los `.pack` + 2 placeholders, proyecto WorldEd 3×3 Native256 con BMP copiados, **BMP To TMX ejecutado con éxito** (`megaplaza_1_1.tmx`) y **el TMX abierto en TileZed con render visible** (ver captura). **Generate Lots de la celda 1,1 HECHO.** Siguiente: mod mínimo y prueba en el juego; después las otras 8 celdas y el paso 4. El repo ya está en GitHub (`Phatogram/modmegaplaza`).
- **Archivos clave (host `D:\mod\megaplaza\`):**
  - `proyecto\megaplaza.pzw` (13.557 B): proyecto WorldEd Native 256, rejilla 3×3, BMP `bmp/megaplaza.bmp` en `x=1,y=1`, celda `(1,1)` asignada a `tmxexport/megaplaza_1_1.tmx`. El overlay activo es `C:\Sandbox\todo_\PZTools\drive\D\mod\megaplaza\proyecto\megaplaza.pzw` (el host es copia). El `<BMPToTMX>` guardado en el `.pzw` tiene `tmxexportdir=tmxexport`, `assign-maps-to-world=true`, `warn-unknown-colors=true`, `compress=true`, `copy-pixels=true`, `metadata-only=false`; **`rulesfile`, `blendsfile` y `mapbasefile` quedaron con `path=""` en el `.pzw`**, aunque el diálogo mostraba los archivos. Al reabrir BMP To TMX, verificar que los campos sigan llenos; si no, volver a elegirlos en `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\config\` (`Rules.txt`, `Blends.txt`, `MapBaseXML.txt`).
  - `proyecto\bmp\megaplaza.bmp` y `proyecto\bmp\megaplaza_veg.bmp` (66.614 B cada uno): copias verificadas (SHA-256 idéntico) de `salida\celda_1_1_base.bmp` y `salida\celda_1_1_veg.bmp`.
  - `proyecto\tmxexport\megaplaza_1_1.tmx` (214.823 B): generado por BMP To TMX; 15 capas, 552 `<tileset>`, `<bmp-settings>` y 2 `<bmp-image>` embebidos.
  - `proyecto\logs\PZWorldEd-tmx-20261216-1943.log` (15.423 B) y `proyecto\logs\TileZed-open-tmx-20261216-1948.log` (22.021 B).
  - `docs\capturas\20261216_tilezed_celda_1_1.png` (437.478 B): captura **solo de la ventana de TileZed** mostrando el render de la celda 1,1.
  - `Tiles\2x\` en `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\`: **587 PNG** = 585 extraídos + 2 placeholders transparentes (`vegetation_groundcover_01.png`, `vegetation_trees_01.png`; 8.210 B c/u, SHA-256 `c9a76fc89b0e4c83ad1b23f1fe8c8a8c22f8f02e7864bc6765b6d227673552e2`). `Tiles\LEEME.txt` documenta el copyright y los placeholders.
  - `settings\PZTools.ini`, `settings\TheIndieStone\PZWorldEd.ini` y `TileZed.ini`: copiados del overlay al host en `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\settings\`; la copia viva/seguida por las herramientas es la del overlay.

### Hallazgo clave (16-dic-2026 ~19:45): el TMX "vacío" es por diseño
- Al inspeccionar `megaplaza_1_1.tmx` se vio que las 15 capas tienen 65.536 celdas con GID 0 en disco. **No es un error de la conversión ni de las rutas.** En el código del fork (`WorldEd/src/editor/bmptotmx.cpp`, `BMPToTMX::WriteMap`), se fuerza `settings.copyPixels = true; // obsolete` y se saltan los bloques que ejecutan `BmpBlender`; el TMX se escribe como **plantilla "metadata-only"**: capas vacías + `<bmp-settings>` (reglas, blends, aliases) + dos `<bmp-image>` (los píxeles de `megaplaza.bmp` y `megaplaza_veg.bmp` en base64/zlib) + los `<tileset>`. Es el flujo nuevo del fork: WorldEd valida y crea el TMX con metadatos; **TileZed genera los tiles al vuelo desde las BMP embebidas** con las BMP Tools (`BmpBlender`).
- **Confirmado abriendo el TMX en TileZed** (captura `docs\capturas\20261216_tilezed_celda_1_1.png` y log de TileZed): la ventana muestra el terreno renderizado (esquina de la celda a 100 % y el minimapa con el rombo completo). El log: `requested 552 load-attempts 539 loaded missing 13`; los 13 faltantes son los esperados (ver abajo).
- **Las rutas `<image source="../../../herramientas/PZ_Mapping_Tools_build20261205/Tiles/<hoja>.png">` (tamaño 1x) no están rotas:** TileZed resuelve las hojas por prioridad 2x (`TilesetImagePaths` del fork) y encuentra los PNG en `Tiles\2x\`; por eso carga 539 aunque el PNG 1x no exista. **No editar esas rutas a mano.**
- **NO hace falta BMP To Layers en todo el mapa (verificado en el código del fork, 17-dic-2026):** es un *pincel* que convierte solo la zona pintada y borra ahí las BMP; sirve para retoques puntuales. **Generate Lots** de WorldEd ya genera los tiles desde las BMP embebidas (`LotFilesManager256` llama a `prepareDrawing2()` → `BmpBlender::flush()`, y `orderedCellsAt2()` lee esas capas). Es normal que las capas del TMX estén a 0 en disco. **Confirmado en la práctica (17-dic-2026 02:39):** `proyecto\lots\` tiene `1_1.lotheader`, `world_1_1.lotpack` y `chunkdata_1_1.bin`; 1024/1024 chunks y 65.536/65.536 casillas con tiles, 0 incidencias. Origen del mundo 0,0 (provisional). Densidad de zombies: `bmp\megaplaza_zombies.png` (96×96, 1 px = 1 chunk, valor 10 = muy baja, de prueba). TileDefs: `media\tile_definitions` del juego. Contiene ~277 tiles de `vegetation_trees_01`/`vegetation_groundcover_01`, cuyas texturas no están en los `.pack`: revisar cómo se ven en el juego.

### Faltantes de tilesets (al 16-dic-2026; no bloquean la celda 1,1)
- El log de TileZed/WorldEd lista **13 tilesets faltantes**: `TileTrees`, `alokin_test_sheet`, `bed_overlays_large`, `blends_natural_01_TEST`, `blood_floor_large`, `camping_03 (ayrton orio's conflicted copy 2025-09-10)`, `camping_04_on`, `e_debug_1`, `floors_overlay_wood_01`, `jumbo_tree_01`, `location_community_police_01`, `location_orphanage`, `vegetation_wall_01`.
- De esos: 11 no existen en los `.pack` de PZ 42.23; 2 (`blood_floor_large` y `location_community_police_01`) fallaron por desajuste de filas/columnas entre `Tilesets.txt` y `Tiles2x.pack` (no se generó PNG). `vegetation_trees_01` y `vegetation_groundcover_01` ya quedaron cubiertos con placeholders transparentes (no son arte real). Las reglas que usan `blends_grassoverlays_01` y `vegetation_foliage_01` sí tienen hoja real.
- **Decisión pendiente del usuario:** (a) mantener los placeholders (árboles/groundcover saldrían vacíos), (b) descargar con permiso explícito el enlace "Tilesheets 42.23 RC3" de la release (Google Drive; verificar SHA-256/Defender antes de usar), o (c) parchear `Rules.txt` para usar hojas existentes.

### Cómo reanudar (cuando el usuario diga "seguimos")
1. TileZed y WorldEd están cerrados: relanzar con `"C:\Program Files\Sandboxie-Plus\Start.exe" /box:PZTools ...`; escrituras del sandbox en `C:\Sandbox\todo_\PZTools\drive\D\mod\...`.
2. Crear un mod mínimo con `proyecto\lots\` (verificar antes en B42 `map.info`, `spawnpoints.lua` y la estructura `common/` + `42/`) y probarlo en el juego antes de hacer las otras 8 celdas. Para regenerar: WorldEd > File > Generate Lots 8x8 > All Cells.
3. Decidir el tema de los tilesets faltantes. Las BMP se mantienen vivas (no se hace bake).
4. Cerrar lo que falta del paso 3b: alinear coordenadas de celda `(col, fila)` / origen del mundo para mapa independiente, generar las 8 celdas restantes con `scripts\generar_base.py`, repetir BMP To TMX → TileZed (y luego paso 4: detalle manual).
5. Reglas de seguridad siempre: solo sandbox, copiar al host tras verificar, pedir permiso antes de cualquier descarga, documentar SHA-256/escaneo. Ver también `SUBIR_A_GITHUB.md` para publicar el proyecto sin subir assets del juego ni binarios.

### Resumen de pasos 1–3a (histórico)
- `scripts\descargar_osm.py`: ya ejecutado.
  - Resultado: `datos\zona.json` (centro, bbox de rejilla y de descarga), `datos\osm_raw.json`, `datos\osm_zona.geojson`, `datos\resumen.md`.
  - Megaplaza = OSM way/68674783, ~13,8 ha, centro `-11.994313, -77.061628`.
  - Overpass a veces devuelve 502: el script reintenta y cambia de servidor.
- `scripts\mapillary_fotos.py`: escrito, **no probado con datos reales** (necesita que el usuario cree el token en `MAPILLARY_TOKEN`).
- **Hallazgo clave:** OSM tiene solo 352 edificios en la rejilla, el 81 % sin tipo y con mediana de 223 m². **Faltan los lotes de vivienda individuales**: probablemente más de mil.
- **Decisión tomada (opción 1):** subdividir manzanas por script en lotes de ~10×21 m (mediana real de la zona), solo al frente de calles residenciales.
- **Paso 3a — `scripts\generar_base.py`:** escrito, ejecutado y revisado.
  - Salida de la celda central (1,1) en `salida\`: `celda_1_1_base.png/.bmp`, `celda_1_1_veg.png/.bmp` (BMP indexado 8 bits, 256×256), `celda_1_1_guia.png`, `celda_1_1_comparar.png`, `edificios.csv/json` (99 edificios/partes OSM), `LEEME.txt`.
  - La celda (1,1) está **100 % dentro del polígono `shop=mall`** de MegaPlaza: 0 huecos libres, 0 lotes generados allí. Es lo esperado.
  - Prueba de la lógica de lotes en la celda norte (1,0), carpeta `salida_prueba_norte\`: 16 lotes de ~10×21 m en huecos al frente de calles.
  - `paleta.json`: **verificado el 16-dic-2026** contra `config\Rules.txt` de PZ_Mapping_Tools build 20261205. Los 10 colores `base` coinciden exactamente con reglas `bitmap=0`; los 7 `veg` coinciden con reglas `bitmap=1` salvo `none` `(0,0,0)`, que no tiene regla y significa "sin vegetación" (píxel negro). Se añadió `_etiquetas_Rules_txt` al JSON (sin renombrar claves). No hace falta regenerar `salida\` por esto.
  - Material reutilizable: `D:\mod\map\osm_to_pz.py` (versión anterior), `D:\mod\map\templates\` (para el paso 5).

## Paso 3b - TileZed/WorldEd B42 e importar la celda 1,1 (EN CURSO)
### Hecho: herramientas verificadas, Sandboxie instalado y sandbox listo
- **Herramientas:** `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\` contiene la extracción del zip verificado (el zip original queda en `D:\mod\herramientas\_cuarentena\PZ_Mapping_Tools_build20261205\PZ_Mapping_Tools_build20261205.zip`). 754 archivos, 97,5 MB. `bin\`: `PZWorldEd.exe`, `TileZed.exe`, `BuildingEd.exe`, `tmxviewer.exe`, `automappingconverter.exe` + Qt 5.14.2, runtime VC++, OpenSSL 1.1.1, Mesa, plugins Tiled. `config\` (21 archivos: `Rules.txt`, `Tilesets.txt`, `TMXConfig.txt`, `WorldDefaults.txt`, etc.), `lua\` (51), `pzby_tbx\` (503 `.tbx`), `docs\`, `licenses\`, `tools\`, `settings\` (solo `brushes\`). `Tiles\` **no venía en el zip** (los tilesheets no vienen en el fork; se creó después al extraer los `.pack`, ver abajo).
- **Verificación de seguridad hecha:** SHA-256 coincide con digest de GitHub; zip sin `..`, sin cifrado, sin zip-bomb; Defender (zip y carpeta, firmas 1.467.26.0 actualizadas 16-dic-2026 03:57) 0 detecciones; ClamAV 1.5.5 en Docker `--network none` 0 infectados; Authenticode: 24 DLL válidas (Qt/Microsoft), exes de herramientas y DLLs propias sin firmar; escaneo PE sin cadenas maliciosas. Riesgo residual aceptado: exes sin firmar de mantenedor comunitario, OpenSSL 1.1.1/Mesa antiguos; por eso se ejecutan aislados.
- **Sandboxie-Plus v1.19.2 instalado** en `C:\Program Files\Sandboxie-Plus\` (instalador verificado en `D:\mod\herramientas\_cuarentena\sandboxie\Sandboxie-Plus-x64-v1.19.2.exe`, SHA-256 `5ae95088171a4b57fc0263add36a576e3218abc2ab2e93197d82b84f2892773d`, firma `NOVASYNC LABS PTE. LTD.`, log `C:\Users\todo_\AppData\Local\Temp\opencode\sandboxie-install.log`). Servicios `SbieSvc` y driver `SbieDrv` activos; no requirió reinicio.
- **Sandbox `PZTools`** configurado en `C:\Windows\Sandboxie.ini` vía `SbieIni.exe` (sin elevar) y comprobado:
  - `[GlobalSettings] NetworkEnableWFP=y`
  - `[PZTools] Enabled=y`, `DropAdminRights=y`, `AllowNetworkAccess=n`, `NetworkAccess=Block`, `BlockNetworkFiles=y`, `ClosedIpcPath=\RPC Control\DNSResolver`; defaults automáticos (`ConfigLevel=9`, `AutoRecover=y`, `Template=SkipHook/FileCopy/qWave/BlockPorts/LingerPrograms/AutoRecoverIgnore`, `BorderColor=#00FFFF,ttl,6,192`).
  - Pruebas en `D:\mod\herramientas\_cuarentena\prueba_sandbox\`: escrituras sandboxed quedaron **solo** en `C:\Sandbox\todo_\PZTools\drive\...` (el `host_original.txt` real intacto, 50 bytes); `curl` y TCP a 1.1.1.1:443 bloqueados; DNS bloqueado (`Resolve-DnsName` acceso denegado, `nslookup` sin respuesta); sin procesos sandboxed residuales.
  - Lanzar siempre: `"C:\Program Files\Sandboxie-Plus\Start.exe" /box:PZTools <programa> [args]` (usar `Start-Process -Wait` o `start "" /wait`; `Start.exe /box:PZTools list` para ver procesos). Las escrituras de las herramientas se ven en `C:\Sandbox\todo_\PZTools\drive\...`; copiar al proyecto del host solo tras revisar.
- **Tilesets/ruta de extracción investigada en el código del fork (`github.com/Unjammer/PZ_Mapping_Tools`, rama `main`):**
  - Al primer arranque, si no hay `Tiles` válido, se abre un asistente de configuración inicial. Las rutas se guardan en `settings/PZTools.ini`; el directorio `Tiles` puede ser `Tiles/` junto a `config/` (o ruta configurada), con hojas PNG directamente o en `1x/` y `2x/`; se prefieren las de `2x` (`Tiles/2x`). La "Project Zomboid Installation" es opcional y de solo lectura (TileDefs, packs, WorldGen, loot).
  - `config/Tilesets.txt` (versión 0, rev. 133): 543 tilesets. `file =` es relativo al directorio `Tiles` configurado; nombres: 468 bajo `Tiles2x.pack/...`, 32 `Overlays2x.pack/...`, 24 `JumboTreesBigs2x.pack/...`, 11 `JumboTrees2x.pack/...`, 1 `DepthMaps2x.pack/...`, 1 `B42ChunkCaching2x.pack/...`, y 6 sin carpeta (`TileTrees`, `e_debug_1`, `jumbo_tree_01`, `vegetation_groundcover_01`, `vegetation_trees_01`, `vegetation_wall_01`). Rechaza rutas absolutas y `..`.
  - `TileZed/src/tiled/texturepackfile.cpp`: los `.pack` B42 son `PZPK` v1: `version, pageCount`, por página `name, entryCount, mask`, por entrada `name` + 8 int32 (`x,y,w,h,ox,oy,fx,fy`), y luego `pngLen` + PNG de la página. En `Tiles2x.pack` (367 páginas, 35.591 texturas, 35.544 de 128×256 = 8×16 tiles de 16 px) los nombres son `<tileset>_<indice>`; se parsea con `parseTileName` (último `_`, índice sin ceros a la izquierda). `Tiles2x.pack` tiene 438 tilesets; `Tiles2x.floor.pack` 71; `Overlays2x.pack` 32; `JumboTrees2x.pack` 11; `JumboTreesBigs2x.pack` 24; `B42ChunkCaching2x.pack` 1. Hay 11 nombres no parseables (dropshadow, rain1-5, etc.).
  - **Hallazgo:** `Rules.txt` usa hojas `vegetation_trees_01`, `vegetation_groundcover_01` (y probablemente `vegetation_wall_01`, `jumbo_tree_01`, `TileTrees`) que **no están** en ningún `.pack` de `media/texturepacks` (posiblemente las aporta el enlace de tilesheets 42.23 RC3 de la release, o el extractor debe generar `Tiles/2x/...` con otros nombres). Verificar antes de extraer; no es bloqueante para el flujo mínimo si se usan otras hojas o se aceptan huecos en vegetación.
  - Extractor `.pack` de TileZed: `Tools > .pack Viewer / Extractor...` (GUI; `PackExtractDialog` en `TileZed/src/tiled/packextractdialog.cpp`, soporta `.pack` v0 y `PZPK` v1 solo lectura); modos: imágenes individuales, **hojas reconstruidas por tileset** (salida agrupada por subdirectorio de tileset por defecto), objetos multi-tile ensamblados y páginas atlas. `TileZed.exe` solo tiene CLI `--disable-opengl`, `--help`, `--quit`, `--version` (no hay extracción por CLI documentada).
  - `PZWorldEd.exe` tiene CLI: `--cell=`, `--export-lot-sources=`, `--import-lot-sources=`, `--preview-cell`, `--rebuild-lot-source-navigation=`, `--rebuild-tileset-catalog=`, `--renderer=opengl|raster`, `--source-override=x,y::path.png`. `TileZed/src/tiled/main.cpp` sin extracción CLI.
  - Juego: `C:\Program Files (x86)\Steam\steamapps\common\ProjectZomboid\media\texturepacks\` contiene `Tiles2x.pack` (284.385.880 B), `Tiles2x.floor.pack`, `Overlays2x.pack`, `JumboTrees2x.pack`, `JumboTreesBigs2x.pack`, `B42ChunkCaching2x.pack`, `B42ChunkCaching2x.floor.pack`; `media\textures\Tileset\` solo tiene `ramps_01.png`. `media\tile_definitions\newtiledefinitions.tiles.txt` define p. ej. `vegetation_groundcover_01` (size 8,8, id 68) y `vegetation_trees_01` (id 71).
  - Otros datos: `config/TMXConfig.txt` (rev. 13) define capas `Floor`, `FloorOverlay`, `FloorGrime`, `FloorGrime2`, `FloorFurniture`, `0_Vegetation`, `Walls`, etc. `config/WorldDefaults.txt`, `pzby_tbx/`, `tools/TileDefs/audit_catalog.py` y `tools/DirectMapPreview/PZDirectMapPreview.jar` revisados y benignos. El release de GitHub enlaza "Tilesheets 42.23 RC3" por Google Drive (evitar salvo necesidad).

### Extracción de tilesheets (histórico; hecha el 16-dic-2026 17:07, ampliada después)
- **Extracción de tilesheets (HECHA):**
  1. Primero se ejecutó `scripts\extraer_tilesheets.py` (modo `usadas`), generando 21 PNG en `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\Tiles\2x\` + `Tiles\LEEME.txt`.
  2. Luego se ejecutaron `TileZed.exe` y `PZWorldEd.exe` dentro del sandbox `PZTools`, lo que generó `PZTools.ini`, `TheIndieStone\TileZed.ini`, `TheIndieStone\PZWorldEd.ini` y logs en `C:\Sandbox\todo_\PZTools\drive\D\mod\herramientas\PZ_Mapping_Tools_build20261205\settings\`. En ese arranque `PZWorldEd` cargó los 21 tilesets iniciales (`missing 522`, `openFiles count=0`).
  3. Después se ejecutó `python D:\mod\megaplaza\scripts\extraer_tilesheets.py --seleccion todas` (47,6 s):
     - Resultado en `Tiles\2x\`: **585 PNG** (564 recién escritos + 21 ya existentes omitidos), incluyendo **528 de los 543** declarados en `config\Tilesets.txt` (los otros 57 PNG corresponden a hojas extra presentes en `UI.pack`, `UI2.pack`, `ApComUI.pack` y `WeatherFx.pack`). Manifiesto actualizado en `Tiles\2x\_manifiesto_extraccion.json`.
     - **13 tilesets de `Tilesets.txt` sin texturas** en los `.pack` instalados de B42.23: `TileTrees`, `alokin_test_sheet`, `bed_overlays_large`, `blends_natural_01_TEST`, `camping_03 (ayrton orio's conflicted copy 2025-09-10)`, `camping_04_on`, `e_debug_1`, `floors_overlay_wood_01`, `jumbo_tree_01`, `location_orphanage`, `vegetation_groundcover_01`, `vegetation_trees_01`, `vegetation_wall_01`.
     - **2 errores por desajuste de filas/columnas** entre `Tilesets.txt` y `Tiles2x.pack` de 42.23 (no generaron PNG):
       - `blood_floor_large`: índice `5` no cabe en `5x1` declarado.
       - `location_community_police_01`: índice `123` no cabe en `8x15` declarado.
       *(No bloquean el flujo base ni la celda `1,1`; si hicieran falta más adelante, se puede ajustar su `size` o extraerlos aparte).*
  4. **Placeholders (16-dic-2026, tarde):** los `.pack` no traen `vegetation_trees_01` ni `vegetation_groundcover_01`, pero `Rules.txt` las exige y bloqueaban BMP To TMX. Se crearon `Tiles\2x\vegetation_groundcover_01.png` y `vegetation_trees_01.png` como PNG RGBA 1024×2048 (8×8 celdas 2x de 128×256) totalmente transparentes (8.210 B, SHA-256 `c9a76fc89b0e4c83ad1b23f1fe8c8a8c22f8f02e7864bc6765b6d227673552e2`), solo para validar el flujo; **no son arte real**. Documentado en `Tiles\LEEME.txt`.
     - Tras los placeholders, el log de las herramientas quedó en `539 loaded missing 13` sobre 552 intentos: los 13 faltantes actuales son los 11 sin texturas en los packs + los 2 errores de desajuste (`blood_floor_large`, `location_community_police_01`).
  5. **WorldEd + BMP To TMX (hecho):** proyecto `megaplaza.pzw` (rejilla 3×3 Native256) guardado, BMP copiados a `proyecto\bmp\`, diálogo BMP To TMX ejecutado con `tmxexport` como salida y "Assign generated maps" marcado → `proyecto\tmxexport\megaplaza_1_1.tmx` + log. El TMX abrió en TileZed y renderiza desde las BMP embebidas (ver "Dónde nos quedamos" arriba).

### Investigación de fuentes (16-dic-2026) - histórico
- **Investigación de fuentes (16-dic-2026), nada descargado aún:**
  - TIS **no ha publicado binarios oficiales B42**: el hilo oficial del foro sigue con la build B41 del 8-sep-2022 (últimos mensajes de 2025-2026 preguntando por TileZed 42), la wiki oficial está marcada como B41, y la app de Steam 380880 "Project Zomboid Modding Tools" es la versión B41 desactualizada (no listada públicamente).
  - **Sí existe código fuente oficial con soporte B42**: ramas `basements` de `github.com/timbaker/pzworlded` (GPL-2.0, último commit 19-nov-2026) y `github.com/timbaker/tiled` (último commit 26-oct-2026). Tim Baker es el desarrollador de TIS autor de las herramientas. No hay releases ni binarios oficiales; compilarlas exige VS2022 + Qt 5.14.2.
  - **Alternativa open source recomendada: Unjammer (Alree) `PZ_Mapping_Tools`** (`github.com/Unjammer/PZ_Mapping_Tools`), continuación no oficial GPLv2 de las herramientas oficiales, con celdas 256, basements, WorldGen, etc. Release más reciente: `43.00B261205` / build 20261205 (9-dic-2026), probada con tilesheets de 42.23 RC3. Windows x64 zip: `PZ_Mapping_Tools_build20261205.zip`, 36.939.346 bytes, SHA-256 `873aefd72cf4b4fd8e2abe735d375e0c6c48d9e06a3c7906eaeeabee9110e500` (digest publicado por la API de GitHub), ~2027 descargas. Es portable: `bin/` (WorldEd, TileZed, BuildingEd + Qt 5.14.2 + runtime VC++ x64 + OpenSSL 1.1.1), `config/` (incluye `Rules.txt`, `Tilesets.txt`, `TMXConfig.txt`, etc.), `lua/`, `docs/`, `licenses/`; sin instalador ni permisos de admin. **No contiene los tilesheets**: se pueden extraer de nuestro propio juego (`media/texturepacks/Tiles2x.pack`, 284 MB) con el extractor `.pack` de TileZed (solo lectura), o bajar el enlace de Google Drive de la release (mejor evitarlo).
  - **Otra alternativa: Crater Community Edition** (`github.com/gruxor/pz-tools-ce`), fork de las ramas B42 oficiales + Alree: release `42.16_Rev3` (16-abr-2026), zip de 431.251.518 bytes, SHA-256 `6913bd3a7d53e2ad20568bdd85461a0e98c4df3a6b71c069d0dbacd90bef1ffa`; más pesado (trae tilesheets/datos) pero más viejo (42.16) y con licencia no declarada en el repo raíz (submódulos GPL).
  - Otras vías: compilar la fuente oficial (pesado) o generar TMX con Python sin WorldEd (posible pero más trabajo y se pierde el editor para el paso 4).
  - **Descargado y verificado (16-dic-2026) en cuarentena:** `D:\mod\herramientas\_cuarentena\PZ_Mapping_Tools_build20261205\PZ_Mapping_Tools_build20261205.zip` + `extraido\` (754 archivos, 97,5 MB). SHA-256 OK: coincide con el digest de GitHub. Windows Defender (escaneo del zip y de la carpeta extraída): 0 detecciones. ClamAV 1.5.5 en contenedor Docker `--network none` (755 archivos, firmas del 16-dic-2026): 0 infectados. Análisis PE (43 binarios): sin cadenas maliciosas; 24 DLL firmadas válidas (Qt Company / Microsoft); sin firmar: los 5 exe de herramientas (`PZWorldEd`, `TileZed`, `BuildingEd`, `tmxviewer`, `automappingconverter`), `tiled.dll`, `worlded.dll`, `zlib1.dll`, `libcrypto/libssl 1.1.1`, `opengl32sw.dll` (Mesa 2016), y los 8 plugins de Tiled. `pzby_tbx/` = 503 plantillas `.tbx`; `tools/` = script de auditoría de TileDefs y agente Java `PZDirectMapPreview.jar` (benignos).
  - **Aislamiento (ya resuelto):** equipo Windows 10 Home, sin Windows Sandbox; shell sin elevar. Docker Desktop/WSL2 solo sirve para escaneo, no para GUI Windows. Se instaló **Sandboxie-Plus x64 v1.19.2** (GPL-3.0, `github.com/sandboxie-plus/Sandboxie`; 25,6 MB, SHA-256 `5ae95088171a4b57fc0263add36a576e3218abc2ab2e93197d82b84f2892773d`) y se creó el sandbox `PZTools` sin red y con escritura aislada (ver arriba).
  - **Herramientas movidas** de cuarentena a `D:\mod\herramientas\PZ_Mapping_Tools_build20261205`; `config\Rules.txt` comparado con `paleta.json` (OK, ver arriba).
- **Resuelto después (16-dic-2026):** extracción hecha (`585 PNG + 2 placeholders`), `BMP to TMX` probado en WorldEd y TMX abierto en TileZed (ver "Dónde nos quedamos" arriba).
- **Sigue pendiente:** explicar cómo alinear celdas (col, fila) y definir coordenadas del mundo para mapa independiente; verificar en B42 el formato de `map.info` y `spawnpoints.lua` y la estructura del mod `Contents/mods/<Mod>/42/` + `common/`.
- Referencia del mapa vanilla B42: https://github.com/Unjammer/PZ_Vanilla_map_b42

## Incidente de automatización GUI (16-dic-2026) - importante para el futuro
- **Qué pasó:** al automatizar clics con PowerShell (`gui.ps1`) sobre el escritorio real, un clic destinado a WorldEd cayó en una ventana de Steam que estaba abierta (menú "Ver"); además, dos capturas de pantalla de la automatización mostraron ventanas personales del usuario (Chrome/WhatsApp y Steam).
- **Qué NO pasó:** no se descargó, compró ni modificó nada en Steam; no se tocó la cuenta ni la biblioteca. Fue un clic de menú y capturas guardadas localmente en `C:\Users\todo_\AppData\Local\Temp\opencode`.
- **Limpieza hecha (16-dic-2026):** se borraron **todas** las capturas temporales de la sesión GUI en `%TEMP%\opencode` (`we_*.png`, `pantalla_worlded*.png`), no solo las tres señaladas. La única captura conservada está en `docs\capturas\20261216_tilezed_celda_1_1.png`, es solo de la ventana de TileZed y se revisó antes de guardarla.
- **Reglas obligatorias desde ahora:**
  1. Antes de cada clic/tecla, comprobar que la ventana de primer plano sea la del proceso objetivo (no asumir el foco).
  2. Capturar **solo la ventana de la herramienta** (recorte a su rect), nunca la pantalla completa; usar `-NoFocus` para menús/diálogos y revisar el recorte antes de guardar o compartir.
  3. No interactuar con Steam ni con otras apps del escritorio.
  4. Las capturas temporales de GUI se borran al terminar la sesión y nunca se suben a Git.
  5. El escritorio del usuario tiene apps personales abiertas: todo lo que se muestre en capturas debe estar limitado a la ventana de la herramienta.

## Revisión de seguridad por muchos `bash.exe` (17-dic-2026 ~02:45)
- **Causa:** los abre Claude Code. Cada comando lanza Git Bash, que crea varios `bash.exe` de corta vida. Durante la copia de los lots, Git Bash falló al crear subprocesos (`fork: Resource temporarily unavailable`) y reintentó 5 veces. La causa exacta de ese fallo no se determinó; la copia se verificó después y es idéntica.
- **Comprobado:** solo quedaban los 3 `bash.exe` del comando en curso, hijos de `claude.exe`, en `C:\Program Files\Git\`, con firma digital válida (Johannes Schindelin, Git for Windows).
- **Windows Defender:** protección en tiempo real activa, sin amenazas en el historial; escaneo de `C:\Program Files\Git`, `D:\mod` y `C:\Sandbox`: 0 amenazas. No se hizo un examen completo del PC (no consta ninguno anterior).
- **Para gastar menos procesos:** agrupar comandos y evitar cadenas largas de tuberías en bash.

## GitHub (repo ya publicado: `Phatogram/modmegaplaza`, rama `main`)
- Guía completa y `.gitignore` recomendado en `SUBIR_A_GITHUB.md`.
- Resumen: inicializar el repo en `D:\mod\megaplaza` (no en `D:\mod`), **no subir** `herramientas\` (tilesheets extraídos del juego con copyright de TIS + binarios del fork de ~465 MB; enlazar al release oficial GPLv2), ni zips/instaladores de `_cuarentena`, ni cachés `__pycache__`, ni logs/capturas con datos personales. `megaplaza\` pesa ~2,5 MB: no hace falta Git LFS. Git 2.45.1 está instalado; `gh` (GitHub CLI) no. La autenticación se hará por navegador con Git Credential Manager (nunca pegar tokens en el chat). Pedir autorización antes de cada commit/push.

## Pasos siguientes (para tener el panorama)
- **Paso 4:** detalle manual en TileZed/BuildingEd. Construir edificios desde las huellas y las fotos; ubicar lugares clave (Megaplaza, avenidas, paraderos, parques); tilesets para fachadas peruanas y tiles custom (https://pzwiki.net/wiki/New_Tiles); rooms y loot.
- **Paso 5:** empaquetar (`common/`, `42/`, `mod.info`, `media/maps/`), registrar el mapa y el spawn, orden de carga, depurar con `-debug` (errores comunes) y publicar en Steam Workshop.

## Nota
`D:\mod\.mcp.json` registra un servidor MCP `limaz` que falla al conectar porque el paquete `mcp` no está instalado. Es del proyecto anterior, que está fuera de alcance: ignorarlo.
