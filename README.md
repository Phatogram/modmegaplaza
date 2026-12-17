# Mapa Megaplaza (Independencia / Los Olivos): Project Zomboid B42.23

Mapa independiente, 3×3 celdas B42 (256×256 tiles, 1 tile ≈ 1 m) = 768×768 m, escala 1:1.

## Progreso
- [x] Paso 1: escala y tamaño (3×3 celdas, 1:1, celda de prueba = la central 1,1)
- [x] Paso 2: datos y referencias (`scripts\descargar_osm.py`, `scripts\mapillary_fotos.py`, `FUENTES.md`, `ATRIBUCION.md`)
- [ ] Paso 3: mapa base (BMP de terreno, vegetación y edificios) e importación en WorldEd
  - [x] 3a: BMP de la celda 1,1 y lotes probados en celda 1,0
  - [ ] 3b: herramientas aisladas, tilesheets extraídos, proyecto WorldEd y TMX creado; **en pausa**: falta BMP To Layers en TileZed y las demás celdas
- [ ] Paso 4: detalle manual en TileZed / BuildingEd
- [ ] Paso 5: empaquetar, probar con `-debug` y publicar en Workshop

> Estado detallado y punto exacto de reanudación: `CLAUDE.md`. Cómo publicar en GitHub sin subir assets del juego: `SUBIR_A_GITHUB.md`.

## Zona
- Centro: MegaPlaza Lima Norte (OSM way/68674783, ~13,8 ha): -11.994313, -77.061628
- Avenidas: Panamericana Norte, Alfredo Mendiola, Industrial, Carlos Izaguirre, Gerardo Unger, Túpac Amaru
- Rejilla: `datos\zona.json` (fila 0 = norte, columna 0 = oeste)

## Comandos
```powershell
cd D:\mod\megaplaza; python scripts\descargar_osm.py --forzar
```

## Carpetas
- `scripts\`: herramientas en Python (solo librería estándar hasta ahora)
- `datos\`: descargas y derivados. **No se incluye en el mod** (ver ATRIBUCION.md)
