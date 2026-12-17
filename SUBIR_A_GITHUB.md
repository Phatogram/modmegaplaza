# Cómo subir este proyecto a GitHub

> Escrito el 16-dic-2026. **Nada se ha inicializado ni subido todavía**: esto es la guía lista para cuando el usuario lo autorice. El agente no debe ejecutar `git` sin que el usuario lo pida.

## 1. Qué repositorio conviene y dónde inicializarlo

- **Inicializar Git en `D:\mod\megaplaza`**, no en `D:\mod`.
  - `D:\mod` contiene otros proyectos (`LimaZ`, `python`, `map`, `tools`, `.mcp.json`) que están fuera de alcance y no deben, ni deben poder, subirse por accidente.
- Un solo repositorio para el **proyecto del mapa** (documentación, scripts, datos y proyecto de edición). El **mod final** para jugar se empaqueta en el paso 5 y se publica en Steam Workshop; puede salir de este mismo repo o de un repo/release aparte cuando exista.
- El repo puede ser **privado** al principio. Si más adelante se hace público, revisar antes:
  - `CLAUDE.md` contiene notas internas, rutas locales (`C:\Users\todo_\...`) y el incidente GUI: no conviene subirlo tal cual a un repo público (crear un `docs\ESTADO.md` sanitizado o quitarlo).
  - `proyecto\logs\` contiene rutas locales: no subir logs a un repo público.
  - Las capturas de `docs\capturas\` solo deben ser de la ventana de la herramienta (la actual, `20261216_tilezed_celda_1_1.png`, cumple).

## 2. Qué subir y qué NO subir

### Recomendado incluir (ligero, ~2,5 MB en total hoy)
| Ruta dentro de `megaplaza\` | Notas |
|---|---|
| `README.md`, `FUENTES.md`, `ATRIBUCION.md`, `SUBIR_A_GITHUB.md`, `paleta.json` | Documentación y paleta verificada |
| `scripts\*.py` | Código fuente (excluir `__pycache__\` y `*.pyc`) |
| `docs\capturas\*.png` | Solo capturas de la ventana de la herramienta, revisadas |
| `datos\` (~1,5 MB) | Derivados de OpenStreetMap: si se publica, mantener la atribución y licencia ODbL (ver `ATRIBUCION.md`). Si prefieres no licenciar los datos bajo ODbL, deja el repo privado o no subas `datos\` |
| `proyecto\megaplaza.pzw`, `proyecto\bmp\*.bmp`, `proyecto\tmxexport\*.tmx` | Proyecto WorldEd y TMX. El TMX contiene píxeles derivados de OSM (ODbL) y reglas/blends embebidos del fork GPLv2 (`PZ_Mapping_Tools`): ver sección de licencias |
| `salida\` y `salida_prueba_norte\` (opcional) | Se pueden regenerar con los scripts; subirlas solo si quieres historial de resultados. Son ligeras |

### NO subir nunca (o mantener fuera del repo)
| Ruta / cosa | Por qué |
|---|---|
| `D:\mod\herramientas\PZ_Mapping_Tools_build20261205\` (y `Tiles\2x\*.png`) | Los tilesheets extraídos de `media\texturepacks\*.pack` son **assets con copyright de The Indie Stone** (se extrajeron del juego local solo para trabajar). Los binarios `.exe/.dll` son del fork `Unjammer/PZ_Mapping_Tools` (GPLv2), pesan ~465 MB y no son nuestros. En su lugar, enlazar al release oficial: https://github.com/Unjammer/PZ_Mapping_Tools |
| `D:\mod\herramientas\_cuarentena\` | Zips/instaladores (Sandboxie, herramientas), cientos de MB, no forma parte del proyecto |
| `__pycache__\`, `*.pyc`, `*.log`, `*.zip`, `*.pack` | Cachés, logs con rutas locales, archivos pesados |
| `D:\mod\.mcp.json`, `LimaZ\`, `python\`, `map\`, `tools\` | Otros proyectos / configuración personal |
| Capturas temporales de GUI o cualquier imagen con ventanas personales | Privacidad; ya se borraron de `%TEMP%\opencode` |
| Tokens o secretos (`MAPILLARY_TOKEN`, tokens de GitHub, etc.) | Nunca en el repo ni en el chat |

> **Regla práctica:** antes del primer `git push`, revisar `git ls-files` y `git status`. Si aparece algo de `herramientas\`, `Tiles\`, `*.exe`, `*.dll`, `*.png` de tilesheets o logs, parar y corregir.

## 3. `.gitignore` sugerido

Crear `D:\mod\megaplaza\.gitignore` con (se puede ampliar):

```gitignore
# Python
__pycache__/
*.py[cod]

# Herramientas, assets del juego y cuarentena (siempre fuera)
herramientas/
Tiles/
*.pack
*.zip
*.exe
*.dll

# Logs y archivos temporales (especialmente si el repo es público)
*.log
*.tmp
*.bak

# Salidas regenerables (descomentar si NO se quieren versionar)
# salida/
# salida_prueba_norte/
```

No hace falta Git LFS: `megaplaza\` pesa ~2,5 MB. GitHub bloquea archivos individuales de más de 100 MB; los binarios y assets del juego no deben ir ahí.

## 4. Licencias y atribución (leer antes de hacerlo público)

- **Mis scripts y documentación:** son propios; el usuario puede elegir licencia (MIT, GPLv2/v3, etc.) o dejarlos "todos los derechos reservados" mientras el repo sea privado. El fork de herramientas es **GPLv2**, pero nuestros scripts Python no dependen de su código.
- **Datos derivados de OSM** (`datos\`, `salida\`, y los píxeles del TMX): ODbL 1.0. Si se distribuyen, mantener la atribución de `ATRIBUCION.md`:
  > Datos del mapa © colaboradores de OpenStreetMap, disponibles bajo la Open Database License (ODbL). https://www.openstreetmap.org/copyright
- **TMX:** embebe `<bmp-settings>` con reglas/blends/aliases copiados de `config\Rules.txt` y `Blends.txt` del fork GPLv2. Si se publica el TMX, lo conservador es incluirlo con aviso de licencia GPLv2 compatible (o mantener el repo privado hasta aclararlo). No es asesoría legal: ante la duda, repo privado.
- **Assets del juego:** los tilesheets no se redistribuyen. El jugador debe tener Project Zomboid B42.23 y extraer sus propias hojas con `scripts\extraer_tilesheets.py`.
- **Mod final:** se publica en Steam Workshop cuando esté terminado (paso 5), siguiendo las normas de The Indie Stone para mods; citar OSM y no incluir logos reales (ver `ATRIBUCION.md`).

## 5. Pasos concretos (cuando el usuario lo autorice)

Herramientas disponibles: **Git 2.45.1** (`C:\Program Files\Git\cmd\git.exe`). **`gh` (GitHub CLI) NO está instalado**; se usa la web de GitHub para crear el repo y Git Credential Manager para autenticar.

1. **Crear el repo vacío en GitHub** (web → *New repository*):
   - Nombre sugerido: `megaplaza-pz-b42` (o `megaplaza`).
   - Público o privado según decidas; **no** marcar "Add a README", ".gitignore" ni licencia (ya tenemos archivos locales y eso evita un merge inicial).
2. **Preparar el repo local** (PowerShell):
   ```powershell
   cd D:\mod\megaplaza
   git init -b main

   # Identidad (opcional: git ya tiene global Phatogram / correo; para no exponer el correo real en commits públicos
   # usa el correo "noreply" de GitHub, p.ej. 12345678+usuario@users.noreply.github.com)
   git config --local user.name "Phatogram"
   git config --local user.email "tu-correo-de-github@users.noreply.github.com"

   # Crear .gitignore (ver sección 3) y revisar qué se va a incluir
   git add .
   git status
   git diff --cached --stat
   ```
3. **Verificar la lista de archivos antes de confirmar** (debe ser pequeño, sin `herramientas\`, `Tiles\`, `.exe`, `.dll`, logs ni capturas temporales):
   ```powershell
   git ls-files --cached
   ```
4. **Primer commit:**
   ```powershell
   git commit -m "Estado inicial: proyecto Megaplaza B42.23 (pasos 1-3b en curso)"
   ```
5. **Conectar con GitHub y subir** (sustituir `<usuario>` y `<repo>`):
   ```powershell
   git remote add origin https://github.com/<usuario>/<repo>.git
   git push -u origin main
   ```
   - La primera vez, Git Credential Manager (incluido con Git for Windows) abrirá una ventana del navegador para iniciar sesión en GitHub y autorizar el acceso. Si no salta, comprobar `git config --global credential.helper manager`.
   - Si se usa un token personal (PAT) en lugar del navegador, escribirlo **solo** en el cuadro de Git Credential Manager, nunca en el chat ni en archivos; revocarlo al terminar si sea temporal.
   - Si GitHub pide usuario/contraseña en consola, cancelar y configurar el credential manager; no pegar la contraseña de GitHub (ya no sirve para HTTPS).
6. **Comprobar en GitHub** que el repo tiene los archivos esperados y que el README se ve bien.
7. **Trabajo posterior:** cada cambio útil se confirma con `git add`, `git commit -m "..."`, `git push`. No hace falta subir en cada ejecución; sí conviene commitear al terminar cada hito (p. ej. después de BMP To Layers, de las 8 celdas restantes, etc.).

### Si algo sensible se subió por error
- Quitar con `git rm --cached <archivo>` y commitear **no** lo borra del historial ya publicado.
- Si son tokens/contraseñas: **revocarlos inmediatamente** en GitHub y regenerarlos.
- Si son assets del juego/imágenes personales: si nadie más clonó, borrar el repo remoto y recrearlo; si ya se compartió, reescribir el historial (`git filter-repo`) antes de volver a subir. Por eso conviene revisar `git ls-files` antes del primer push.

## 6. README para GitHub (sugerencia)

El `README.md` actual sirve. Para público, añadir al principio:
- descripción corta del mapa (MegaPlaza Lima Norte, PZ B42.23, 3×3 celdas, 1:1);
- estado actual (pasos 1–3b en pausa);
- requisitos (PZ B42.23 + `PZ_Mapping_Tools` build 20261205 + extraer tilesheets con `scripts\extraer_tilesheets.py`);
- atribución OSM (texto de `ATRIBUCION.md`);
- nota de que los tilesheets del juego no se incluyen en el repo.
