#!/usr/bin/env python3
"""Genera los cascos de los edificios y el proyecto WorldEd de las 9 celdas (PZ B42).

Que hace, en orden:
  1. Lee las huellas, alturas y entradas reales de OSM (datos/osm_raw.json).
  2. Escribe un edificio .tbx por huella en proyecto/edificios/. Se pueden abrir y
     editar a mano en BuildingEd: muros, piso por planta, techo plano y puertas.
  3. Crea el TMX de cada celda a partir de la plantilla megaplaza_1_1.tmx, cambiando
     solo las dos BMP embebidas (terreno y vegetacion) por las de salida_3x3/.
  4. Actualiza proyecto/megaplaza.pzw: BMP, TMX y edificios (<lot>) de cada celda.

Despues hay que ejecutar en WorldEd: File > Generate Lots 8x8 > All Cells.

Uso:
  python scripts/generar_edificios.py            # genera todo
  python scripts/generar_edificios.py --forzar   # ademas sobrescribe .tbx editados a mano

Limitaciones (a proposito, es el esqueleto del paso 4):
  - 1 planta = ~3.3 m de altura real. Interiores vacios: una sola habitacion por edificio.
  - Los colores y materiales de las fachadas son una aproximacion, no salen de fotos.
  - Las puertas salen de los nodos 'entrance' de OSM; si un edificio no tiene, se pone una
    en su tramo recto mas largo que de al exterior.

Formato .tbx comprobado en el codigo de PZ_Mapping_Tools (buildingwriter/reader/floor.cpp).
Solo necesita Pillow.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import re
import shutil
import struct
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

from PIL import Image, ImageDraw

from generar_base import (DATOS, RAIZ, Proyeccion, anillos_de, recolectar_edificios,
                          recolectar_pois)

PROYECTO = RAIZ / "proyecto"
EDIFICIOS = PROYECTO / "edificios"
TMX = PROYECTO / "tmxexport"
PLANTILLA = TMX / "megaplaza_1_1.tmx"
PZW = PROYECTO / "megaplaza.pzw"
IMAGENES = RAIZ / "salida_3x3"
HUELLAS = EDIFICIOS / "_generados.json"   # SHA-256 de lo generado, para no pisar ediciones

CELDA = 256
REJILLA = 3
LADO = CELDA * REJILLA
METROS_PLANTA = 3.3
MAX_PLANTAS = 8
AREA_MIN = 12            # tiles: por debajo son kioscos o errores de trazado
DIST_ENTRADA = 8         # tiles maximos entre un nodo 'entrance' y el muro

# Estilos: (hoja, indice base) de la familia de muros. Todas siguen el mismo orden:
# +0 W, +1 N, +2 NW, +3 SE, +8 ventana W, +9 ventana N, +10 puerta W, +11 puerta N.
MUROS = {
    "mall": ("location_shop_mall_01", 0),      # liso claro
    "crema": ("walls_commercial_03", 16),
    "oscuro": ("walls_commercial_03", 32),
    "verdoso": ("walls_commercial_03", 48),
    "marron": ("walls_commercial_03", 0),
}
MURO_POR_CATEGORIA = {
    "parte": "mall", "comercio": "verdoso", "mercado": "verdoso", "educacion": "crema",
    "departamentos": "crema", "vivienda": "crema", "oficinas": "oscuro",
    "industria": "marron", "salud": "crema", "otro": "crema",
}
CON_VENTANAS = {"educacion", "departamentos", "vivienda", "oficinas", "salud"}
# Nombre interno de habitacion -> decide el loot. Sin contenedores no aparece nada todavia.
SALA_POR_CATEGORIA = {"educacion": "classroom", "oficinas": "office",
                      "departamentos": "hall", "vivienda": "livingroom"}
SUELO = "floors_interior_tilesandwood_01_016"
TECHO = "floors_exterior_street_01_017"        # ya usado como techo plano en BuildingTiles.txt
CLARABOYA = "floors_interior_tilesandwood_01_024"


# ------------------------------------------------------------------ utilidades

def num(valor, defecto=0.0) -> float:
    """Primer numero de un tag OSM ('10', '10 m'); 'defecto' si no hay."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(valor or ""))
    return float(m.group(1)) if m else defecto


def rasterizar(puntos, huecos=()) -> set[tuple[int, int]]:
    """Tiles cuyo centro cae en el poligono, sin huecos y recortados a la rejilla."""
    # ImageDraw pinta tambien el borde; se trabaja a 4x y se muestrea el centro del tile.
    e = 4
    xs, ys = [p[0] for p in puntos], [p[1] for p in puntos]
    x0, y0 = max(0, int(min(xs)) - 1), max(0, int(min(ys)) - 1)
    x1, y1 = min(LADO, int(max(xs)) + 2), min(LADO, int(max(ys)) + 2)
    if x1 <= x0 or y1 <= y0:
        return set()
    im = Image.new("1", ((x1 - x0) * e, (y1 - y0) * e), 0)
    d = ImageDraw.Draw(im)
    d.polygon([((x - x0) * e, (y - y0) * e) for x, y in puntos], fill=1)
    for h in huecos:
        d.polygon([((x - x0) * e, (y - y0) * e) for x, y in h], fill=0)
    px = im.load()
    return {(x, y) for y in range(y0, y1) for x in range(x0, x1)
            if px[(x - x0) * e + 2, (y - y0) * e + 2]}


def componentes(tiles: set) -> list[set]:
    """Separa un conjunto de tiles en grupos conectados por lados."""
    resto, grupos = set(tiles), []
    while resto:
        pila, g = [resto.pop()], set()
        while pila:
            x, y = pila.pop()
            g.add((x, y))
            for v in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if v in resto:
                    resto.remove(v)
                    pila.append(v)
        grupos.append(g)
    return grupos


def alisar(tiles: set) -> set:
    """Quita espolones de 1 tile y rellena muescas: muros mas limpios en diagonales."""
    for _ in range(2):
        def n(p, s=tiles):
            x, y = p
            return sum(v in s for v in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
        cerca = {(x + dx, y + dy) for x, y in tiles for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
        tiles = {p for p in tiles if n(p) >= 2} | {
            p for p in cerca - tiles if n(p) >= 3 and 0 <= p[0] < LADO and 0 <= p[1] < LADO}
    return tiles


def rectangulos(tiles: set) -> list[tuple[int, int, int, int]]:
    """Cubre los tiles con rectangulos (x, y, ancho, alto) sin solaparse."""
    resto, salida = set(tiles), []
    for x, y in sorted(tiles, key=lambda p: (p[1], p[0])):
        if (x, y) not in resto:
            continue
        w = 1
        while (x + w, y) in resto:
            w += 1
        h = 1
        while all((x + i, y + h) in resto for i in range(w)):
            h += 1
        resto -= {(x + i, y + j) for i in range(w) for j in range(h)}
        salida.append((x, y, w, h))
    return salida


def bordes(tiles: set) -> list[tuple[int, int, str, tuple[int, int]]]:
    """Muros del contorno: (x, y, dir, tile_exterior), con el muro en el lado N u O de (x, y)."""
    b = []
    for x, y in tiles:
        if (x, y - 1) not in tiles:
            b.append((x, y, "N", (x, y - 1)))
        if (x, y + 1) not in tiles:
            b.append((x, y + 1, "N", (x, y + 1)))
        if (x - 1, y) not in tiles:
            b.append((x, y, "W", (x - 1, y)))
        if (x + 1, y) not in tiles:
            b.append((x + 1, y, "W", (x + 1, y)))
    return b


def tramos_rectos(bs) -> list[list]:
    """Agrupa los bordes en tramos rectos consecutivos que miran al mismo lado."""
    grupos: dict = {}
    for x, y, d, ext in bs:
        lado = (ext[0] - x, ext[1] - y)
        grupos.setdefault((d, lado, y if d == "N" else x), []).append((x, y, d, ext))
    salida = []
    for (d, _, _), lista in sorted(grupos.items()):
        eje = 0 if d == "N" else 1
        lista.sort(key=lambda b: b[eje])
        actual = [lista[0]]
        for b in lista[1:]:
            if b[eje] == actual[-1][eje] + 1:
                actual.append(b)
            else:
                salida.append(actual)
                actual = [b]
        salida.append(actual)
    return salida


# ------------------------------------------------------------------ recoleccion

def recolectar(elementos, proj) -> tuple[list[dict], list[dict], list[tuple[float, float]]]:
    """Devuelve (edificios solidos, techos sueltos o claraboyas, entradas)."""
    tags = {f"{e['type']}/{e['id']}": e for e in elementos}
    solidos, techos = [], []
    for b in recolectar_edificios(elementos, proj, recolectar_pois(elementos, proj)):
        e = tags[b["osm_id"]]
        t = e.get("tags", {})
        huecos = []
        for m in e.get("members", []):            # patios interiores de una relacion
            g = m.get("geometry") or []
            if m.get("role") == "inner" and len(g) >= 4 and g[0] == g[-1]:
                huecos.append([proj(p["lat"], p["lon"]) for p in g])
        tiles = rasterizar(b["poligono"], huecos)
        base = num(t.get("min_height")) or num(t.get("building:min_level")) * METROS_PLANTA
        alto = num(t.get("height")) or num(t.get("building:levels")) * METROS_PLANTA
        es_techo = "roof" in (t.get("building"), t.get("building:part"))
        if not alto:                               # sin dato: 2 plantas, 1 si es muy pequeno
            alto = base + (METROS_PLANTA if es_techo or len(tiles) < 60 else 2 * METROS_PLANTA)
        p0 = round(base / METROS_PLANTA)
        p1 = max(p0 + 1, round(alto / METROS_PLANTA))
        b.update(tiles=tiles, planta0=min(p0, MAX_PLANTAS - 1), planta1=min(p1, MAX_PLANTAS))
        (techos if es_techo else solidos).append(b)
    entradas = [proj(e["lat"], e["lon"]) for e in elementos
                if e["type"] == "node" and "entrance" in e.get("tags", {})]
    return solidos, techos, entradas


def repartir(solidos: list[dict]) -> tuple[list[dict], dict]:
    """Resuelve solapes: cada tile es de un solo edificio (gana el mas pequeno, que suele
    ser el mas detallado). Parte en trozos los que queden divididos."""
    dueno: dict[tuple[int, int], int] = {}
    for i, b in sorted(enumerate(solidos), key=lambda k: -len(k[1]["tiles"])):
        for t in b["tiles"]:
            dueno[t] = i
    piezas = []
    for i, b in enumerate(solidos):
        propios = alisar({t for t in b["tiles"] if dueno[t] == i})
        propios = {t for t in propios if dueno.get(t, i) == i}
        grupos = [g for g in componentes(propios) if len(g) >= AREA_MIN]
        for k, g in enumerate(sorted(grupos, key=len, reverse=True)):
            piezas.append({**b, "tiles": g, "trozo": k})
    ocupado = {t: i for i, p in enumerate(piezas) for t in p["tiles"]}
    return piezas, ocupado


def poner_puertas(piezas, ocupado, entradas) -> int:
    """Asigna p['puertas'] = [(x, y, dir)]. Devuelve cuantas entradas OSM se usaron."""
    for p in piezas:
        p["puertas"] = []
        # Solo muros que dan al exterior, no a otro edificio ni fuera del mapa
        p["bordes"] = [b for b in bordes(p["tiles"])
                       if b[3] not in ocupado and all(0 <= c < LADO for c in b[3])]
        p["tramos"] = [t for t in tramos_rectos(p["bordes"])]

    def colocar(p, tramo, i, ancho):
        ancho = min(ancho, len(tramo))
        ini = max(0, min(len(tramo) - ancho, i - ancho // 2))
        for x, y, d, _ in tramo[ini:ini + ancho]:
            if (x, y, d) not in p["puertas"]:
                p["puertas"].append((x, y, d))

    usadas = 0
    for ex, ey in entradas:
        mejor = None
        for p in piezas:
            if p["planta0"]:
                continue
            for tramo in p["tramos"]:
                for i, (x, y, d, _) in enumerate(tramo):
                    cx, cy = (x + .5, y) if d == "N" else (x, y + .5)
                    # se prefieren tramos de 3 o mas tiles: en los escalones no cabe una puerta
                    dist = ((cx - ex) ** 2 + (cy - ey) ** 2) ** .5 + (0 if len(tramo) >= 3 else 3)
                    if dist <= DIST_ENTRADA and (mejor is None or dist < mejor[0]):
                        mejor = (dist, p, tramo, i)
        if mejor:
            _, p, tramo, i = mejor
            colocar(p, tramo, i, 3 if len(p["tiles"]) > 400 else 1)
            usadas += 1
    for p in piezas:                               # sin entrada en OSM
        if not p["puertas"] and not p["planta0"] and p["tramos"]:
            tramo = max(p["tramos"], key=len)
            colocar(p, tramo, len(tramo) // 2, 3 if len(p["tiles"]) > 400 else 1)
    return usadas


# ------------------------------------------------------------------ .tbx

def entrada_xml(categoria: str, tiles: list[tuple[str, str]]) -> str:
    filas = "\n".join(f'  <tile enum="{e}" tile="{t}"/>' for e, t in tiles)
    return f' <tile_entry category="{categoria}">\n{filas}\n </tile_entry>'


def entradas_tbx(estilo: str) -> list[str]:
    """Entradas de tiles, referenciadas desde 1. El orden lo usan los indices de tbx()."""
    hoja, n = MUROS[estilo]
    nombres = (("West", 0), ("North", 1), ("NorthWest", 2), ("SouthEast", 3), ("WestWindow", 8),
               ("NorthWindow", 9), ("WestDoor", 10), ("NorthDoor", 11))
    muro = [(e, f"{hoja}_{n + k:03d}") for e, k in nombres]
    ori = ("West1", "West2", "West3", "North1", "North2", "North3")
    return [
        entrada_xml("exterior_walls", muro),                                          # 1
        entrada_xml("interior_walls", muro),                                          # 2
        entrada_xml("doors", [("West", "fixtures_doors_01_040"), ("North", "fixtures_doors_01_041"),
                              ("WestOpen", "fixtures_doors_01_042"),
                              ("NorthOpen", "fixtures_doors_01_043")]),               # 3
        entrada_xml("windows", [("West", "fixtures_windows_01_000"),
                                ("North", "fixtures_windows_01_001")]),               # 4
        entrada_xml("floors", [("Floor", SUELO)]),                                    # 5
        entrada_xml("ceiling", [("Ceiling", TECHO)]),                                 # 6
        entrada_xml("roof_tops", [(e, TECHO) for e in ori]),                          # 7
        entrada_xml("roof_tops", [(e, CLARABOYA) for e in ori]),                      # 8
    ]


def tbx(p: dict) -> tuple[str, tuple[int, int, int, int]]:
    """XML del edificio y su caja (x, y, ancho, alto) en tiles del mapa."""
    todos = p["tiles"] | p.get("claraboya", set())
    x0, y0 = min(t[0] for t in todos), min(t[1] for t in todos)
    w, h = max(t[0] for t in todos) - x0 + 1, max(t[1] for t in todos) - y0 + 1
    estilo = MURO_POR_CATEGORIA.get(p["categoria"], "crema")
    sala = SALA_POR_CATEGORIA.get(p["categoria"], "hall")

    def csv(tiles):
        filas = [",".join("1" if (x0 + i, y0 + j) in tiles else "0" for i in range(w)) for j in range(h)]
        return "\n    <rooms>\n" + ",\n".join(filas) + "\n</rooms>"

    def techo_plano(tiles, indice):
        return "".join(
            f'\n  <object type="roof" width="{rw}" height="{rh}" RoofType="FlatTop" Depth="Zero" '
            f'cappedW="false" cappedN="false" cappedE="false" cappedS="false" CapTiles="0" '
            f'SlopeTiles="0" TopTiles="{indice}" x="{rx - x0}" y="{ry - y0}"/>'
            for rx, ry, rw, rh in rectangulos(tiles))

    plantas = []
    puertas = set(p.get("puertas", []))
    for nivel in range(p["planta1"] + 1):
        habitado = p["planta0"] <= nivel < p["planta1"] and not p.get("solo_techo")
        objetos = ""
        if habitado and nivel == 0:
            objetos += "".join(
                f'\n  <object type="door" FrameTile="0" x="{x - x0}" y="{y - y0}" dir="{d}" Tile="3"/>'
                for x, y, d in sorted(puertas))
        if habitado and p["categoria"] in CON_VENTANAS:
            for tramo in p.get("tramos", []):
                for x, y, d, _ in tramo[1:-1:3]:
                    if nivel or (x, y, d) not in puertas:
                        objetos += (f'\n  <object type="window" CurtainsTile="0" ShuttersTile="0" '
                                    f'x="{x - x0}" y="{y - y0}" dir="{d}" Tile="4"/>')
        if nivel == p["planta1"]:
            # El techo de los edificios sale solo: es el 'Ceiling' de la planta de abajo.
            if p.get("solo_techo"):
                objetos += techo_plano(p["tiles"], 7)
            if p.get("claraboya"):
                objetos += techo_plano(p["claraboya"], 8)
        plantas.append(f" <floor>{objetos}{csv(p['tiles'] if habitado else set())}\n </floor>")

    cab = (f'<building version="4" width="{w}" height="{h}" ExteriorWall="1" ExteriorWallTrim="0" '
           'Door="3" DoorFrame="0" Window="4" Curtains="0" Shutters="0" Stairs="0" RoofCap="0" '
           'RoofSlope="0" RoofTop="7" GrimeWall="0">')
    hab = (f' <room Name={quoteattr(sala)} InternalName={quoteattr(sala)} Color="200 200 160" '
           'InteriorWall="2" InteriorWallTrim="0" Floor="5" GrimeFloor="0" GrimeWall="0" Ceiling="6"/>')
    xml = "\n".join(['<?xml version="1.0" encoding="UTF-8"?>', cab, *entradas_tbx(estilo),
                     " <user_tiles/>", " <used_tiles/>", " <used_furniture/>", hab, *plantas,
                     "</building>", ""])
    return xml, (x0, y0, w, h)


# ------------------------------------------------------------------ TMX y PZW

def bmp_embebida(indice: int, ruta: Path) -> str:
    """Bloque <bmp-image>: paleta + 1 entero de 32 bits por pixel (0 = negro/vacio)."""
    im = Image.open(ruta).convert("RGB")
    if im.size != (CELDA, CELDA):
        raise SystemExit(f"{ruta}: se esperaba {CELDA}x{CELDA}")
    px = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
    colores = sorted(set(px) - {(0, 0, 0)})
    num_color = {c: i + 1 for i, c in enumerate(colores)} | {(0, 0, 0): 0}
    datos = base64.b64encode(gzip.compress(
        struct.pack(f"<{len(px)}I", *(num_color[c] for c in px)), mtime=0)).decode()
    filas = "".join(f'  <color rgb="{r} {g} {b}"/>\n' for r, g, b in colores)
    return (f'<bmp-image index="{indice}" seed="1">\n{filas}  <pixels>\n   {datos}\n  </pixels>\n </bmp-image>')


def crear_tmx(plantilla: str, col: int, fila: int) -> str:
    for i, capa in enumerate(("base", "veg")):
        nuevo = bmp_embebida(i, IMAGENES / f"celda_{col}_{fila}_{capa}.bmp")
        plantilla, n = re.subn(rf'<bmp-image index="{i}".*?</bmp-image>', lambda _: nuevo,
                               plantilla, flags=re.S)
        if n != 1:
            raise SystemExit(f"La plantilla TMX no tiene un unico bmp-image {i}")
    return plantilla


def actualizar_pzw(lotes: dict) -> None:
    """Reescribe solo las lineas <bmp> y los <cell>; el resto del proyecto no cambia."""
    s = PZW.read_text(encoding="utf-8")
    s = re.sub(r"^ <bmp [^>]*/>\n", "", s, flags=re.M)
    s = re.sub(r"^ <cell [^>]*/>\n|^ <cell [^>]*[^/]>.*?^ </cell>\n", "", s, flags=re.M | re.S)
    bmps, celdas = [], []
    for fila in range(REJILLA):
        for col in range(REJILLA):
            bmps.append(f' <bmp path="bmp/{nombre_bmp(col, fila)}.bmp" x="{col}" y="{fila}" width="1" height="1"/>\n')
            celdas.append(f' <cell x="{col}" y="{fila}" map="tmxexport/megaplaza_{col}_{fila}.tmx">\n')
            for ruta, x, y, w, h in lotes.get((col, fila), []):
                celdas.append(f'  <lot x="{x}" y="{y}" level="0" width="{w}" height="{h}" map="{ruta}"/>\n')
            celdas.append(" </cell>\n")
    ancla = s.index(" <propertyenum ")
    s = s[:ancla] + "".join(bmps) + s[ancla:]
    s = s.replace("</world>", "".join(celdas) + "</world>")
    PZW.write_text(s, encoding="utf-8", newline="\n")


def nombre_bmp(col: int, fila: int) -> str:
    # La celda 1,1 conserva el nombre que ya tenia en el proyecto
    return "megaplaza" if (col, fila) == (1, 1) else f"megaplaza_{col}_{fila}"


# ------------------------------------------------------------------ principal

def main() -> None:
    ap = argparse.ArgumentParser(description="Cascos de edificios (.tbx), TMX y PZW de las 9 celdas")
    ap.add_argument("--forzar", action="store_true", help="sobrescribe .tbx editados a mano")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    zona = json.loads((DATOS / "zona.json").read_text(encoding="utf-8"))
    elementos = json.loads((DATOS / "osm_raw.json").read_text(encoding="utf-8"))["elements"]
    solidos, techos, entradas = recolectar(elementos, Proyeccion(zona))
    piezas, ocupado = repartir(solidos)
    usadas = poner_puertas(piezas, ocupado, entradas)

    # Techos OSM: sobre un edificio son claraboyas; sueltos, marquesinas sin muros.
    sueltos = 0
    for t in techos:
        por_pieza: dict[int, set] = {}
        for tile in t["tiles"]:
            if tile in ocupado:
                por_pieza.setdefault(ocupado[tile], set()).add(tile)
        for i, parte in por_pieza.items():
            piezas[i].setdefault("claraboya", set()).update(parte)
        libres = t["tiles"] - set(ocupado)
        for k, g in enumerate(componentes(libres)):
            if len(g) >= AREA_MIN and len(g) > 0.3 * len(t["tiles"]):
                piezas.append({**t, "tiles": g, "trozo": k, "solo_techo": True,
                               "planta1": max(1, t["planta0"])})
                sueltos += 1

    EDIFICIOS.mkdir(parents=True, exist_ok=True)
    previas = json.loads(HUELLAS.read_text(encoding="utf-8")) if HUELLAS.exists() else {}
    nuevas, lotes, conservados = {}, {}, []
    for p in piezas:
        xml, (x, y, w, h) = tbx(p)
        nombre = p["osm_id"].replace("/", "_") + (f"_{p['trozo']}" if p["trozo"] else "") + \
            ("_techo" if p.get("solo_techo") else "") + ".tbx"
        ruta = EDIFICIOS / nombre
        if ruta.exists() and not a.forzar and \
                hashlib.sha256(ruta.read_bytes()).hexdigest() != previas.get(nombre):
            conservados.append(nombre)             # lo edito alguien: no se toca
            if nombre in previas:
                nuevas[nombre] = previas[nombre]
        else:
            ruta.write_text(xml, encoding="utf-8", newline="\n")
            nuevas[nombre] = hashlib.sha256(ruta.read_bytes()).hexdigest()
        lotes.setdefault((x // CELDA, y // CELDA), []).append(
            (f"edificios/{nombre}", x % CELDA, y % CELDA, w, h))
    HUELLAS.write_text(json.dumps(nuevas, indent=1, sort_keys=True), encoding="utf-8")

    # Mascara de tiles con edificio o techo: empaquetar_mod.py la usa para elegir el spawn
    mascara = Image.new("L", (LADO, LADO), 0)
    for p in piezas:
        for t in p["tiles"]:
            mascara.putpixel(t, 255)
    mascara.save(EDIFICIOS / "ocupado.png")

    plantilla = PLANTILLA.read_text(encoding="utf-8")
    for fila in range(REJILLA):
        for col in range(REJILLA):
            for capa, suf in (("base", ""), ("veg", "_veg")):
                shutil.copyfile(IMAGENES / f"celda_{col}_{fila}_{capa}.bmp",
                                PROYECTO / "bmp" / f"{nombre_bmp(col, fila)}{suf}.bmp")
            if (col, fila) != (1, 1):              # la 1,1 ya es la plantilla
                (TMX / f"megaplaza_{col}_{fila}.tmx").write_text(
                    crear_tmx(plantilla, col, fila), encoding="utf-8", newline="\n")
    actualizar_pzw(lotes)

    print(f"Edificios: {len(piezas) - sueltos} con muros + {sueltos} techos sueltos")
    print(f"Entradas OSM usadas: {usadas}/{len(entradas)}")
    for c in sorted(lotes):
        print(f"  celda {c[0]},{c[1]}: {len(lotes[c])} edificios")
    if conservados:
        print(f"No se tocaron {len(conservados)} .tbx editados a mano: {', '.join(conservados)}")


if __name__ == "__main__":
    main()
