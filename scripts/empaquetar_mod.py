"""Paso 5 (version minima) - Empaqueta proyecto/lots como mod de mapa para PZ B42.

Uso:
  python scripts\\empaquetar_mod.py              # crea mod\\MegaPlazaLima
  python scripts\\empaquetar_mod.py --instalar   # ademas lo copia a C:\\Users\\<tu>\\Zomboid\\mods

Estructura B42 (nombres comprobados en projectzomboid.jar de 42.23):
  MegaPlazaLima/common/media/maps/<mapa>/   map.info, spawnpoints.lua y los lots
  MegaPlazaLima/42/mod.info                 metadatos para Build 42
Los tutoriales de B41 ponen mod.info y media/ en la raiz y usan worldX/worldY: no sirve aqui.
"""
import argparse
import re
import shutil
import struct
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
LOTS = RAIZ / "proyecto" / "lots"
MOD_ID = "MegaPlazaLima"
MAPA = "MegaPlaza Lima Norte"
CELDA = 256                 # tiles por lado de celda en B42
ORIGEN = (0, 0)             # World Origin usado en Generate Lots (en celdas)
CELDA_SPAWN = (1, 1)        # celda (col, fila) donde aparece el jugador

# Sin linea "lots=": el mapa no se apoya en Muldraugh, es un mundo independiente.
MAP_INFO = f"""title={MAPA}
description=Zona de MegaPlaza Lima Norte, Independencia, Lima. Prueba: terreno y cascos de edificios. Datos de calles: (c) colaboradores de OpenStreetMap, ODbL.
fixed2x=true
"""

MOD_INFO = f"""name={MAPA} (prueba)
id={MOD_ID}
description=Mapa de MegaPlaza Lima Norte en desarrollo. Datos: (c) colaboradores de OpenStreetMap (ODbL).
versionMin=42.0.0
modversion=0.0.2
"""


def buscar_spawn() -> tuple[int, int]:
    """Casilla mas cercana al centro de la celda con 9x9 pixeles iguales y sin vegetacion."""
    c, f = CELDA_SPAWN
    base = Image.open(RAIZ / "salida" / f"celda_{c}_{f}_base.png").convert("RGB")
    veg = Image.open(RAIZ / "salida" / f"celda_{c}_{f}_veg.png").convert("RGB")
    # Mascara de edificios de generar_edificios.py (todo el mapa): no aparecer dentro de uno
    ruta = RAIZ / "proyecto" / "edificios" / "ocupado.png"
    ocupado = (Image.open(ruta).crop((c * CELDA, f * CELDA, (c + 1) * CELDA, (f + 1) * CELDA))
               if ruta.exists() else Image.new("L", (CELDA, CELDA), 0))
    m = CELDA // 2
    candidatas = sorted(((x, y) for x in range(8, CELDA - 8) for y in range(8, CELDA - 8)),
                        key=lambda p: (p[0] - m) ** 2 + (p[1] - m) ** 2)
    for x, y in candidatas:
        caja = (x - 4, y - 4, x + 5, y + 5)
        if not ocupado.crop(caja).getbbox() and len(base.crop(caja).getcolors()) == 1 and veg.crop(caja).getcolors() == [(81, (0, 0, 0))]:
            print(f"spawn: pixel {x},{y} de la celda; color de terreno {base.getpixel((x, y))}")
            return (ORIGEN[0] + c) * CELDA + x, (ORIGEN[1] + f) * CELDA + y
    raise SystemExit("No hay ninguna zona despejada para el spawn")


def comprobar_lots() -> list[Path]:
    """Cada .lotheader debe venir con su .lotpack y su chunkdata, con cabecera valida."""
    archivos = []
    for h in sorted(LOTS.glob("*.lotheader")):
        if not re.fullmatch(r"-?\d+_-?\d+", h.stem):
            raise SystemExit(f"Nombre inesperado: {h.name}")
        p, c = LOTS / f"world_{h.stem}.lotpack", LOTS / f"chunkdata_{h.stem}.bin"
        if not (p.exists() and c.exists()):
            raise SystemExit(f"Celda {h.stem} incompleta: vuelve a ejecutar Generate Lots")
        if h.read_bytes()[:4] != b"LOTH" or p.read_bytes()[:4] != b"LOTP":
            raise SystemExit(f"Celda {h.stem}: no tiene formato B42 (LOTH/LOTP)")
        if struct.unpack_from("<i", p.read_bytes(), 8)[0] != 1024:
            raise SystemExit(f"Celda {h.stem}: se esperaban 1024 chunks (32x32)")
        archivos += [h, p, c]
    if not archivos:
        raise SystemExit(f"No hay lots en {LOTS}")
    return archivos


def main() -> None:
    ap = argparse.ArgumentParser(description="Empaqueta el mapa como mod de PZ B42")
    ap.add_argument("--instalar", action="store_true", help="copiar a Zomboid/mods")
    args = ap.parse_args()

    lots = comprobar_lots()
    sx, sy = buscar_spawn()
    destino = RAIZ / "mod" / MOD_ID
    if destino.exists():
        shutil.rmtree(destino)          # carpeta generada: se rehace entera
    mapa = destino / "common" / "media" / "maps" / MAPA
    mapa.mkdir(parents=True)
    (destino / "42").mkdir()
    (destino / "42" / "mod.info").write_text(MOD_INFO, encoding="utf-8", newline="\n")
    (mapa / "map.info").write_text(MAP_INFO, encoding="utf-8", newline="\n")
    # "unemployed" basta: varios mapas vanilla (p. ej. March Ridge) solo definen esa clave.
    (mapa / "spawnpoints.lua").write_text(
        "function SpawnPoints()\n  return {\n    unemployed = {\n"
        f"      {{ posX = {sx}, posY = {sy}, posZ = 0 }},\n    }}\n  }}\nend\n",
        encoding="utf-8", newline="\n")
    for a in lots:
        shutil.copy2(a, mapa / a.name)
    print(f"mod creado: {destino} ({len(lots) // 3} celda/s, spawn {sx},{sy})")

    if args.instalar:
        inst = Path.home() / "Zomboid" / "mods" / MOD_ID
        if inst.exists():
            info = inst / "42" / "mod.info"
            if not info.exists() or f"id={MOD_ID}" not in info.read_text(encoding="utf-8"):
                raise SystemExit(f"{inst} existe y no parece este mod: no lo toco")
            shutil.rmtree(inst)
        shutil.copytree(destino, inst)
        print(f"instalado en: {inst}")


if __name__ == "__main__":
    main()
