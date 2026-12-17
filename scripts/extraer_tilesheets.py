#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extraer_tilesheets.py
=====================
Extrae hojas de tiles (tilesheets) PNG a partir de los archivos .pack del
propio juego Project Zomboid (Build 42), para que TileZed / WorldEd / BuildingEd
puedan dibujar los tiles.

Por qué existe este script
--------------------------
El fork comunitario PZ_Mapping_Tools NO incluye los tilesheets (son arte del
juego). TileZed trae un extractor .pack con interfaz gráfica, pero aquí
necesitamos algo reproducible, verificable y que se pueda ejecutar sin abrir
la GUI. El formato del .pack y la reconstrucción de cada tile están copiados
del código GPLv2 del fork (TileZed/src/tiled/texturepackfile.cpp):

  - Cabecera B42: "PZPK" + int32 version + int32 numero_de_paginas.
  - Por página: string nombre, int32 numero_entradas, int32 mascara_alpha,
    y por cada entrada: string nombre + 8 int32 (x, y, w, h, ox, oy, fx, fy).
  - Luego: int32 longitud_png + bytes del PNG de la página (versión 1).
  - Cada textura se reconstruye en un lienzo transparente de fx x fy y se
    pega el recorte (x, y, w, h) de la página en la posición (ox, oy).
  - Los nombres son "<tileset>_<indice>"; el índice se coloca en una hoja de
    columnas x filas (según config/Tilesets.txt), con celdas de 128x256 px
    para las hojas 2x.

Salida
------
Escribe las hojas en <salida>/<tileset>.png, por defecto
D:\\mod\\herramientas\\PZ_Mapping_Tools_build20261205\\Tiles\\2x
(las herramientas buscan ahí las hojas 2x y las prefieren sobre las 1x).

Los PNG extraídos son arte con copyright de The Indie Stone: úsalos solo de
forma local para editar el mapa; NO los distribuyas dentro del mod.

Uso
---
  python extraer_tilesheets.py                     # hojas usadas por las reglas
  python extraer_tilesheets.py --listar            # solo informa, no escribe
  python extraer_tilesheets.py --seleccion todas   # todas las de Tilesets.txt
  python extraer_tilesheets.py --seleccion lista --hojas "trash_01,boulders"

Solo usa la librería estándar + Pillow (ya instalado en el equipo).
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import os
import re
import struct
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from PIL import Image


# ---------------------------------------------------------------------------
# Rutas por defecto del proyecto (se pueden cambiar por parámetros)
# ---------------------------------------------------------------------------
RUTA_JUEGO_DEFECTO = Path(
    r"C:\Program Files (x86)\Steam\steamapps\common\ProjectZomboid"
)
RUTA_HERRAMIENTAS_DEFECTO = Path(
    r"D:\mod\herramientas\PZ_Mapping_Tools_build20261205"
)

# Orden de prioridad de packs copiado de shared/tilesetimagepaths.h
# (se usa solo si un mismo nombre de hoja aparece en más de un pack).
PRIORIDAD_PACKS = [
    "Tiles2x.pack",
    "Overlays2x.pack",
    "JumboTrees2x.pack",
    "JumboTreesBigs2x.pack",
    "Tiles2x.floor.pack",
    "B42ChunkCaching2x.pack",
    "B42ChunkCaching2x.floor.pack",
    "Clock2x.pack",
]

# Archivos de catálogo que se revisan para --seleccion usadas.
# Rules.txt es el que usa "BMP to TMX"; los demás completan paletas/ayudas.
ARCHIVOS_USADAS = [
    "Rules.txt",
    "Blends.txt",
    "Curbs.txt",
    "Edges.txt",
    "Fences.txt",
    "Roads.txt",
]

# Límites defensivos (los mismos espíritu que texturepackfile.cpp) para no
# intentar reservar memoria absurda si un .pack estuviera corrupto.
MAX_PAGINAS = 10_000
MAX_ENTRADAS = 1_000_000
MAX_LARGO_CADENA = 1024 * 1024
MAX_DIM_IMAGEN = 32_768
MAX_PIXELES_IMAGEN = 64 * 1024 * 1024
MAX_LADO_HOJA = 32_768
MAX_PIXELES_HOJA = 64 * 1024 * 1024

# Alias de tipos para que el código quede legible.
Entrada = Tuple[str, int, int, int, int, int, int, int, int]


# ---------------------------------------------------------------------------
# Lectura de archivos .pack
# ---------------------------------------------------------------------------
@dataclass
class Pagina:
    """Metadatos de una página (atlas) de un .pack. El PNG no se decodifica
    hasta que hace falta, para que indexar un pack grande sea rápido."""

    indice: int
    nombre: str
    mascara_alpha: bool
    entradas: List[Entrada]
    offset_png: int
    largo_png: int


@dataclass
class Pack:
    """Un archivo .pack indexado (solo metadatos)."""

    ruta: Path
    version: int
    paginas: List[Pagina]
    # tileset -> lista de (indice_pagina, indice_entrada)
    por_tileset: Dict[str, List[Tuple[int, int]]] = field(default_factory=dict)


class ErrorPack(Exception):
    """Error de formato al leer un .pack."""


def _leer_entero(f, formato: str = "<i"):
    """Lee un entero empaquetado y falla con mensaje claro si está truncado."""
    datos = f.read(struct.calcsize(formato))
    if len(datos) != struct.calcsize(formato):
        raise ErrorPack("Archivo truncado al leer un entero.")
    return struct.unpack(formato, datos)[0]


def _leer_cadena(f) -> str:
    """Lee una cadena con prefijo int32 (codificación latin1, como QString::fromLatin1)."""
    largo = _leer_entero(f)
    if largo < 0 or largo > MAX_LARGO_CADENA:
        raise ErrorPack(f"Largo de cadena inválido: {largo}")
    datos = f.read(largo)
    if len(datos) != largo:
        raise ErrorPack("Archivo truncado al leer una cadena.")
    return datos.decode("latin1")


def _leer_png_offset(f, version: int, tamano_archivo: int) -> Tuple[int, int]:
    """Devuelve (offset, largo) del PNG de la página actual y deja el puntero
    justo después de esos bytes."""
    if version == 0:
        # Formato antiguo: los bytes PNG terminan con el marcador EF BE AD DE.
        # Se lee por bloques para que sea razonablemente rápido.
        marcador = b"\xef\xbe\xad\xde"
        inicio = f.tell()
        acumulado = bytearray()
        while True:
            bloque = f.read(256 * 1024)
            if not bloque:
                raise ErrorPack("Falta el terminador de página del pack v0.")
            acumulado.extend(bloque)
            pos = acumulado.find(marcador)
            if pos != -1:
                # Retrocedemos lo que sobrepasó el marcador.
                sobrante = len(acumulado) - (pos + len(marcador))
                f.seek(f.tell() - sobrante)
                return inicio, pos
        # (nunca llega aquí)
        raise ErrorPack("No se encontró el terminador de página del pack v0.")

    largo_png = _leer_entero(f)
    if largo_png <= 0 or largo_png > tamano_archivo - f.tell():
        raise ErrorPack(f"Largo de PNG inválido: {largo_png}")
    offset = f.tell()
    f.seek(largo_png, os.SEEK_CUR)
    return offset, largo_png


def indexar_pack(ruta: Path) -> Pack:
    """Lee solo la cabecera y los metadatos de un .pack; no decodifica PNG."""
    tamano_archivo = ruta.stat().st_size
    with ruta.open("rb") as f:
        magia = f.read(4)
        if magia == b"PZPK":
            version = _leer_entero(f)
            if version != 1:
                raise ErrorPack(f"Versión PZPK no soportada: {version}")
            numero_paginas = _leer_entero(f)
        else:
            # Formato legacy: los primeros 4 bytes ya son el número de páginas.
            f.seek(0)
            version = 0
            numero_paginas = _leer_entero(f)

        if numero_paginas < 0 or numero_paginas > MAX_PAGINAS:
            raise ErrorPack(f"Número de páginas inválido: {numero_paginas}")

        paginas: List[Pagina] = []
        por_tileset: Dict[str, List[Tuple[int, int]]] = collections.defaultdict(list)

        for indice_pagina in range(numero_paginas):
            nombre_pagina = _leer_cadena(f)
            numero_entradas = _leer_entero(f)
            mascara = _leer_entero(f)
            if numero_entradas < 0 or numero_entradas > MAX_ENTRADAS:
                raise ErrorPack(
                    f"Número de entradas inválido en página {nombre_pagina}: {numero_entradas}"
                )

            entradas: List[Entrada] = []
            for indice_entrada in range(numero_entradas):
                nombre = _leer_cadena(f)
                valores = struct.unpack("<8i", f.read(32))
                if len(valores) != 8:
                    raise ErrorPack("Archivo truncado en metadatos de textura.")
                x, y, w, h, ox, oy, fx, fy = valores
                # Validaciones básicas de geometría (sin decodificar el PNG aún).
                if (
                    x < 0
                    or y < 0
                    or w <= 0
                    or h <= 0
                    or ox < 0
                    or oy < 0
                    or fx <= 0
                    or fy <= 0
                    or fx > MAX_DIM_IMAGEN
                    or fy > MAX_DIM_IMAGEN
                    or fx * fy > MAX_PIXELES_IMAGEN
                    or ox + w > fx
                    or oy + h > fy
                ):
                    raise ErrorPack(
                        f"Geometría inválida en textura {nombre!r} "
                        f"(página {nombre_pagina})."
                    )
                entrada: Entrada = (nombre, x, y, w, h, ox, oy, fx, fy)
                entradas.append(entrada)

                # Asociar "<tileset>_<indice>" -> tileset.
                coincidencia = re.fullmatch(r"(.+)_(\d+)", nombre)
                if coincidencia:
                    tileset = coincidencia.group(1)
                    # El índice se guarda temporalmente en la lista; se vuelve a
                    # parsear al reconstruir para no duplicar estructuras.
                    por_tileset[tileset].append((indice_pagina, indice_entrada))

            offset_png, largo_png = _leer_png_offset(f, version, tamano_archivo)
            paginas.append(
                Pagina(
                    indice=indice_pagina,
                    nombre=nombre_pagina,
                    mascara_alpha=bool(mascara),
                    entradas=entradas,
                    offset_png=offset_png,
                    largo_png=largo_png,
                )
            )

        if f.tell() != tamano_archivo:
            raise ErrorPack(
                f"El índice termina en {f.tell()} pero el archivo mide {tamano_archivo}."
            )

    return Pack(ruta=ruta, version=version, paginas=paginas, por_tileset=dict(por_tileset))


# ---------------------------------------------------------------------------
# Catálogos de las herramientas
# ---------------------------------------------------------------------------
@dataclass
class TilesetDeclarado:
    """Entrada de config/Tilesets.txt."""

    nombre: str
    archivo: str            # valor original de "file" (p. ej. Tiles2x.pack/Fire_01)
    columnas: int
    filas: int

    @property
    def pack_sugerido(self) -> Optional[str]:
        """Nombre del .pack sugerido por el prefijo de 'file', si lo hay."""
        if "/" not in self.archivo:
            return None
        prefijo = self.archivo.split("/", 1)[0]
        return prefijo if prefijo.endswith(".pack") else prefijo + ".pack"


def leer_tilesets_txt(ruta: Path) -> Dict[str, TilesetDeclarado]:
    """Parsea los bloques 'tileset { file = ... size = columnas,filas }'."""
    texto = ruta.read_text(encoding="utf-8", errors="replace")
    declarados: Dict[str, TilesetDeclarado] = {}
    for bloque in re.findall(r"tileset\s*\{(.*?)\}", texto, re.S):
        m_file = re.search(r"^\s*file\s*=\s*([^\r\n]+)", bloque, re.M)
        m_size = re.search(r"^\s*size\s*=\s*(\d+)\s*,\s*(\d+)", bloque, re.M)
        if not (m_file and m_size):
            continue
        archivo = m_file.group(1).strip().replace("\\", "/")
        nombre = Path(archivo).name
        if nombre.lower().endswith(".png"):
            nombre = nombre[:-4]
        declarados[nombre] = TilesetDeclarado(
            nombre=nombre,
            archivo=archivo,
            columnas=int(m_size.group(1)),
            filas=int(m_size.group(2)),
        )
    return declarados


def hojas_usadas_en_catalogos(
    config_dir: Path, nombres_validos: Set[str]
) -> Dict[str, int]:
    """Busca tokens '<tileset>_<indice>' en los catálogos de reglas y devuelve
    {tileset: número de referencias}. Solo cuenta bases que existan de verdad
    en Tilesets.txt o en algún pack, para no confundir números sueltos."""
    usos: Dict[str, int] = collections.Counter()
    for nombre_archivo in ARCHIVOS_USADAS:
        ruta = config_dir / nombre_archivo
        if not ruta.exists():
            continue
        texto = ruta.read_text(encoding="utf-8", errors="replace")
        for token in re.findall(r"[A-Za-z0-9_&\-]+", texto):
            m = re.fullmatch(r"(.+)_(\d+)", token)
            if m and m.group(1) in nombres_validos:
                usos[m.group(1)] += 1
    return dict(usos)


# ---------------------------------------------------------------------------
# Extracción y reconstrucción de hojas
# ---------------------------------------------------------------------------
def _prioridad_pack(nombre_pack: str) -> Tuple[int, str]:
    """Clave de ordenación: packs conocidos primero (según el fork), luego alfabético."""
    try:
        return (PRIORIDAD_PACKS.index(nombre_pack), nombre_pack.lower())
    except ValueError:
        return (len(PRIORIDAD_PACKS), nombre_pack.lower())


def _elegir_packs(
    nombre_tileset: str,
    packs: Dict[str, Pack],
    declarado: Optional[TilesetDeclarado],
) -> List[Pack]:
    """Devuelve todos los packs que contienen texturas de un tileset, en orden
    de precedencia.

    En B42 una misma hoja puede estar repartida entre `Tiles2x.pack` y
    `Tiles2x.floor.pack` (fragmentos sin índices solapados). Por eso no basta
    con elegir un pack: hay que fusionar las texturas de todos los packs.
    Si un índice apareciera en más de un pack, gana el pack sugerido por
    Tilesets.txt y, si no, el orden de prioridad del fork.
    """
    candidatos = [
        nombre for nombre, pack in packs.items() if nombre_tileset in pack.por_tileset
    ]
    if not candidatos:
        return []

    def clave(nombre_pack: str) -> Tuple[int, Tuple[int, str]]:
        preferido = (
            declarado is not None and declarado.pack_sugerido == nombre_pack
        )
        return (0 if preferido else 1, _prioridad_pack(nombre_pack))

    candidatos.sort(key=clave)
    return [packs[nombre] for nombre in candidatos]


def _datos_tileset_combinados(
    nombre_tileset: str, fuentes: Sequence[Pack]
) -> Tuple[Dict[int, Tuple[Pack, int, Entrada]], int]:
    """Fusiona las texturas de un tileset presentes en varios packs.

    Devuelve:
      - diccionario {indice_tile: (pack, indice_pagina, entrada)}
      - número de índices duplicados encontrados entre packs (se queda el de
        mayor precedencia; en los datos reales de B42 no hay solapes).
    """
    combinado: Dict[int, Tuple[Pack, int, Entrada]] = {}
    duplicados = 0
    for pack in fuentes:
        for indice_pagina, indice_entrada in pack.por_tileset.get(nombre_tileset, []):
            entrada = pack.paginas[indice_pagina].entradas[indice_entrada]
            m = re.fullmatch(r"(.+)_(\d+)", entrada[0])
            assert m is not None  # ya se comprobó al indexar
            indice_tile = int(m.group(2))
            if indice_tile in combinado:
                duplicados += 1
                continue
            combinado[indice_tile] = (pack, indice_pagina, entrada)
    return combinado, duplicados


def _abrir_pagina(f, pagina: Pagina) -> Image.Image:
    """Lee y decodifica el PNG de una página como RGBA."""
    f.seek(pagina.offset_png)
    datos = f.read(pagina.largo_png)
    if len(datos) != pagina.largo_png:
        raise ErrorPack(f"PNG truncado en página {pagina.nombre}.")
    try:
        imagen = Image.open(io.BytesIO(datos))
        imagen.load()
    except Exception as exc:  # pragma: no cover - archivo corrupto
        raise ErrorPack(f"PNG inválido en página {pagina.nombre}: {exc}") from exc
    if imagen.width > MAX_DIM_IMAGEN or imagen.height > MAX_DIM_IMAGEN:
        raise ErrorPack(f"Dimensiones de página fuera de límite: {pagina.nombre}")
    return imagen.convert("RGBA")


def _reconstruir_tile(atlas: Image.Image, entrada: Entrada) -> Image.Image:
    """Reconstruye una textura individual en su lienzo fx x fy.

    Equivale a PackFile::extractTexture del fork: lienzo transparente del
    tamaño completo y el recorte de la página pegado en (ox, oy).
    """
    _, x, y, w, h, ox, oy, fx, fy = entrada
    if x + w > atlas.width or y + h > atlas.height:
        raise ErrorPack(
            f"La textura {entrada[0]!r} sobresale de su página de atlas "
            f"({atlas.width}x{atlas.height})."
        )
    tile = Image.new("RGBA", (fx, fy), (0, 0, 0, 0))
    recorte = atlas.crop((x, y, x + w, y + h))
    # Sobre un lienzo transparente y sin solapes, pegar sin máscara conserva
    # exactamente los píxeles RGBA del recorte (igual que dibujar sobre
    # transparente con composición source-over).
    tile.paste(recorte, (ox, oy))
    return tile


def extraer_lote(
    lote: List[Tuple[str, TilesetDeclarado, List[Pack]]],
    salida: Path,
    sobrescribir: bool,
) -> Tuple[List[dict], List[Tuple[str, str]]]:
    """Extrae un lote de hojas manteniendo poca memoria ocupada.

    Cada elemento del lote es (nombre, declarado, fuentes), donde `fuentes`
    son todos los packs que aportan tiles a esa hoja (normalmente uno, a veces
    dos: Tiles2x.pack + Tiles2x.floor.pack). Las texturas se fusionan por
    índice de tile en una sola hoja PNG.

    Devuelve (lista_resultados, lista_errores). Cada resultado incluye nombre,
    packs de origen, tamaño en píxeles, número de tiles y SHA-256 del PNG.
    """
    resultados: List[dict] = []
    errores: List[Tuple[str, str]] = []
    # hojas[nombre] = imagen, layout, fuentes, contadores...
    hojas: Dict[str, dict] = {}
    # necesidades[pack][pagina] = [(tileset, indice_tile, entrada), ...]
    necesidades: Dict[str, Dict[int, List[Tuple[str, int, Entrada]]]] = collections.defaultdict(
        lambda: collections.defaultdict(list)
    )
    # Referencia rápida a los objetos Pack usados en este lote.
    packs_del_lote: Dict[str, Pack] = {}

    # 1) Preparar el lienzo de cada hoja y agrupar las texturas por página.
    for nombre, declarado, fuentes in lote:
        try:
            combinado, duplicados = _datos_tileset_combinados(nombre, fuentes)
            if not combinado:
                errores.append((nombre, "No hay texturas en los packs indicados."))
                continue

            max_indice = max(combinado.keys())
            if max_indice >= declarado.columnas * declarado.filas:
                raise ErrorPack(
                    f"El índice {max_indice} no cabe en {declarado.columnas}x"
                    f"{declarado.filas} celdas declaradas para {nombre}."
                )

            # Tamaño de celda: el máximo fx/fy de sus texturas. Lo normal en
            # hojas de mapeo es 128x256 (2x).
            ancho_celda = max(entrada[7] for _, _, entrada in combinado.values())
            alto_celda = max(entrada[8] for _, _, entrada in combinado.values())
            ancho_hoja = declarado.columnas * ancho_celda
            alto_hoja = declarado.filas * alto_celda
            if (
                ancho_hoja > MAX_LADO_HOJA
                or alto_hoja > MAX_LADO_HOJA
                or ancho_hoja * alto_hoja > MAX_PIXELES_HOJA
            ):
                raise ErrorPack(
                    f"La hoja {nombre} sería demasiado grande: {ancho_hoja}x{alto_hoja}."
                )

            imagen = Image.new("RGBA", (ancho_hoja, alto_hoja), (0, 0, 0, 0))
            hojas[nombre] = {
                "imagen": imagen,
                "columnas": declarado.columnas,
                "filas": declarado.filas,
                "celda": (ancho_celda, alto_celda),
                "max_indice": max_indice,
                "declarado": declarado,
                "packs": [p.ruta.name for p in fuentes],
                "duplicados_entre_packs": duplicados,
                "tiles": 0,
            }

            # Cada textura va a la página del pack del que procede.
            for indice_tile, (pack, indice_pagina, entrada) in combinado.items():
                packs_del_lote[pack.ruta.name] = pack
                necesidades[pack.ruta.name][indice_pagina].append(
                    (nombre, indice_tile, entrada)
                )
        except ErrorPack as exc:
            errores.append((nombre, str(exc)))

    # 2) Recorrer cada pack una sola vez, decodificando solo las páginas usadas.
    for nombre_pack, paginas_necesarias in necesidades.items():
        pack = packs_del_lote[nombre_pack]
        with pack.ruta.open("rb") as f:
            for indice_pagina in sorted(paginas_necesarias):
                pagina = pack.paginas[indice_pagina]
                try:
                    atlas = _abrir_pagina(f, pagina)
                except ErrorPack as exc:
                    for nombre, _, _ in paginas_necesarias[indice_pagina]:
                        errores.append((nombre, str(exc)))
                        if nombre in hojas:
                            hojas[nombre]["fallo"] = str(exc)
                    continue

                for nombre, indice_tile, entrada in paginas_necesarias[indice_pagina]:
                    if nombre not in hojas:
                        continue
                    info = hojas[nombre]
                    try:
                        tile = _reconstruir_tile(atlas, entrada)
                    except ErrorPack as exc:
                        errores.append((nombre, str(exc)))
                        # Marcar la hoja como fallida para no escribirla a medias.
                        info["fallo"] = str(exc)
                        continue
                    ancho_celda, alto_celda = info["celda"]
                    columna = indice_tile % info["columnas"]
                    fila = indice_tile // info["columnas"]
                    info["imagen"].paste(
                        tile, (columna * ancho_celda, fila * alto_celda)
                    )
                    info["tiles"] += 1
                # Liberar el atlas explícitamente antes de la siguiente página.
                del atlas

    # 3) Guardar cada hoja terminada.
    for nombre, info in sorted(hojas.items()):
        if info.get("fallo"):
            continue
        destino = salida / f"{nombre}.png"
        if destino.exists() and not sobrescribir:
            resultados.append(
                {
                    "tileset": nombre,
                    "estado": "omitida_por_existir",
                    "ruta": str(destino),
                }
            )
            continue
        imagen: Image.Image = info["imagen"]
        # Guardado atómico: primero a .tmp y luego se reemplaza.
        temporal = destino.with_suffix(".png.tmp")
        imagen.save(temporal, format="PNG", compress_level=6)
        os.replace(temporal, destino)
        sha256 = hashlib.sha256(destino.read_bytes()).hexdigest()
        declarado: TilesetDeclarado = info["declarado"]
        resultados.append(
            {
                "tileset": nombre,
                "estado": "ok",
                "packs": info["packs"],
                "duplicados_entre_packs": info["duplicados_entre_packs"],
                "archivo": str(destino),
                "ancho": imagen.width,
                "alto": imagen.height,
                "columnas": declarado.columnas,
                "filas": declarado.filas,
                "celda": list(info["celda"]),
                "max_indice": info["max_indice"],
                "tiles": info["tiles"],
                "sha256": sha256,
            }
        )
        del info["imagen"]

    return resultados, errores


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Extrae tilesheets PNG de los .pack del juego a Tiles/2x para "
            "TileZed/WorldEd (proyecto MegaPlaza)."
        )
    )
    parser.add_argument(
        "--juego",
        type=Path,
        default=RUTA_JUEGO_DEFECTO,
        help="Carpeta de instalación de Project Zomboid.",
    )
    parser.add_argument(
        "--herramientas",
        type=Path,
        default=RUTA_HERRAMIENTAS_DEFECTO,
        help="Carpeta de PZ_Mapping_Tools (contiene config/ y Tiles/).",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=None,
        help="Carpeta de salida (por defecto <herramientas>/Tiles/2x).",
    )
    parser.add_argument(
        "--seleccion",
        choices=["usadas", "todas", "lista"],
        default="usadas",
        help=(
            "usadas = hojas referenciadas por Rules/Blends/Curbs/Edges/Fences/Roads; "
            "todas = todas las de Tilesets.txt; lista = las de --hojas."
        ),
    )
    parser.add_argument(
        "--hojas",
        default="",
        help="Lista separada por comas cuando --seleccion lista (p. ej. trash_01,boulders).",
    )
    parser.add_argument(
        "--lote",
        type=int,
        default=12,
        help="Cuántas hojas se mantienen en memoria a la vez (por defecto 12).",
    )
    parser.add_argument(
        "--sobrescribir",
        action="store_true",
        help="Sobrescribe PNG existentes en la salida (por defecto se omiten).",
    )
    parser.add_argument(
        "--listar",
        action="store_true",
        help="Solo analiza e imprime el plan; no escribe archivos.",
    )
    parser.add_argument(
        "--manifiesto",
        type=Path,
        default=None,
        help="Ruta del manifiesto JSON (por defecto <salida>/_manifiesto_extraccion.json).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    # Evitar problemas de codificación en consolas Windows con cp1252.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    args = construir_parser().parse_args(argv)

    juego: Path = args.juego
    herramientas: Path = args.herramientas
    dir_packs = juego / "media" / "texturepacks"
    dir_config = herramientas / "config"
    ruta_tilesets = dir_config / "Tilesets.txt"
    salida: Path = args.salida if args.salida is not None else herramientas / "Tiles" / "2x"

    if not dir_packs.is_dir():
        print(f"ERROR: no existe la carpeta de packs: {dir_packs}", file=sys.stderr)
        return 2
    if not ruta_tilesets.is_file():
        print(f"ERROR: no existe {ruta_tilesets}", file=sys.stderr)
        return 2

    print(f"Juego:        {juego}")
    print(f"Herramientas: {herramientas}")
    print(f"Salida:       {salida}")
    print()

    # 1) Leer catálogo Tilesets.txt.
    declarados = leer_tilesets_txt(ruta_tilesets)
    print(f"Tilesets declarados en Tilesets.txt: {len(declarados)}")

    # 2) Indexar todos los .pack de la carpeta de texturas.
    packs: Dict[str, Pack] = {}
    for ruta_pack in sorted(dir_packs.glob("*.pack")):
        try:
            pack = indexar_pack(ruta_pack)
        except ErrorPack as exc:
            print(f"  AVISO: no se pudo indexar {ruta_pack.name}: {exc}")
            continue
        packs[ruta_pack.name] = pack
        print(
            f"  {ruta_pack.name:<30} v{pack.version} "
            f"páginas={len(pack.paginas):<4} tilesets={len(pack.por_tileset)}"
        )

    nombres_en_packs: Set[str] = set()
    for pack in packs.values():
        nombres_en_packs.update(pack.por_tileset.keys())
    nombres_validos = set(declarados.keys()) | nombres_en_packs
    print()

    # 3) Decidir qué hojas extraer.
    usos = hojas_usadas_en_catalogos(dir_config, nombres_validos)
    if args.seleccion == "usadas":
        pedidas = sorted(usos.keys())
        print(f"Hojas referenciadas por {', '.join(ARCHIVOS_USADAS)}: {len(pedidas)}")
    elif args.seleccion == "todas":
        pedidas = sorted(set(declarados.keys()) | nombres_en_packs)
        print(f"Hojas a extraer (todas): {len(pedidas)}")
    else:
        pedidas = [h.strip() for h in args.hojas.split(",") if h.strip()]
        print(f"Hojas pedidas en --hojas: {len(pedidas)}")

    # 4) Resolver qué packs aportan texturas a cada hoja y preparar el plan.
    plan: List[Tuple[str, TilesetDeclarado, List[Pack]]] = []
    faltantes: List[str] = []
    for nombre in pedidas:
        declarado = declarados.get(nombre)
        fuentes = _elegir_packs(nombre, packs, declarado)
        if not fuentes:
            faltantes.append(nombre)
            continue
        combinado, _ = _datos_tileset_combinados(nombre, fuentes)
        if not combinado:
            faltantes.append(nombre)
            continue
        if declarado is None:
            # Tileset presente en un pack pero ausente de Tilesets.txt:
            # se calcula un tamaño 8 columnas x filas necesarias.
            max_indice = max(combinado.keys())
            columnas = 8
            declarado = TilesetDeclarado(
                nombre=nombre,
                archivo=f"{fuentes[0].ruta.name}/{nombre}",
                columnas=columnas,
                filas=max_indice // columnas + 1,
            )
        plan.append((nombre, declarado, fuentes))

    # Resumen del plan antes de extraer.
    print()
    print(f"Plan: {len(plan)} hojas extraíbles, {len(faltantes)} sin texturas en los packs.")
    for nombre, declarado, fuentes in plan:
        combinado, duplicados = _datos_tileset_combinados(nombre, fuentes)
        max_indice = max(combinado.keys())
        origen = " + ".join(p.ruta.name for p in fuentes)
        if (
            declarado.pack_sugerido
            and declarado.pack_sugerido not in {p.ruta.name for p in fuentes}
        ):
            origen += f" (Tilesets.txt decía {declarado.pack_sugerido})"
        ref = f" usos={usos.get(nombre, 0)}" if usos.get(nombre) else ""
        dup = f" [DUPLICADOS ENTRE PACKS: {duplicados}]" if duplicados else ""
        print(
            f"  {nombre:<42} {declarado.columnas:>2}x{declarado.filas:<3} "
            f"tiles={len(combinado):<4} max={max_indice:<4} <- {origen}{ref}{dup}"
        )
    if faltantes:
        print()
        print("Sin texturas en los packs instalados del juego:")
        for nombre in faltantes:
            print(f"  - {nombre}")

    if args.listar:
        print()
        print("(--listar: no se escribió ningún archivo)")
        return 0 if not faltantes else 1

    if not plan:
        print("No hay nada que extraer.")
        return 1

    # 5) Extraer en lotes para no cargar todas las hojas en memoria.
    salida.mkdir(parents=True, exist_ok=True)
    ruta_manifiesto = (
        args.manifiesto
        if args.manifiesto is not None
        else salida / "_manifiesto_extraccion.json"
    )

    tamano_lote = max(1, args.lote)
    todos_resultados: List[dict] = []
    todos_errores: List[Tuple[str, str]] = []
    inicio = time.time()

    for pos in range(0, len(plan), tamano_lote):
        lote = plan[pos : pos + tamano_lote]
        print()
        print(
            f"Extrayendo lote {pos // tamano_lote + 1} "
            f"({pos + 1}-{min(pos + len(lote), len(plan))} de {len(plan)})..."
        )
        resultados, errores = extraer_lote(lote, salida, args.sobrescribir)
        todos_resultados.extend(resultados)
        todos_errores.extend(errores)
        for r in resultados:
            if r["estado"] == "ok":
                print(
                    f"  OK {r['tileset']:<42} {r['ancho']}x{r['alto']} "
                    f"celda={r['celda'][0]}x{r['celda'][1]} tiles={r['tiles']} "
                    f"({', '.join(r['packs'])})"
                )
            else:
                print(f"  OMITIDA {r['tileset']} (ya existía; usar --sobrescribir)")
        for nombre, mensaje in errores:
            print(f"  ERROR {nombre}: {mensaje}", file=sys.stderr)

    duracion = time.time() - inicio
    print()
    print(
        f"Terminado en {duracion:.1f} s: "
        f"{sum(1 for r in todos_resultados if r['estado'] == 'ok')} hojas escritas, "
        f"{len(todos_errores)} errores, {len(faltantes)} sin texturas."
    )

    # 6) Manifiesto JSON con trazabilidad (origen, tamaños, SHA-256).
    manifiesto = {
        "generado_por": "megaplaza/scripts/extraer_tilesheets.py",
        "fecha_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "juego": str(juego),
        "herramientas": str(herramientas),
        "seleccion": args.seleccion,
        "catalogo": str(ruta_tilesets),
        "packs_indexados": {
            nombre: {
                "version": p.version,
                "paginas": len(p.paginas),
                "tilesets": len(p.por_tileset),
            }
            for nombre, p in sorted(packs.items())
        },
        "resultados": todos_resultados,
        "faltantes": faltantes,
        "errores": [{"tileset": n, "error": m} for n, m in todos_errores],
    }
    ruta_manifiesto.parent.mkdir(parents=True, exist_ok=True)
    ruta_manifiesto.write_text(
        json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Manifiesto: {ruta_manifiesto}")

    # Código de salida: 0 si todo lo pedido se extrajo u omitió sin errores;
    # 1 si hubo errores o faltantes (útil para scripts de comprobación).
    hubo_problemas = bool(todos_errores) or bool(faltantes)
    return 1 if hubo_problemas else 0


if __name__ == "__main__":
    raise SystemExit(main())
