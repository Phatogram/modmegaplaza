"""Paso 2 (opcional) - Inventario de fotos de Mapillary en la zona del mapa.

No descarga fotos: genera una lista con enlaces para abrirlas en el navegador mientras
construyes cada edificio en TileZed. Asi no guardas ni redistribuyes imagenes ajenas.

Requisitos:
  - Haber corrido antes scripts\\descargar_osm.py (lee datos\\zona.json).
  - Un token gratuito de Mapillary (cliente de desarrollador): https://www.mapillary.com/dashboard/developers
    Guardalo como variable de entorno; NUNCA lo escribas dentro del codigo ni lo subas al mod:
        PowerShell:  $env:MAPILLARY_TOKEN = "MLY|..."      (solo para esa ventana)

Uso (desde D:\\mod\\megaplaza):
  python scripts\\mapillary_fotos.py

Salida en datos\\:
  mapillary_fotos.csv   id, celda, fecha, lat, lon, direccion de camara, panoramica, enlace
  mapillary_resumen.md  cuantas fotos hay por celda y de que fecha es la mas reciente

Las fotos de Mapillary tienen licencia CC BY-SA 4.0 (ver ATRIBUCION.md).
"""

from __future__ import annotations

import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
API = "https://graph.mapillary.com/images"
CAMPOS = "id,captured_at,compass_angle,geometry,is_pano,sequence"
SUBDIVISION = 2   # cada celda se consulta en 2x2 trozos (la API limita resultados por consulta)


def consultar(token: str, oeste: float, sur: float, este: float, norte: float) -> list[dict]:
    params = urllib.parse.urlencode({"bbox": f"{oeste},{sur},{este},{norte}", "fields": CAMPOS, "limit": 2000})
    req = urllib.request.Request(f"{API}?{params}", headers={"Authorization": f"OAuth {token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8")).get("data", [])
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            sys.exit("Token de Mapillary invalido o sin permisos. Revisa MAPILLARY_TOKEN.")
        print(f"  aviso: HTTP {e.code} en un trozo, se omite")
        return []


def main() -> None:
    token = os.environ.get("MAPILLARY_TOKEN")
    if not token:
        sys.exit("Falta la variable de entorno MAPILLARY_TOKEN (ver instrucciones al inicio del script).")
    zona_path = DATOS / "zona.json"
    if not zona_path.exists():
        sys.exit("Primero ejecuta scripts\\descargar_osm.py")
    zona = json.loads(zona_path.read_text(encoding="utf-8"))
    r, n = zona["rejilla_bbox"], zona["celdas"]
    paso_lat = (r["norte"] - r["sur"]) / (n * SUBDIVISION)
    paso_lon = (r["este"] - r["oeste"]) / (n * SUBDIVISION)

    fotos: dict[str, dict] = {}
    for fila in range(n * SUBDIVISION):            # fila 0 = norte
        for col in range(n * SUBDIVISION):         # col 0 = oeste
            norte = r["norte"] - fila * paso_lat
            oeste = r["oeste"] + col * paso_lon
            for f in consultar(token, oeste, norte - paso_lat, oeste + paso_lon, norte):
                f["celda"] = f"{col // SUBDIVISION},{fila // SUBDIVISION}"
                fotos[f["id"]] = f
        print(f"  fila {fila + 1}/{n * SUBDIVISION}: {len(fotos)} fotos acumuladas")

    filas, por_celda = [], {}
    for f in fotos.values():
        lon, lat = f["geometry"]["coordinates"]
        fecha = datetime.fromtimestamp(f["captured_at"] / 1000, timezone.utc).strftime("%Y-%m-%d")
        filas.append({
            "id": f["id"], "celda": f["celda"], "fecha": fecha,
            "lat": round(lat, 6), "lon": round(lon, 6),
            "direccion_camara": round(f.get("compass_angle") or 0),
            "panoramica": f.get("is_pano", False),
            "enlace": f"https://www.mapillary.com/app/?pKey={f['id']}",
        })
        c = por_celda.setdefault(f["celda"], {"n": 0, "ultima": ""})
        c["n"] += 1
        c["ultima"] = max(c["ultima"], fecha)

    filas.sort(key=lambda x: (x["celda"], x["fecha"]), reverse=False)
    with open(DATOS / "mapillary_fotos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]) if filas else ["id"])
        w.writeheader()
        w.writerows(filas)

    lineas = ["# Cobertura Mapillary por celda (columna,fila; 0,0 = noroeste)", "",
              "| celda | fotos | mas reciente |", "|---|---|---|"]
    for fila in range(n):
        for col in range(n):
            c = por_celda.get(f"{col},{fila}", {"n": 0, "ultima": "-"})
            lineas.append(f"| {col},{fila} | {c['n']} | {c['ultima']} |")
    lineas += ["", "Fotos (c) colaboradores de Mapillary, CC BY-SA 4.0", ""]
    (DATOS / "mapillary_resumen.md").write_text("\n".join(lineas), encoding="utf-8")
    print(f"OK: {len(filas)} fotos -> datos\\mapillary_fotos.csv y datos\\mapillary_resumen.md")


if __name__ == "__main__":
    main()
