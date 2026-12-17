"""Paso 3a - Genera terreno, vegetacion y guia de edificios para una celda (PZ B42).

Lee datos/zona.json y datos/osm_raw.json (pasos 1 y 2) y escribe en salida/:
  celda_<col>_<fila>_base.png / .bmp    terreno: fondo, areas, asfalto, vias, aceras
  celda_<col>_<fila>_veg.png  / .bmp    vegetacion (paleta de vegetacion de WorldEd)
  celda_<col>_<fila>_guia.png           guia: edificios OSM + lotes de vivienda generados
  celda_<col>_<fila>_comparar.png       las tres imagenes lado a lado, para revisar a ojo
  edificios.csv / edificios.json        edificios OSM + lotes generados (coordenadas de tile)
  LEEME.txt                             leyenda de colores y notas

Idea:
  - El mapa completo mide (celdas x 256) tiles de lado. Todo se proyecta a ese espacio de
    tiles y al final se recorta la celda pedida (256 x 256).
  - Los edificios NO se pintan en el terreno: en PZ los edificios son lotes que se dibujan
    en TileZed. Por eso van en la guia y en el CSV.
  - Faltan casas en OSM: se generan lotes de vivienda (~10 x 21 m) solo al frente de calles
    residenciales, dentro de huecos libres; los patios interiores quedan vacios.

Paleta: megaplaza/paleta.json (PROVISIONAL hasta compararla con Rules.txt de WorldEd B42).

Uso (desde D:\\mod\\megaplaza):
  python scripts\\generar_base.py                     # celda central (col 1, fila 1)
  python scripts\\generar_base.py --celda 0,0         # otra celda de la rejilla 3x3
  python scripts\\generar_base.py --fondo dirt        # probar otro fondo
  python scripts\\generar_base.py --sin-lotes         # no generar lotes de vivienda

Datos (c) colaboradores de OpenStreetMap, licencia ODbL 1.0 - ver ATRIBUCION.md
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
PALETA_POR_DEFECTO = RAIZ / "paleta.json"
SALIDA_POR_DEFECTO = RAIZ / "salida"

# ------------------------------------------------------------------ constantes

SIDEWALK = 2          # tiles (metros) de vereda a cada lado de una via vehicular
ANCHO_LOTE = 10.0     # frente de lote (m). Mediana real en la zona: ~10.8 m
FONDO_LOTE = 21.0     # profundidad del lote (m). Mediana real: ~21 m
SEPARACION_LOTE = 1.0 # callejon entre lotes generados (m)
TOLERANCIA_LOTE = 0.90  # fraccion minima del rectangulo que debe estar libre (el resto puede rozar)
AREA_MIN_LOTE = 150   # m2: huecos mas chicos no dan para un lote
AREA_MAX_LOTE = 12000 # m2: huecos mas grandes son terrenos abiertos, no vivienda

# Ancho de calzada (tiles) segun highway=*. 1 tile ~ 1 m.
ROAD_WIDTH = {
    "motorway": 16, "trunk": 14, "primary": 12, "secondary": 9, "tertiary": 7,
    "motorway_link": 8, "trunk_link": 7, "primary_link": 7, "secondary_link": 6,
    "tertiary_link": 5, "residential": 6, "unclassified": 6, "living_street": 5,
    "service": 4, "busway": 6, "pedestrian": 4, "footway": 2, "path": 2,
    "cycleway": 2, "steps": 2, "track": 3, "corridor": 2,
}
# Color de calzada segun highway=* (clave de paleta.json -> base).
ROAD_COLOR = {
    "motorway": "dark_asphalt", "trunk": "dark_asphalt", "primary": "dark_asphalt",
    "motorway_link": "dark_asphalt", "trunk_link": "dark_asphalt",
    "primary_link": "dark_asphalt",
    "secondary": "medium_asphalt", "secondary_link": "medium_asphalt",
    "tertiary": "medium_asphalt", "tertiary_link": "medium_asphalt",
    "busway": "medium_asphalt", "track": "dirt",
    "pedestrian": "light_asphalt", "footway": "light_asphalt",
    "path": "dirt", "cycleway": "light_asphalt", "steps": "light_asphalt",
}
# Vias junto a las cuales SI se generan lotes de vivienda (no service/peatonales).
VIAS_PARA_LOTES = {"residential", "unclassified", "living_street", "tertiary"}

# (base, veg) por etiqueta de area. Se dibujan de la mas grande a la mas chica,
# asi las areas pequenas (un parque) tapan a las grandes (un uso de suelo).
AREA_STYLE = {
    ("leisure", "park"): ("medium_grass", "trees_grass"),
    ("leisure", "garden"): ("light_grass", "bushes"),
    ("leisure", "pitch"): ("light_grass", "none"),
    ("leisure", "playground"): ("sand", "none"),
    ("leisure", "golf_course"): ("light_grass", "mainly_grass"),
    ("leisure", "swimming_pool"): ("water", "none"),
    ("leisure", "water_park"): ("light_grass", "mainly_grass"),
    ("leisure", "sports_centre"): ("light_asphalt", "none"),
    ("landuse", "grass"): ("medium_grass", "mainly_grass"),
    ("landuse", "recreation_ground"): ("medium_grass", "mainly_grass"),
    ("landuse", "cemetery"): ("medium_grass", "trees_grass"),
    ("landuse", "residential"): ("dirt_grass", "none"),
    ("landuse", "industrial"): ("light_asphalt", "none"),
    ("landuse", "garages"): ("light_asphalt", "none"),
    ("landuse", "commercial"): ("light_asphalt", "none"),
    ("landuse", "retail"): ("light_asphalt", "none"),
    ("landuse", "construction"): ("dirt", "none"),
    ("landuse", "brownfield"): ("dirt", "none"),
    ("landuse", "greenfield"): ("dirt_grass", "mainly_grass"),
    ("natural", "wood"): ("dark_grass", "dense_forest"),
    ("natural", "scrub"): ("dirt_grass", "bushes"),
    ("natural", "scree"): ("sand", "none"),
    ("natural", "beach"): ("sand", "none"),
    ("natural", "sand"): ("sand", "none"),
    ("natural", "water"): ("water", "none"),
    ("amenity", "parking"): ("medium_asphalt", "none"),
    ("amenity", "school"): ("light_asphalt", "none"),
    ("amenity", "college"): ("light_asphalt", "none"),
    ("amenity", "university"): ("light_asphalt", "none"),
    ("amenity", "fuel"): ("light_asphalt", "none"),
    ("amenity", "marketplace"): ("light_asphalt", "none"),
    ("amenity", "fountain"): ("water", "none"),
    ("shop", "mall"): ("light_asphalt", "none"),
    ("tourism", "zoo"): ("medium_grass", "trees_grass"),
    ("man_made", "pier"): ("sand", "none"),
}

# Areas que NO son terreno edificable: se excluyen de los huecos para lotes.
PROT_KEYS = ("leisure", "natural", "amenity", "shop", "tourism", "railway",
             "man_made", "public_transport", "area:highway")
PROT_LANDUSE = {"industrial", "commercial", "retail", "construction", "brownfield",
                "greenfield", "grass", "recreation_ground", "cemetery", "railway",
                "garages", "quarry", "landfill", "farmland", "forest"}

# Colores de la guia por categoria de edificio.
CATEGORY_COLOR = {
    "vivienda": (230, 180, 60), "departamentos": (240, 120, 40),
    "comercio": (60, 140, 230), "mercado": (30, 90, 200),
    "oficinas": (120, 120, 220), "industria": (130, 130, 130),
    "educacion": (60, 200, 120), "salud": (230, 60, 60),
    "religion": (180, 80, 200), "gobierno": (90, 60, 40),
    "techo": (110, 110, 110), "parte": (70, 70, 95), "otro": (200, 200, 200),
}
LOTE_COLOR = (40, 95, 105)        # relleno de lotes generados
LOTE_BORDE = (0, 230, 255)        # borde de lotes generados
GUIA_FONDO = (25, 25, 25)

# Pista de lote vanilla para reutilizar (ver repo PZ_Vanilla_map_b42 / BuildingEd).
VANILLA_HINT = {
    "vivienda": "casa suburbana pequena/mediana (Muldraugh/West Point)",
    "departamentos": "edificio de departamentos (Louisville)",
    "comercio": "tienda en fila / strip mall",
    "mercado": "supermercado (Spiffo's/Fossoil como base) -> adaptar a mercado",
    "oficinas": "oficinas Louisville",
    "industria": "almacen / warehouse",
    "educacion": "escuela (West Point/Riverside)",
    "salud": "clinica / hospital Louisville",
    "religion": "iglesia",
    "gobierno": "comisaria / municipalidad (police station)",
    "techo": "techo abierto (gasolinera, cobertura de parking) -> pilares + techo",
    "parte": "parte de un edificio mayor (MegaPlaza) -> usar como huella",
    "otro": "elegir manualmente",
}


# ------------------------------------------------------------------ geometria

class Proyeccion:
    """Proyeccion equirectangular local: (lat, lon) -> (x, y) en tiles del mapa.

    x crece hacia el este y empieza en el borde oeste de la rejilla;
    y crece hacia el sur y empieza en el borde norte de la rejilla.
    """

    def __init__(self, zona: dict):
        r = zona["rejilla_bbox"]
        self.norte = r["norte"]
        self.oeste = r["oeste"]
        self.kx = 111_320.0 * math.cos(math.radians(zona["centro"]["lat"]))
        self.ky = 110_540.0

    def __call__(self, lat: float, lon: float) -> tuple[float, float]:
        return ((lon - self.oeste) * self.kx, (self.norte - lat) * self.ky)


def anillos_de(el: dict) -> list[list[tuple[float, float]]]:
    """Anillos exteriores (lat, lon) de un way cerrado o de una relacion multipolygon.

    Copiado de descargar_osm.py: une los tramos 'outer' sueltos de una relacion.
    """
    if el["type"] == "way":
        geo = el.get("geometry") or []
        pts = [(g["lat"], g["lon"]) for g in geo]
        return [pts] if len(pts) >= 4 and pts[0] == pts[-1] else []
    tramos = [[(g["lat"], g["lon"]) for g in m["geometry"]]
              for m in el.get("members", []) if m.get("role") == "outer" and m.get("geometry")]
    anillos = []
    while tramos:
        anillo = tramos.pop(0)
        cambiado = True
        while anillo[0] != anillo[-1] and cambiado:
            cambiado = False
            for i, t in enumerate(tramos):
                if t[0] == anillo[-1]:
                    anillo += t[1:]
                elif t[-1] == anillo[-1]:
                    anillo += t[::-1][1:]
                else:
                    continue
                tramos.pop(i)
                cambiado = True
                break
        if len(anillo) >= 4 and anillo[0] == anillo[-1]:
            anillos.append(anillo)
    return anillos


def area_px(puntos: list[tuple[float, float]]) -> float:
    """Area (en px^2 = m^2 aprox.) de un anillo proyectado, por la formula del cordon."""
    if len(puntos) < 3:
        return 0.0
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(puntos, puntos[1:] + puntos[:1]))
    return abs(s) / 2.0


def punto_en_poligono(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    """Ray-casting: True si (x, y) cae dentro del poligono."""
    dentro = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi:
            dentro = not dentro
        j = i
    return dentro


# ------------------------------------------------------------------ etiquetas

def _int(v) -> int:
    try:
        return int(str(v).split(";")[0])
    except (TypeError, ValueError):
        return 0


def estilo_area(tags: dict) -> tuple[str, str] | None:
    """Devuelve (color_base, color_veg) si el area tiene estilo; si no, None."""
    for k in ("leisure", "landuse", "natural", "amenity", "shop", "tourism", "man_made"):
        v = tags.get(k)
        if v and (k, v) in AREA_STYLE:
            return AREA_STYLE[(k, v)]
    if "area:highway" in tags:
        return ("light_asphalt", "none")
    if tags.get("railway") == "platform":
        return ("light_asphalt", "none")
    return None


def es_protegida(tags: dict) -> bool:
    """True si el area no debe usarse para lotes (parque, parking, mall, etc.)."""
    lu = tags.get("landuse")
    if lu == "residential":
        return False      # en esta zona 'residential' cubre toda una franja: no sirve
    if lu in PROT_LANDUSE:
        return True
    return any(k in tags for k in PROT_KEYS)


def categorizar(tags: dict) -> str:
    """Categoria de un edificio para colorear la guia y llenar el CSV."""
    b = tags.get("building", "") or ""
    amenity = tags.get("amenity", "")
    shop = tags.get("shop", "")
    pisos = _int(tags.get("building:levels"))

    if b == "roof":
        return "techo"
    if b == "apartments" or (b in ("residential", "yes") and pisos >= 4):
        return "departamentos"
    if b in ("house", "detached", "residential", "terrace", "semidetached_house", "bungalow"):
        return "vivienda"
    if shop in ("supermarket",) or amenity == "marketplace" or b == "supermarket":
        return "mercado"
    if shop or b in ("commercial", "retail", "kiosk"):
        return "comercio"
    if b == "office" or tags.get("office"):
        return "oficinas"
    if b in ("industrial", "warehouse", "factory"):
        return "industria"
    if b in ("school", "university", "college", "kindergarten") or amenity in (
            "school", "university", "college", "kindergarten"):
        return "educacion"
    if b == "hospital" or amenity in ("hospital", "clinic", "doctors", "pharmacy"):
        return "salud"
    if b in ("church", "chapel", "cathedral") or amenity == "place_of_worship":
        return "religion"
    if b in ("government", "civic", "public") or amenity in (
            "police", "townhall", "fire_station", "courthouse"):
        return "gobierno"
    return "otro"


# ------------------------------------------------------------------ recoleccion

def recolectar_vias(elementos: list[dict], proj: Proyeccion) -> list[tuple]:
    """Vias dibujables: (puntos_px, highway, ancho, color_base, es_tunel)."""
    vias = []
    for el in elementos:
        if el["type"] != "way":
            continue
        t = el.get("tags", {})
        hw = t.get("highway")
        if hw not in ROAD_WIDTH:
            continue
        if hw in ("corridor", "steps") and t.get("level"):
            continue      # pasillos y escaleras internos de MegaPlaza
        geo = el.get("geometry") or []
        if len(geo) < 2:
            continue
        pts = [proj(g["lat"], g["lon"]) for g in geo]
        vias.append((pts, hw, ROAD_WIDTH[hw], ROAD_COLOR.get(hw, "medium_asphalt"),
                     t.get("tunnel") == "yes"))
    return vias


def recolectar_areas(elementos: list[dict], proj: Proyeccion) -> list[tuple]:
    """Areas con estilo: (area_px, puntos_px, (color_base, color_veg)), grandes primero."""
    areas = []
    for el in elementos:
        t = el.get("tags", {})
        if "building" in t or "building:part" in t or "highway" in t:
            continue
        estilo = estilo_area(t)
        if not estilo:
            continue
        for anillo in anillos_de(el):
            pts = [proj(la, lo) for la, lo in anillo]
            if len(pts) >= 3:
                areas.append((area_px(pts), pts, estilo))
    areas.sort(key=lambda a: -a[0])
    return areas


def construir_mascaras(elementos, proj, vias, W, H):
    """Mascaras L (255 = ocupado): edificios, vias+aceras, areas protegidas."""
    edif = Image.new("L", (W, H), 0)
    de = ImageDraw.Draw(edif)
    for el in elementos:
        t = el.get("tags", {})
        if "building" in t or "building:part" in t:
            for anillo in anillos_de(el):
                pts = [proj(la, lo) for la, lo in anillo]
                if len(pts) >= 3:
                    de.polygon(pts, fill=255)

    via = Image.new("L", (W, H), 0)
    dv = ImageDraw.Draw(via)
    for pts, hw, w, color, tunel in vias:
        if tunel:
            continue
        ancho = w + (2 * SIDEWALK if w >= 5 else 0)
        dv.line(pts, fill=255, width=ancho, joint="curve")

    prot = Image.new("L", (W, H), 0)
    dp = ImageDraw.Draw(prot)
    for el in elementos:
        t = el.get("tags", {})
        if "building" in t or "building:part" in t or "highway" in t:
            continue
        if not es_protegida(t):
            continue
        for anillo in anillos_de(el):
            pts = [proj(la, lo) for la, lo in anillo]
            if len(pts) >= 3:
                dp.polygon(pts, fill=255)
    return edif, via, prot


def espacio_libre(edif: Image.Image, via: Image.Image, prot: Image.Image) -> Image.Image:
    """L (255 = libre) sin edificios, vias, areas protegidas ni pasillos de 1-2 px."""
    edif1 = edif.filter(ImageFilter.MaxFilter(3))     # casas pegadas cuentan como una
    ocupado = Image.new("L", edif.size, 0)
    ocupado.paste(255, mask=edif1)
    ocupado.paste(255, mask=via)
    ocupado.paste(255, mask=prot)
    libre0 = Image.eval(ocupado, lambda v: 255 - v)
    return libre0.filter(ImageFilter.MinFilter(3))    # elimina franjas de 1-2 px


# ------------------------------------------------------------------ huecos y lotes

def analizar_componentes(libre_celda: Image.Image, via_celda: Image.Image,
                         area_min: int = AREA_MIN_LOTE, area_max: int = AREA_MAX_LOTE):
    """Etiqueta componentes conectados de espacio libre dentro de la celda.

    Devuelve (etiquetas, ids_validos, info):
      etiquetas[y][x] = id del componente (-1 si no es libre)
      ids_validos      = componentes area_min..area_max m2 que tocan una via
    """
    W, H = libre_celda.size
    px = libre_celda.load()
    etiquetas = [[-1] * W for _ in range(H)]
    comps: list[list[tuple[int, int]]] = []

    for y in range(H):
        for x in range(W):
            if px[x, y] != 255 or etiquetas[y][x] != -1:
                continue
            cid = len(comps)
            cola = deque([(x, y)])
            etiquetas[y][x] = cid
            celdas = []
            while cola:
                cx, cy = cola.popleft()
                celdas.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < W and 0 <= ny < H and px[nx, ny] == 255 and etiquetas[ny][nx] == -1:
                        etiquetas[ny][nx] = cid
                        cola.append((nx, ny))
            comps.append(celdas)

    via_dil = via_celda.filter(ImageFilter.MaxFilter(5)).load()  # via + 2 px de tolerancia

    def toca_via(x: int, y: int) -> bool:
        if x > 0 and via_dil[x - 1, y]:
            return True
        if x < W - 1 and via_dil[x + 1, y]:
            return True
        if y > 0 and via_dil[x, y - 1]:
            return True
        if y < H - 1 and via_dil[x, y + 1]:
            return True
        return False

    validos: set[int] = set()
    info = []
    for cid, celdas in enumerate(comps):
        area = len(celdas)
        via_px = sum(1 for (x, y) in celdas if toca_via(x, y))
        valido = area_min <= area <= area_max and via_px >= 8
        if valido:
            validos.add(cid)
        xs = [p[0] for p in celdas]
        ys = [p[1] for p in celdas]
        info.append({"id": cid, "area": area, "via_px": via_px, "valido": valido,
                     "bbox": (min(xs), min(ys), max(xs), max(ys))})
    return etiquetas, validos, info


def preparar_polilinea(puntos: list[tuple[float, float]]):
    """Convierte una polilinea en tramos con direccion unitaria y longitud acumulada.

    Devuelve (tramos, longitud_total). Cada tramo es (x1, y1, ux, uy, L, acumulado).
    """
    tramos = []
    total = 0.0
    for (x1, y1), (x2, y2) in zip(puntos, puntos[1:]):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L > 1e-6:
            tramos.append((x1, y1, dx / L, dy / L, L, total))
            total += L
    return tramos, total


def punto_en_s(tramos, total: float, s: float):
    """Punto y direccion unitaria a 's' metros del inicio de la polilinea."""
    s = max(0.0, min(total, s))
    for x1, y1, ux, uy, L, ac in tramos:
        if s <= ac + L + 1e-9:
            t = s - ac
            return (x1 + ux * t, y1 + uy * t), (ux, uy)
    x1, y1, ux, uy, L, _ = tramos[-1]
    return (x1 + ux * L, y1 + uy * L), (ux, uy)


def generar_lotes(vias, libre: Image.Image, etiquetas, validos, x0: int, y0: int,
                  ancho=ANCHO_LOTE, fondo=FONDO_LOTE, sep=SEPARACION_LOTE,
                  tolerancia=TOLERANCIA_LOTE):
    """Coloca lotes rectangulares al frente de cada via residencial dentro de huecos libres.

    Recorre cada lado de la via a pasos de 1 m (avanzando 'ancho + sep' cuando coloca
    un lote, para que los lotes se alineen con el inicio real de cada hueco):
      - el rectangulo arranca detras de la vereda y se mete 'fondo' metros hacia el bloque;
      - se acepta si su centroide cae en un componente valido de la celda,
        si >= 'tolerancia' de su area esta libre y si no pisa otro lote.
    """
    W, H = libre.size
    lotes_mask = Image.new("L", (W, H), 0)
    dl = ImageDraw.Draw(lotes_mask)
    lotes = []

    for pts, hw, w, color, tunel in vias:
        if tunel or hw not in VIAS_PARA_LOTES:
            continue
        tramos, total = preparar_polilinea(pts)
        if total < ancho:
            continue
        distancia = w / 2 + SIDEWALK + 1.0     # borde exterior de la acera + 1 m

        for lado in (1, -1):
            s = ancho / 2                      # s = centro del lote candidato
            while s <= total - ancho / 2 + 1e-9:
                (px, py), (dx, dy) = punto_en_s(tramos, total, s)
                nx, ny = -dy * lado, dx * lado
                fx, fy = px + nx * distancia, py + ny * distancia
                bx, by = px + nx * (distancia + fondo), py + ny * (distancia + fondo)
                rect = [
                    (fx - dx * ancho / 2, fy - dy * ancho / 2),   # frente izq
                    (fx + dx * ancho / 2, fy + dy * ancho / 2),   # frente der
                    (bx + dx * ancho / 2, by + dy * ancho / 2),   # fondo der
                    (bx - dx * ancho / 2, by - dy * ancho / 2),   # fondo izq
                ]
                xs = [p[0] for p in rect]
                ys = [p[1] for p in rect]
                bx0, by0 = int(math.floor(min(xs))), int(math.floor(min(ys)))
                bx1, by1 = int(math.ceil(max(xs))), int(math.ceil(max(ys)))
                colocado = False

                if bx0 >= 0 and by0 >= 0 and bx1 < W and by1 < H:
                    # 1) el centroide debe caer en un hueco valido de esta celda
                    lx, ly = int(px + nx * (distancia + fondo / 2)) - x0, int(py + ny * (distancia + fondo / 2)) - y0
                    if 0 <= lx < 256 and 0 <= ly < 256 and etiquetas[ly][lx] in validos:
                        # 2) el poligono real del lote (no su caja) debe estar casi todo libre.
                        #    Se compara con una mascara local del rectangulo para no penalizar
                        #    las esquinas de la caja en calles diagonales.
                        caja = (bx0, by0, bx1 + 1, by1 + 1)
                        local = Image.new("L", (bx1 - bx0 + 1, by1 - by0 + 1), 0)
                        ImageDraw.Draw(local).polygon([(x - bx0, y - by0) for x, y in rect], fill=255)
                        area_lote = local.histogram()[255]
                        dentro = ImageChops.multiply(local, libre.crop(caja)).histogram()[255]
                        libre_de_lotes = ImageChops.multiply(
                            local, lotes_mask.crop(caja)).histogram()[255] == 0
                        if area_lote > 0 and dentro / area_lote >= tolerancia and libre_de_lotes:
                            dl.polygon(rect, fill=255)
                            lotes.append({
                                "poligono": [(round(x, 1), round(y, 1)) for x, y in rect],
                                "via": hw,
                            })
                            colocado = True

                s += (ancho + sep) if colocado else 1.0
    return lotes


# ------------------------------------------------------------------ edificios

def recolectar_pois(elementos, proj) -> list[tuple[tuple[float, float], dict]]:
    """Nodos de comercio/servicio, para heredar su tipo al edificio que los contiene."""
    amenity_poi = {
        "restaurant", "cafe", "fast_food", "bank", "pharmacy", "clinic", "doctors",
        "fuel", "marketplace", "school", "university", "college", "place_of_worship",
        "police", "fire_station", "townhall", "cinema", "theatre", "hospital",
        "casino", "nightclub", "food_court", "dentist", "events_venue",
    }
    pois = []
    for el in elementos:
        if el["type"] != "node":
            continue
        t = el.get("tags", {})
        if ("shop" in t or "office" in t or "tourism" in t or "craft" in t
                or t.get("amenity") in amenity_poi):
            pois.append((proj(el["lat"], el["lon"]), t))
    return pois


def recolectar_edificios(elementos, proj, pois) -> list[dict]:
    """Todos los edificios y building:part del mapa, con categoria y poligono en tiles."""
    edificios = []
    for el in elementos:
        t = el.get("tags", {})
        if "building" not in t and "building:part" not in t:
            continue
        es_parte = "building" not in t and "building:part" in t
        for anillo in anillos_de(el):
            pts = [proj(la, lo) for la, lo in anillo]
            if len(pts) < 3:
                continue
            if pts[0] == pts[-1]:
                pts = pts[:-1]
            merged = dict(t)
            if not es_parte and pois:
                for (px, py), ptags in pois:
                    if punto_en_poligono(px, py, pts):
                        merged = {**ptags, **merged}   # los tags del edificio mandan
                        break
            categoria = "parte" if es_parte else categorizar(merged)
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            origen = "parte" if es_parte else el["type"]   # way | relation | parte
            edificios.append({
                "osm_id": f"{el['type']}/{el['id']}",
                "origen": origen,
                "categoria": categoria,
                "nombre": merged.get("name", ""),
                "pisos": merged.get("building:levels", ""),
                "x": round(min(xs)), "y": round(min(ys)),
                "ancho": round(max(xs) - min(xs)), "largo": round(max(ys) - min(ys)),
                "bbox": (min(xs), min(ys), max(xs), max(ys)),
                "area": area_px(pts),
                "poligono": [(round(x, 1), round(y, 1)) for x, y in pts],
                "lote_sugerido": VANILLA_HINT.get(categoria, "elegir manualmente"),
            })
    return edificios


# ------------------------------------------------------------------ render

def dibujar_vias(db: ImageDraw.ImageDraw, dv: ImageDraw.ImageDraw, vias,
                 col_base: dict, col_veg: dict) -> None:
    """Aceras primero, luego calzadas de angosta a ancha, y limpia vegetacion debajo."""
    for pts, hw, w, color, tunel in vias:
        if tunel:
            continue
        if w >= 5:
            db.line(pts, fill=col_base["light_asphalt"], width=w + 2 * SIDEWALK, joint="curve")
    for pts, hw, w, color, tunel in sorted(vias, key=lambda v: v[2]):
        if tunel:
            continue
        db.line(pts, fill=col_base[color], width=w, joint="curve")
    for pts, hw, w, color, tunel in vias:
        if tunel:
            continue
        ancho = w + (2 * SIDEWALK if w >= 5 else 0)
        dv.line(pts, fill=col_veg["none"], width=ancho, joint="curve")


def render_base_veg(elementos, areas, vias, proj, col_base, col_veg, W, H, fondo):
    """Imagenes RGB de terreno y vegetacion del mapa completo (luego se recortan)."""
    base = Image.new("RGB", (W, H), col_base[fondo])
    veg = Image.new("RGB", (W, H), col_veg["none"])
    db, dv = ImageDraw.Draw(base), ImageDraw.Draw(veg)

    # 1) areas (grandes primero, chicas encima)
    for _, pts, (cb, cv) in areas:
        db.polygon(pts, fill=col_base[cb])
        dv.polygon(pts, fill=col_veg[cv])

    # 2) vias
    dibujar_vias(db, dv, vias, col_base, col_veg)

    # 3) rios / canales (lineas)
    for el in elementos:
        if el["type"] != "way":
            continue
        t = el.get("tags", {})
        if t.get("waterway") in ("river", "canal", "stream", "ditch", "drain"):
            geo = el.get("geometry") or []
            if len(geo) < 2:
                continue
            pts = [proj(g["lat"], g["lon"]) for g in geo]
            ancho = 10 if t["waterway"] == "river" else 4
            db.line(pts, fill=col_base["water"], width=ancho, joint="curve")
            dv.line(pts, fill=col_veg["none"], width=ancho, joint="curve")

    # 4) ferrocarril (lineas)
    for el in elementos:
        if el["type"] != "way":
            continue
        t = el.get("tags", {})
        if t.get("railway") in ("rail", "light_rail", "narrow_gauge", "tram"):
            geo = el.get("geometry") or []
            if len(geo) < 2:
                continue
            pts = [proj(g["lat"], g["lon"]) for g in geo]
            db.line(pts, fill=col_base["dark_asphalt"], width=5, joint="curve")
            dv.line(pts, fill=col_veg["none"], width=5, joint="curve")

    # 5) sin vegetacion debajo de edificios
    for el in elementos:
        t = el.get("tags", {})
        if "building" in t or "building:part" in t:
            for anillo in anillos_de(el):
                pts = [proj(la, lo) for la, lo in anillo]
                if len(pts) >= 3:
                    dv.polygon(pts, fill=col_veg["none"])
    return base, veg


def render_guia_completa(elementos, edificios, lotes_globales, proj, W, H, x0, y0, celda) -> Image.Image:
    """Guia visual del mapa completo: barreras, contorno del mall, edificios y lotes."""
    imagen = Image.new("RGB", (W, H), GUIA_FONDO)
    d = ImageDraw.Draw(imagen)

    # 1) barreras (muros, cercos) como lineas finas de referencia
    for el in elementos:
        if el["type"] != "way":
            continue
        t = el.get("tags", {})
        if t.get("barrier") in ("wall", "fence", "hedge", "retaining_wall", "guard_rail"):
            geo = el.get("geometry") or []
            if len(geo) >= 2:
                d.line([proj(g["lat"], g["lon"]) for g in geo], fill=(120, 120, 120), width=1)

    # 2) rejilla tenue cada 32 tiles (solo ayuda visual)
    for gx in range(x0, x0 + celda + 1, 32):
        d.line([(gx, y0), (gx, y0 + celda)], fill=(48, 48, 48))
    for gy in range(y0, y0 + celda + 1, 32):
        d.line([(x0, gy), (x0 + celda, gy)], fill=(48, 48, 48))

    # 3) contorno de areas comerciales tipo mall (shop=mall sin building)
    for el in elementos:
        t = el.get("tags", {})
        if t.get("shop") == "mall" and "building" not in t:
            for anillo in anillos_de(el):
                pts = [proj(la, lo) for la, lo in anillo]
                if len(pts) >= 3:
                    d.line(pts + pts[:1], fill=(0, 170, 190), width=2)

    # 4) edificios: grandes primero, chicos encima
    for b in sorted(edificios, key=lambda b: -b["area"]):
        pts = b["poligono"]
        color = CATEGORY_COLOR.get(b["categoria"], CATEGORY_COLOR["otro"])
        d.polygon(pts, fill=color, outline=(255, 255, 255))

    # 5) lotes generados en esta celda
    for lote in lotes_globales:
        pts = lote["poligono"]
        d.polygon(pts, fill=LOTE_COLOR, outline=LOTE_BORDE)
    return imagen


def guardar_bmp_indexado(img: Image.Image, ruta: Path) -> int:
    """Guarda un BMP de 8 bits con paleta exacta (sin perdida de color).

    WorldEd espera BMP indexados cuyos RGB coincidan exactamente con su Rules.txt.
    Devuelve la cantidad de colores usados. Falla si hay mas de 256.
    """
    colores = img.getcolors(maxcolors=256)
    if colores is None:
        raise RuntimeError(f"{ruta.name}: la imagen tiene mas de 256 colores; no se puede indexar")
    paleta = [c for _, c in colores]
    indice = {c: i for i, c in enumerate(paleta)}
    raw = img.tobytes()   # RGB, 3 bytes por pixel
    datos = bytes(indice[(raw[i], raw[i + 1], raw[i + 2])] for i in range(0, len(raw), 3))
    p = Image.frombytes("P", img.size, datos)
    plano = [v for c in paleta for v in c] + [0, 0, 0] * (256 - len(paleta))
    p.putpalette(plano)
    p.save(ruta)
    return len(paleta)


# ------------------------------------------------------------------ principal

def main() -> None:
    ap = argparse.ArgumentParser(description="Genera terreno, vegetacion y guia para una celda (PZ B42)")
    ap.add_argument("--celda", default="1,1", help="col,fila dentro de la rejilla (defecto 1,1)")
    ap.add_argument("--salida", type=Path, default=SALIDA_POR_DEFECTO, help="carpeta de salida")
    ap.add_argument("--paleta", type=Path, default=PALETA_POR_DEFECTO, help="paleta.json")
    ap.add_argument("--fondo", default=None, help="color de fondo (defecto: el de paleta.json)")
    ap.add_argument("--sin-lotes", action="store_true", help="no generar lotes de vivienda")
    ap.add_argument("--ancho-lote", type=float, default=ANCHO_LOTE)
    ap.add_argument("--fondo-lote", type=float, default=FONDO_LOTE)
    ap.add_argument("--separacion-lote", type=float, default=SEPARACION_LOTE)
    ap.add_argument("--tolerancia-lote", type=float, default=TOLERANCIA_LOTE)
    ap.add_argument("--max-area-lote", type=int, default=AREA_MAX_LOTE)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    # --- datos de entrada
    zona = json.loads((DATOS / "zona.json").read_text(encoding="utf-8"))
    osm = json.loads((DATOS / "osm_raw.json").read_text(encoding="utf-8"))
    pal = json.loads(a.paleta.read_text(encoding="utf-8"))
    elementos = osm["elements"]
    col_base = {k: tuple(v) for k, v in pal["base"].items()}
    col_veg = {k: tuple(v) for k, v in pal["veg"].items()}
    fondo = a.fondo or pal["defaults"]["background"]
    if fondo not in col_base:
        sys.exit(f"ERROR: color de fondo '{fondo}' no existe en {a.paleta.name}: {sorted(col_base)}")

    celda = int(zona["celda_tiles"])
    celdas = int(zona["celdas"])
    W = H = celdas * celda
    try:
        col, fila = (int(v) for v in a.celda.split(","))
    except ValueError:
        sys.exit("ERROR: --celda debe ser 'col,fila', por ejemplo 1,1")
    if not (0 <= col < celdas and 0 <= fila < celdas):
        sys.exit(f"ERROR: celda {col},{fila} fuera de la rejilla {celdas}x{celdas}")
    x0, y0 = col * celda, fila * celda

    proj = Proyeccion(zona)

    # --- recoleccion
    vias = recolectar_vias(elementos, proj)
    areas = recolectar_areas(elementos, proj)
    edif_mask, via_mask, prot_mask = construir_mascaras(elementos, proj, vias, W, H)
    libre = espacio_libre(edif_mask, via_mask, prot_mask)

    # --- huecos y lotes solo dentro de la celda pedida
    libre_celda = libre.crop((x0, y0, x0 + celda, y0 + celda))
    via_celda = via_mask.crop((x0, y0, x0 + celda, y0 + celda))
    etiquetas, validos, info_comps = analizar_componentes(
        libre_celda, via_celda, area_min=AREA_MIN_LOTE, area_max=a.max_area_lote)
    if a.sin_lotes:
        lotes = []
    else:
        lotes = generar_lotes(vias, libre, etiquetas, validos, x0, y0,
                              ancho=a.ancho_lote, fondo=a.fondo_lote, sep=a.separacion_lote,
                              tolerancia=a.tolerancia_lote)

    # --- edificios (todo el mapa; luego se filtra a la celda para CSV/JSON)
    pois = recolectar_pois(elementos, proj)
    edificios = recolectar_edificios(elementos, proj, pois)
    for b in edificios:
        minx, miny, maxx, maxy = b["bbox"]
        b["en_celda"] = maxx >= x0 and minx < x0 + celda and maxy >= y0 and miny < y0 + celda

    # --- imagenes
    base, veg = render_base_veg(elementos, areas, vias, proj, col_base, col_veg, W, H, fondo)
    guia = render_guia_completa(elementos, edificios, lotes, proj, W, H, x0, y0, celda)

    caja = (x0, y0, x0 + celda, y0 + celda)
    base_c, veg_c, guia_c = base.crop(caja), veg.crop(caja), guia.crop(caja)

    a.salida.mkdir(parents=True, exist_ok=True)
    nombre = f"celda_{col}_{fila}"
    base_c.save(a.salida / f"{nombre}_base.png")
    veg_c.save(a.salida / f"{nombre}_veg.png")
    guia_c.save(a.salida / f"{nombre}_guia.png")
    n_col_base = guardar_bmp_indexado(base_c, a.salida / f"{nombre}_base.bmp")
    n_col_veg = guardar_bmp_indexado(veg_c, a.salida / f"{nombre}_veg.bmp")

    # --- comparacion lado a lado (base | veg | guia)
    alto_barra = 22
    comp = Image.new("RGB", (celda * 3 + 16, celda + alto_barra), (15, 15, 15))
    for i, (img, titulo) in enumerate(((base_c, "BASE (terreno)"),
                                       (veg_c, "VEGETACION"),
                                       (guia_c, "GUIA (edificios + lotes)"))):
        px = 4 + i * (celda + 4)
        comp.paste(img, (px, alto_barra))
        ImageDraw.Draw(comp).text((px + 4, 5), titulo, fill=(230, 230, 230))
    comp.save(a.salida / f"{nombre}_comparar.png")

    # --- exportar edificios de la celda + lotes generados
    registros = []
    for b in edificios:
        if not b["en_celda"]:
            continue
        registros.append({
            "osm_id": b["osm_id"], "origen": b["origen"], "categoria": b["categoria"],
            "nombre": b["nombre"], "x": b["x"], "y": b["y"],
            "ancho": b["ancho"], "largo": b["largo"], "pisos": b["pisos"],
            "celda": f"{col},{fila}", "x_celda": b["x"] - x0, "y_celda": b["y"] - y0,
            "lote_sugerido": b["lote_sugerido"], "poligono": b["poligono"],
        })
    for i, lote in enumerate(lotes, start=1):
        xs = [p[0] for p in lote["poligono"]]
        ys = [p[1] for p in lote["poligono"]]
        registros.append({
            "osm_id": f"lote/{col}-{fila}/{i:03d}", "origen": "generado", "categoria": "vivienda",
            "nombre": "", "x": round(min(xs)), "y": round(min(ys)),
            "ancho": round(max(xs) - min(xs)), "largo": round(max(ys) - min(ys)), "pisos": "",
            "celda": f"{col},{fila}", "x_celda": round(min(xs)) - x0, "y_celda": round(min(ys)) - y0,
            "lote_sugerido": "casa 10x21 (lote generado al frente de calle)",
            "poligono": lote["poligono"],
        })
    registros.sort(key=lambda r: (r["origen"] == "generado", r["y"], r["x"], r["osm_id"]))

    columnas = ["osm_id", "origen", "categoria", "nombre", "x", "y", "ancho", "largo",
                "pisos", "celda", "x_celda", "y_celda", "lote_sugerido"]
    with open(a.salida / "edificios.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(registros)
    (a.salida / "edificios.json").write_text(
        json.dumps(registros, ensure_ascii=False, indent=1), encoding="utf-8")

    # --- LEEME.txt
    conteo_cat: dict[str, int] = {}
    for r in registros:
        if r["origen"] != "generado":
            conteo_cat[r["categoria"]] = conteo_cat.get(r["categoria"], 0) + 1
    generados = sum(1 for r in registros if r["origen"] == "generado")
    lineas_leeme = [
        f"Paso 3a - Salida para la celda col={col}, fila={fila} (tiles globales x {x0}..{x0+celda-1}, y {y0}..{y0+celda-1})",
        "",
        "Archivos:",
        f"  {nombre}_base.png / .bmp   Terreno (1 px = 1 tile). Fondo: {fondo}.",
        f"  {nombre}_veg.png  / .bmp   Vegetacion. Negro = sin vegetacion.",
        f"  {nombre}_guia.png          Guia de edificios y lotes (no se importa en WorldEd; es referencia).",
        f"  {nombre}_comparar.png      Las tres imagenes lado a lado.",
        "  edificios.csv / .json      Edificios OSM de la celda + lotes generados.",
        "",
        "Colores del terreno (paleta.json, PROVISIONAL hasta verificar Rules.txt de WorldEd B42):",
        *[f"  {k:<15} RGB {tuple(v)}" for k, v in col_base.items()],
        "",
        "Colores de vegetacion:",
        *[f"  {k:<15} RGB {tuple(v)}" for k, v in col_veg.items()],
        "",
        "Categorias de la guia (relleno):",
        *[f"  {k:<15} RGB {tuple(v)}" for k, v in CATEGORY_COLOR.items()],
        f"  lotes generados RGB {LOTE_COLOR} con borde {LOTE_BORDE}",
        "",
        f"Edificios OSM en la celda: {sum(conteo_cat.values())} -> " +
        ", ".join(f"{k} {v}" for k, v in sorted(conteo_cat.items(), key=lambda kv: -kv[1])),
        f"Lotes de vivienda generados: {generados}",
        "",
        "Notas:",
        "- MegaPlaza y edificios grandes se dibujan completos; la guia solo muestra la celda.",
        "- Los lotes generados son rectangulos de ~10 x 21 m al frente de calles residenciales,",
        "  solo donde habia hueco libre. Son sugerencias: borralos o ajustalos en TileZed.",
        "- Las imagenes NO llevan rejilla ni marcas: son 256x256 exactos para alinear en WorldEd.",
        "",
        "Datos (c) colaboradores de OpenStreetMap - ODbL 1.0 - https://www.openstreetmap.org/copyright",
        "",
    ]
    (a.salida / "LEEME.txt").write_text("\n".join(lineas_leeme), encoding="utf-8")

    # --- resumen por consola
    print(f"Celda ({col},{fila}) = tiles globales x {x0}..{x0+celda-1}, y {y0}..{y0+celda-1}  ({celda}x{celda})")
    print(f"Vias: {len(vias)}  |  areas con estilo: {len(areas)}")
    print(f"Huecos libres en la celda: {len(info_comps)}  |  validos para lotes: {len(validos)}")
    grandes = sorted([c for c in info_comps if c["area"] >= 250], key=lambda c: -c["area"])[:12]
    for c in grandes:
        print(f"  hueco id={c['id']:>3} area={c['area']:>5} m2  toca_via={c['via_px']:>4}  "
              f"valido={'si' if c['valido'] else 'no '}  bbox_celda={c['bbox']}")
    print(f"Edificios OSM en la celda: {sum(conteo_cat.values())} -> {conteo_cat}")
    print(f"Lotes generados: {generados}")
    print(f"Colores usados: base {n_col_base}, veg {n_col_veg} (limite BMP indexado: 256)")
    print(f"Salida: {a.salida.resolve()}")


if __name__ == "__main__":
    main()
