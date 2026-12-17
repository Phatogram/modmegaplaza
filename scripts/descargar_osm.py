"""Paso 2 - Descarga de OpenStreetMap para el mapa Megaplaza (Project Zomboid B42).

Que hace:
  1. Ubica Megaplaza en OSM (o usa el centro que le pases con --centro).
  2. Calcula una rejilla de N x N celdas B42 (256 x 256 tiles, 1 tile ~ 1 m) centrada ahi.
  3. Descarga por Overpass API: calles, edificios, areas verdes, usos de suelo, paraderos,
     comercios, arboles, etc. de esa zona (+ un margen para no cortar calles en el borde).
  4. Guarda en datos/:
       zona.json         centro, bbox, rejilla y fecha  -> lo leen los scripts de los pasos siguientes
       osm_raw.json      respuesta cruda de Overpass (fuente de verdad, no editar)
       osm_zona.geojson  lo mismo en GeoJSON, para verlo en QGIS o https://geojson.io
       resumen.md        conteos, avenidas, densidad de edificios por celda y huecos de datos

Solo usa la libreria estandar de Python (no instala nada).

Uso (desde D:\\mod\\megaplaza):
  python scripts\\descargar_osm.py                       # 3x3 celdas centradas en Megaplaza
  python scripts\\descargar_osm.py --celdas 1            # solo una celda (pruebas)
  python scripts\\descargar_osm.py --centro -11.99,-77.06 # centro manual (lat,lon)
  python scripts\\descargar_osm.py --forzar               # re-descargar aunque ya exista

Datos (c) colaboradores de OpenStreetMap, licencia ODbL 1.0 - ver ATRIBUCION.md
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"

CELDA_TILES = 256          # B42: 256x256 tiles por celda (B41 era 300x300)
METROS_POR_TILE = 1.0      # escala 1:1
MARGEN_M = 80              # margen extra alrededor de la rejilla para no cortar calles

# Servidores Overpass publicos; si uno falla se prueba el siguiente.
OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "pz-map-tools/0.1 (python-urllib)"

# Zona de busqueda de Megaplaza (Independencia / Los Olivos, Lima Norte): sur,oeste,norte,este
BUSQUEDA_LIMA_NORTE = (-12.03, -77.10, -11.95, -77.02)

M_POR_GRADO_LAT = 110_540.0
M_POR_GRADO_LON_ECUADOR = 111_320.0


# --------------------------------------------------------------------------- red

def overpass(query: str, timeout: int = 300) -> dict:
    """Envia una consulta a Overpass con reintentos y servidores alternativos."""
    data = urllib.parse.urlencode({"data": query}).encode()
    ultimo_error = None
    for url in OVERPASS:
        for intento in range(3):
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    cuerpo = resp.read().decode("utf-8", errors="replace")
                try:
                    return json.loads(cuerpo)
                except json.JSONDecodeError:  # algunos servidores devuelven HTML de error con HTTP 200
                    ultimo_error = f"{url} -> respuesta no JSON: {cuerpo[:120]!r}"
                    time.sleep(10)
                    continue
            except urllib.error.HTTPError as e:
                ultimo_error = f"{url} -> HTTP {e.code}"
                if e.code in (429, 502, 503, 504):        # ocupado: esperar y reintentar
                    espera = 15 * (intento + 1)
                    print(f"  servidor ocupado ({e.code}), reintento en {espera}s...")
                    time.sleep(espera)
                    continue
                break
            except (urllib.error.URLError, TimeoutError) as e:
                ultimo_error = f"{url} -> {e}"
                time.sleep(5)
        print(f"  fallo {ultimo_error}; probando otro servidor...")
    sys.exit(f"ERROR: Overpass no respondio. Ultimo error: {ultimo_error}")


# ------------------------------------------------------------------- geometria

def area_m2(anillo: list[tuple[float, float]]) -> float:
    """Area aproximada (m2) de un anillo lat/lon con la formula del trapecio."""
    if len(anillo) < 3:
        return 0.0
    lat0 = sum(p[0] for p in anillo) / len(anillo)
    kx = M_POR_GRADO_LON_ECUADOR * math.cos(math.radians(lat0))
    pts = [(lon * kx, lat * M_POR_GRADO_LAT) for lat, lon in anillo]
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))
    return abs(s) / 2


def centroide(anillo: list[tuple[float, float]]) -> tuple[float, float]:
    return (sum(p[0] for p in anillo) / len(anillo), sum(p[1] for p in anillo) / len(anillo))


def longitud_m(puntos: list[tuple[float, float]]) -> float:
    total = 0.0
    for (la1, lo1), (la2, lo2) in zip(puntos, puntos[1:]):
        kx = M_POR_GRADO_LON_ECUADOR * math.cos(math.radians((la1 + la2) / 2))
        total += math.hypot((lo2 - lo1) * kx, (la2 - la1) * M_POR_GRADO_LAT)
    return total


def anillos_de(el: dict) -> list[list[tuple[float, float]]]:
    """Anillos exteriores de un way cerrado o de una relacion multipolygon (une tramos sueltos)."""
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


# ------------------------------------------------------------------ pasos

def ubicar_megaplaza() -> tuple[float, float, str]:
    s, w, n, e = BUSQUEDA_LIMA_NORTE
    q = f"""
    [out:json][timeout:90];
    (
      way["name"~"mega ?plaza",i]["shop"="mall"]({s},{w},{n},{e});
      relation["name"~"mega ?plaza",i]["shop"="mall"]({s},{w},{n},{e});
      way["name"~"mega ?plaza",i]["building"]({s},{w},{n},{e});
      way["name"~"mega ?plaza",i]["landuse"]({s},{w},{n},{e});
    );
    out geom tags;
    """
    print("Buscando Megaplaza en OSM...")
    candidatos = []
    for el in overpass(q).get("elements", []):
        for anillo in anillos_de(el):
            candidatos.append((area_m2(anillo), anillo, el))
    if not candidatos:
        sys.exit("No encontre Megaplaza en OSM. Pasa el centro a mano: --centro lat,lon")
    area, anillo, el = max(candidatos, key=lambda c: c[0])
    lat, lon = centroide(anillo)
    nombre = el.get("tags", {}).get("name", "?")
    print(f"  encontrado: '{nombre}' ({el['type']}/{el['id']}), ~{area / 10_000:.1f} ha, centro {lat:.6f},{lon:.6f}")
    return lat, lon, f"{nombre} ({el['type']}/{el['id']}, ~{area / 10_000:.1f} ha)"


def calcular_zona(lat: float, lon: float, celdas: int) -> dict:
    lado_m = celdas * CELDA_TILES * METROS_POR_TILE
    kx = M_POR_GRADO_LON_ECUADOR * math.cos(math.radians(lat))
    medio_lat = (lado_m / 2) / M_POR_GRADO_LAT
    medio_lon = (lado_m / 2) / kx
    rejilla = {"sur": lat - medio_lat, "oeste": lon - medio_lon, "norte": lat + medio_lat, "este": lon + medio_lon}
    m_lat, m_lon = MARGEN_M / M_POR_GRADO_LAT, MARGEN_M / kx
    descarga = {"sur": rejilla["sur"] - m_lat, "oeste": rejilla["oeste"] - m_lon,
                "norte": rejilla["norte"] + m_lat, "este": rejilla["este"] + m_lon}
    return {
        "centro": {"lat": lat, "lon": lon},
        "celdas": celdas,
        "celda_tiles": CELDA_TILES,
        "metros_por_tile": METROS_POR_TILE,
        "lado_m": lado_m,
        "rejilla_bbox": rejilla,     # area exacta que se convertira en celdas
        "descarga_bbox": descarga,   # rejilla + margen
    }


def consulta_principal(b: dict) -> str:
    bbox = f"{b['sur']},{b['oeste']},{b['norte']},{b['este']}"
    return f"""
    [out:json][timeout:280][maxsize:536870912][bbox:{bbox}];
    (
      way["highway"];
      way["building"]; relation["building"]; way["building:part"];
      way["landuse"]; relation["landuse"];
      way["leisure"]; relation["leisure"];
      way["natural"]; relation["natural"];
      way["amenity"]; relation["amenity"];
      way["shop"]; way["office"]; way["tourism"];
      way["barrier"]; way["railway"]; way["waterway"]; way["man_made"];
      way["public_transport"]; way["area:highway"];
      node["highway"~"^(bus_stop|traffic_signals|crossing|street_lamp|stop)$"];
      node["public_transport"];
      node["amenity"]; node["shop"]; node["office"]; node["tourism"]; node["craft"];
      node["natural"="tree"];
      node["entrance"];
    );
    out geom;
    """


def a_geojson(elementos: list[dict]) -> dict:
    feats = []
    for el in elementos:
        props = {"osm_id": f"{el['type']}/{el['id']}", **el.get("tags", {})}
        if el["type"] == "node":
            geom = {"type": "Point", "coordinates": [el["lon"], el["lat"]]}
        else:
            anillos = anillos_de(el)
            tags = el.get("tags", {})
            # Un way cerrado es area salvo que sea una via (rotondas), a menos que diga area=yes.
            es_area = el["type"] == "relation" or ("highway" not in tags or tags.get("area") == "yes")
            if anillos and es_area:
                coords = [[[lo, la] for la, lo in a] for a in anillos]
                geom = ({"type": "Polygon", "coordinates": coords[:1]} if len(coords) == 1
                        else {"type": "MultiPolygon", "coordinates": [[c] for c in coords]})
            elif el.get("geometry"):
                geom = {"type": "LineString", "coordinates": [[g["lon"], g["lat"]] for g in el["geometry"]]}
            else:
                continue
        feats.append({"type": "Feature", "properties": props, "geometry": geom})
    return {"type": "FeatureCollection", "features": feats}


def resumen(zona: dict, elementos: list[dict], fuente_centro: str) -> str:
    r = zona["rejilla_bbox"]
    kx = M_POR_GRADO_LON_ECUADOR * math.cos(math.radians(zona["centro"]["lat"]))
    n = zona["celdas"]
    densidad = [[0] * n for _ in range(n)]

    edificios, con_pisos, con_nombre, area_edif = 0, 0, 0, 0.0
    tipos_edif: dict[str, int] = {}
    vias_km: dict[str, float] = {}
    avenidas: dict[str, float] = {}
    verdes, paraderos, comercios, arboles, sin_tipo = 0, 0, 0, 0, 0

    for el in elementos:
        t = el.get("tags", {})
        if "building" in t:
            for anillo in anillos_de(el):
                la, lo = centroide(anillo)
                x = (lo - r["oeste"]) * kx / CELDA_TILES
                y = (r["norte"] - la) * M_POR_GRADO_LAT / CELDA_TILES
                if not (0 <= x < n and 0 <= y < n):
                    continue  # en el margen
                edificios += 1
                densidad[int(y)][int(x)] += 1
                area_edif += area_m2(anillo)
                con_pisos += "building:levels" in t
                con_nombre += "name" in t
                tipos_edif[t["building"]] = tipos_edif.get(t["building"], 0) + 1
                sin_tipo += t["building"] == "yes"
        elif "highway" in t and el["type"] == "way" and el.get("geometry"):
            km = longitud_m([(g["lat"], g["lon"]) for g in el["geometry"]]) / 1000
            vias_km[t["highway"]] = vias_km.get(t["highway"], 0) + km
            if t.get("name") and t["highway"] in ("motorway", "trunk", "primary", "secondary", "tertiary"):
                avenidas[t["name"]] = avenidas.get(t["name"], 0) + km
        if t.get("leisure") in ("park", "garden", "pitch", "playground") or t.get("landuse") in ("grass", "recreation_ground"):
            verdes += 1
        if t.get("highway") == "bus_stop" or t.get("public_transport") in ("platform", "stop_position"):
            paraderos += 1
        if el["type"] == "node" and (t.get("shop") or t.get("amenity")):
            comercios += 1
        if t.get("natural") == "tree":
            arboles += 1

    lineas = [
        "# Resumen de datos OSM - zona Megaplaza",
        "",
        f"- Descargado: {zona['descargado_utc']}",
        f"- Centro: {zona['centro']['lat']:.6f}, {zona['centro']['lon']:.6f} - {fuente_centro}",
        f"- Rejilla: {n}x{n} celdas de {CELDA_TILES} tiles = {zona['lado_m']:.0f} x {zona['lado_m']:.0f} m",
        f"- Elementos descargados (incluye margen de {MARGEN_M} m): {len(elementos)}",
        "",
        "## Edificios (dentro de la rejilla)",
        f"- Total: **{edificios}**  |  area construida: {area_edif / 10_000:.1f} ha",
        f"- Con numero de pisos (building:levels): {con_pisos} ({100 * con_pisos / max(edificios, 1):.0f} %)",
        f"- Con nombre: {con_nombre}",
        f"- Sin tipo (building=yes): {sin_tipo} ({100 * sin_tipo / max(edificios, 1):.0f} %)",
        "- Tipos: " + ", ".join(f"{k} {v}" for k, v in sorted(tipos_edif.items(), key=lambda kv: -kv[1])[:12]),
        "",
        "### Edificios por celda (fila 0 = norte, columna 0 = oeste)",
        "",
        "| fila \\ col | " + " | ".join(str(c) for c in range(n)) + " |",
        "|---|" + "---|" * n,
        *[f"| {f} | " + " | ".join(str(v) for v in densidad[f]) + " |" for f in range(n)],
        "",
        "## Vias (km, incluye margen)",
        *[f"- {k}: {v:.2f}" for k, v in sorted(vias_km.items(), key=lambda kv: -kv[1])],
        "",
        "## Avenidas principales con nombre",
        *([f"- {k} ({v:.2f} km)" for k, v in sorted(avenidas.items(), key=lambda kv: -kv[1])] or ["- (ninguna)"]),
        "",
        "## Otros",
        f"- Areas verdes / parques: {verdes}",
        f"- Paraderos de bus: {paraderos}",
        f"- Comercios y servicios (puntos): {comercios}",
        f"- Arboles individuales: {arboles}",
        "",
        "## Huecos probables",
    ]
    huecos = []
    if edificios and sin_tipo / edificios > 0.5:
        huecos.append("- Mas de la mitad de edificios sin tipo: la categoria (casa/tienda) se decidira con fotos.")
    if edificios and con_pisos / edificios < 0.2:
        huecos.append("- Casi no hay numero de pisos: definirlos con Mapillary / vista de calle.")
    if paraderos < 5:
        huecos.append("- Pocos paraderos mapeados: marcarlos a mano en TileZed.")
    vacias = sum(1 for fila in densidad for v in fila if v < 10)
    if vacias:
        huecos.append(f"- {vacias} celda(s) con menos de 10 edificios: revisar si es real (pistas/parque) o falta mapear.")
    lineas += huecos or ["- Ninguno evidente."]
    lineas += ["", "Datos (c) colaboradores de OpenStreetMap - ODbL 1.0 - https://www.openstreetmap.org/copyright", ""]
    return "\n".join(lineas)


def main() -> None:
    ap = argparse.ArgumentParser(description="Descarga OSM para el mapa Megaplaza (PZ B42)")
    ap.add_argument("--celdas", type=int, default=3, help="lado de la rejilla en celdas (defecto 3)")
    ap.add_argument("--centro", help="lat,lon del centro; si se omite se ubica Megaplaza")
    ap.add_argument("--forzar", action="store_true", help="re-descargar aunque exista osm_raw.json")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # tildes en la consola de Windows

    DATOS.mkdir(parents=True, exist_ok=True)
    raw_path = DATOS / "osm_raw.json"
    if raw_path.exists() and not a.forzar:
        sys.exit(f"Ya existe {raw_path}. Usa --forzar para volver a descargar.")

    if a.centro:
        lat, lon = (float(v) for v in a.centro.split(","))
        fuente = "centro manual"
    else:
        lat, lon, fuente = ubicar_megaplaza()

    zona = calcular_zona(lat, lon, a.celdas)
    b = zona["descarga_bbox"]
    print(f"Descargando {a.celdas}x{a.celdas} celdas ({zona['lado_m']:.0f} m de lado + margen)...")
    datos = overpass(consulta_principal(b))
    elementos = datos.get("elements", [])
    if datos.get("remark"):
        print(f"  aviso de Overpass: {datos['remark']}")

    zona["descargado_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    zona["fuente_centro"] = fuente
    zona["osm_timestamp"] = datos.get("osm3s", {}).get("timestamp_osm_base")
    zona["licencia"] = "Datos (c) colaboradores de OpenStreetMap, ODbL 1.0"

    raw_path.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    (DATOS / "zona.json").write_text(json.dumps(zona, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATOS / "osm_zona.geojson").write_text(json.dumps(a_geojson(elementos), ensure_ascii=False), encoding="utf-8")
    texto = resumen(zona, elementos, fuente)
    (DATOS / "resumen.md").write_text(texto, encoding="utf-8")

    print(f"OK: {len(elementos)} elementos -> {DATOS}")
    print(texto)


if __name__ == "__main__":
    main()
