"""Genera THIRD-PARTY-NOTICES.txt (avisos y licencias de lo que va dentro del instalador).

Uso, desde la raíz del repositorio y con el entorno de compilación activo:

    .venv\\Scripts\\python -m scripts.generar_avisos_terceros

Lee los paquetes de requirements.txt y sus dependencias de ejecución tal como están instalados
(versión, licencia, archivos LICENSE/NOTICE), les añade lo que no es un paquete de Python (el
intérprete, OpenSSL, SQLite, WebView2, el cargador de PyInstaller, las fuentes DejaVu, el
diccionario…) y los textos completos de las licencias de `licencias/`. Hay que volver a lanzarlo
cada vez que cambie una dependencia (la construcción en GitHub lo regenera antes de empaquetar).
"""

import argparse
import importlib.metadata as md
import re
import sys
from pathlib import Path

from packaging.requirements import Requirement

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "THIRD-PARTY-NOTICES.txt"
LICENCIAS = RAIZ / "licencias"
SOLO_DESARROLLO = {"pytest"}  # están en requirements.txt pero no van en el instalador
_ARCHIVO_LICENCIA = re.compile(r"(^|/)(LICEN[CS]E[^/]*|COPYING[^/]*|NOTICE[^/]*|AUTHORS[^/]*)$", re.I)
_COPYRIGHT = re.compile(r"^\s*(copyright\b|\(c\)\s|©)", re.I)
RAYA = "=" * 78
FINA = "-" * 78


def _norm(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", nombre).lower()


def raices() -> list[str]:
    nombres = []
    for linea in (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            nombre = Requirement(linea).name
            if _norm(nombre) not in SOLO_DESARROLLO:
                nombres.append(nombre)
    return nombres


def dependencias_de_ejecucion() -> list[md.Distribution]:
    """requirements.txt (sin lo de desarrollo) y todo lo que necesitan, sin extras opcionales."""
    vistas: dict[str, md.Distribution] = {}
    pendientes = raices()
    while pendientes:
        nombre = pendientes.pop()
        clave = _norm(nombre)
        if clave in vistas or clave in SOLO_DESARROLLO:
            continue
        try:
            dist = md.distribution(nombre)
        except md.PackageNotFoundError:
            continue
        vistas[clave] = dist
        for req in dist.requires or []:
            r = Requirement(req)
            if r.marker is None or r.marker.evaluate({"extra": ""}):
                pendientes.append(r.name)
    return sorted(vistas.values(), key=lambda d: _norm(d.metadata["Name"]))


def licencia_de(dist: md.Distribution) -> str:
    meta = dist.metadata
    expresion = (meta.get("License-Expression") or "").strip()
    if expresion:
        return expresion
    clasificadores = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    if clasificadores:
        return " / ".join(clasificadores)
    texto = (meta.get("License") or "").strip()
    if texto and "\n" not in texto and len(texto) < 60:
        return texto
    primera = texto.splitlines()[0].strip() if texto else ""
    return primera or "ver el texto de su licencia más abajo"


def archivos_de_licencia(dist: md.Distribution) -> list[tuple[str, str]]:
    salida = []
    for f in dist.files or []:
        ruta = str(f).replace("\\", "/")
        if _ARCHIVO_LICENCIA.search(ruta) and not ruta.endswith((".py", ".pyc")):
            try:
                texto = Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            salida.append((ruta, texto.strip()))
    return salida


def copyright_de(textos: list[tuple[str, str]], dist: md.Distribution) -> str:
    lineas: list[str] = []
    for _, texto in textos:
        for linea in texto.splitlines():
            baja = linea.lower()
            if (_COPYRIGHT.match(linea) and re.search(r"\d{4}|\(c\)|©", baja) and len(linea) < 160
                    and not baja.lstrip().startswith("(c) you")
                    and not any(x in baja for x in ("copyright notice", "holders", "liable", "free software foundation"))):
                limpia = " ".join(linea.split())
                if limpia not in lineas:
                    lineas.append(limpia)
            if len(lineas) >= 3:
                break
        if lineas:
            break
    if lineas:
        return "; ".join(lineas)
    autor = dist.metadata.get("Author") or dist.metadata.get("Author-email") or dist.metadata.get("Maintainer") or ""
    autor = re.sub(r"\s*<[^>]*>", "", autor).strip()
    return f"© {autor}" if autor else "© sus autores (ver su licencia)"


def _bloque_texto(titulo: str, texto: str) -> list[str]:
    return [FINA, titulo, FINA, "", texto.rstrip(), ""]


def _licencia_repo(nombre: str) -> str:
    return (LICENCIAS / nombre).read_text(encoding="utf-8").strip()


def _python_licencia() -> str:
    ruta = Path(sys.base_prefix) / "LICENSE.txt"
    if not ruta.is_file():
        ruta = Path(sys.base_prefix) / "LICENSE"
    return ruta.read_text(encoding="utf-8", errors="replace").strip() if ruta.is_file() else ""


def _version_pyinstaller() -> str:
    try:
        return md.version("pyinstaller")
    except md.PackageNotFoundError:
        return "?"


def _texto_pyinstaller() -> str:
    try:
        dist = md.distribution("pyinstaller")
    except md.PackageNotFoundError:
        return ""
    textos = archivos_de_licencia(dist)
    return textos[0][1] if textos else ""


def componentes_manuales() -> list[tuple[str, str, str, str, str]]:
    """(nombre, versión, licencia, copyright, nota) de lo que no es un paquete de Python instalado."""
    import sqlite3
    import ssl

    py = sys.version.split()[0]
    return [
        ("Python (intérprete y biblioteca estándar)", py, "PSF License Version 2 y licencias de sus partes",
         "Copyright (c) 2001 Python Software Foundation. All rights reserved.",
         "Texto completo en la sección «Python» de la parte 3."),
        ("PyInstaller (solo su cargador, bootloader)", _version_pyinstaller(), "GPL 2.0 o posterior con excepción para el cargador",
         "Copyright (c) 2010-2026, PyInstaller Development Team",
         "La excepción permite distribuir el ejecutable con cualquier licencia. PyInstaller en sí no se instala."),
        ("OpenSSL (libcrypto-3-x64.dll, libssl-3-x64.dll)", ssl.OPENSSL_VERSION.split()[1], "Apache-2.0",
         "Copyright (c) 1998-2026 The OpenSSL Project Authors; Copyright (c) 1995-1998 Eric A. Young, Tim J. Hudson",
         "Texto de la licencia en la parte 4 (Apache License 2.0)."),
        ("SQLite (sqlite3.dll)", sqlite3.sqlite_version, "Dominio público", "D. Richard Hipp y colaboradores",
         "https://www.sqlite.org/copyright.html"),
        ("libffi (libffi-8.dll)", "3.4", "MIT", "Copyright (c) 1996-2024 Anthony Green, Red Hat, Inc and others",
         "Licencia MIT; mismo texto que la de la sección «MIT» de la parte 4 con este copyright."),
        ("Expat (pyexpat.pyd)", "incluida en Python " + py, "MIT",
         "Copyright (c) 1998-2000 Thai Open Source Software Center Ltd and Clark Cooper; Copyright (c) 2001-2025 Expat maintainers",
         "Licencia MIT (parte 4)."),
        ("mpdecimal (_decimal.pyd)", "incluida en Python " + py, "BSD-2-Clause", "Copyright (c) 2008-2024 Stefan Krah",
         "https://www.bytereef.org/mpdecimal/"),
        ("zlib (dentro de python313.dll)", "incluida en Python " + py, "Zlib", "Copyright (C) 1995-2024 Jean-loup Gailly and Mark Adler",
         "https://zlib.net/zlib_license.html"),
        ("xz / liblzma (_lzma.pyd)", "incluida en Python " + py, "0BSD / dominio público", "Lasse Collin y colaboradores",
         "https://tukaani.org/xz/"),
        ("bzip2 (_bz2.pyd)", "1.0.8", "Licencia de bzip2 (tipo BSD)", "Copyright (C) 1996-2019 Julian R Seward",
         "Texto en la sección «Python» de la parte 3."),
        ("Microsoft WebView2 SDK (Microsoft.Web.WebView2.Core.dll, Microsoft.Web.WebView2.WinForms.dll, WebView2Loader.dll)",
         "1.0.3856.49", "Licencia del SDK de Microsoft WebView2 (permite redistribuir estas DLL)",
         "Copyright (C) Microsoft Corporation. All rights reserved.",
         "Llegan con pywebview. Licencia: https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3856.49/License "
         "[RELLENAR: copiar aquí el texto de esa licencia antes de vender]. El motor WebView2 (Edge) no va en el "
         "instalador: es el que trae Windows."),
        ("Microsoft Visual C++ Runtime (VCRUNTIME140.dll, VCRUNTIME140_1.dll, MSVCP140.dll, VCOMP140.DLL)", "14.x",
         "Código distribuible de Microsoft Visual Studio", "Copyright (C) Microsoft Corporation",
         "Se redistribuye según las condiciones de código distribuible de Microsoft; ver las «Additional Conditions "
         "for this Windows binary build» en la sección «Python» de la parte 3."),
        ("Fuentes DejaVu (detectame/fuentes)", "2.37", "Licencia de Bitstream Vera y Arev (libre)",
         "Copyright (c) 2003 by Bitstream, Inc.; Copyright (c) 2006 by Tavmjong Bah; cambios de DejaVu de dominio público",
         "Texto completo en la sección «DejaVu» de la parte 3. Las fuentes no se venden solas."),
        ("Lista de palabras es_ES.dic.txt (detectame/datos)", "derivada de RLA-ES es_ES", "MPL-1.1 (elegida entre GPL 3+, LGPL 3+ o MPL 1.1+)",
         "Santiago Bosio y la comunidad RLA-ES",
         "Obra derivada (afijos expandidos). Detalles en la sección «Diccionario» de la parte 3; MPL 1.1 en la parte 4."),
        ("Relatos de ejemplo (detectame/datos/ia_ejemplo)", "2026", "Propiedad del cliente de Anthropic que los generó",
         "Generados con Claude (Anthropic) con la cuenta del autor de Detectame",
         "Ver detectame/datos/ia_ejemplo/LEEME.txt. Solo sirven como texto de control."),
    ]


def generar(version_app: str) -> str:
    dists = dependencias_de_ejecucion()
    datos = []
    for d in dists:
        textos = archivos_de_licencia(d)
        datos.append((d, textos, licencia_de(d), copyright_de(textos, d)))
    manuales = componentes_manuales()

    out: list[str] = [
        RAYA,
        "DETECTAME - AVISOS DE COMPONENTES DE TERCEROS (THIRD-PARTY NOTICES)",
        RAYA,
        "",
        f"Detectame {version_app} incluye programas, bibliotecas, fuentes y datos de otros autores. Cada uno",
        "conserva su propia licencia, que se reproduce aquí. Estas licencias se aplican a esos componentes;",
        "no cambian las condiciones de uso de Detectame, y las condiciones de Detectame tampoco limitan los",
        "derechos que dan estas licencias.",
        "",
        "Archivo generado con scripts/generar_avisos_terceros.py a partir de los paquetes instalados.",
        "Aviso para el vendedor: revisa este archivo con un abogado antes de vender y rellena lo marcado",
        "con [RELLENAR].",
        "",
        "Contenido:",
        "  Parte 1. Lista de componentes (versión, licencia y copyright)",
        "  Parte 2. fpdf2 (LGPL 3.0): cómo sustituirlo",
        "  Parte 3. Avisos y textos de licencia de cada componente",
        "  Parte 4. Textos completos de las licencias comunes",
        "",
        RAYA,
        "PARTE 1. LISTA DE COMPONENTES",
        RAYA,
        "",
        "Paquetes de Python:",
        "",
    ]
    for d, _, licencia, copy in datos:
        out += [f"- {d.metadata['Name']} {d.version}", f"    Licencia: {licencia}", f"    {copy}"]
        if d.metadata.get("Home-page"):
            out.append(f"    Web: {d.metadata['Home-page']}")
        out.append("")
    out += ["Otros componentes:", ""]
    for nombre, version, licencia, copy, nota in manuales:
        out += [f"- {nombre} {version}", f"    Licencia: {licencia}", f"    {copy}", f"    {nota}", ""]

    out += [
        RAYA,
        "PARTE 2. fpdf2 (LGPL 3.0): CÓMO SUSTITUIRLO",
        RAYA,
        "",
        f"Detectame usa fpdf2 {md.version('fpdf2')} para crear el PDF del modo Juez. fpdf2 es software libre con la",
        "GNU Lesser General Public License versión 3.0 (LGPL 3.0); su texto está en la parte 4 junto con la GPL 3.0,",
        "a la que remite.",
        "",
        "- Código fuente: https://github.com/py-pdf/fpdf2 (versión exacta en https://pypi.org/project/fpdf2/"
        f"{md.version('fpdf2')}/).",
        "- En la instalación, fpdf2 va en archivos .py sueltos, sin compilar ni comprimir, en la carpeta",
        "  _internal\\fpdf de la carpeta de instalación (normalmente %LOCALAPPDATA%\\Programs\\Detectame).",
        "- Para usar otra versión: cierra Detectame, guarda una copia de esa carpeta y sustitúyela por la",
        "  carpeta fpdf de la versión de fpdf2 que quieras. Si la versión nueva no es compatible, vuelve a poner",
        "  la copia.",
        "- Las condiciones de uso de Detectame permiten examinar y modificar el programa en lo necesario para",
        "  hacer y depurar esa sustitución.",
        "",
        RAYA,
        "PARTE 3. AVISOS Y TEXTOS DE LICENCIA DE CADA COMPONENTE",
        RAYA,
        "",
    ]
    for d, textos, licencia, _ in datos:
        cabecera = f"{d.metadata['Name']} {d.version} ({licencia})"
        if not textos:
            out += _bloque_texto(cabecera, "El paquete no incluye archivo de licencia. Licencia declarada: "
                                 f"{licencia}. El texto de esa licencia está en la parte 4.")
            continue
        for ruta, texto in textos:
            out += _bloque_texto(f"{cabecera} - {ruta}", texto)
    out += _bloque_texto("Python - LICENSE.txt", _python_licencia())
    out += _bloque_texto(f"PyInstaller {_version_pyinstaller()} - COPYING.txt (excepción del cargador)", _texto_pyinstaller())
    out += _bloque_texto("DejaVu - detectame/fuentes/LICENSE-DejaVu.txt",
                         (RAIZ / "detectame" / "fuentes" / "LICENSE-DejaVu.txt").read_text(encoding="utf-8", errors="replace"))
    out += _bloque_texto("Diccionario - detectame/datos/LICENCIA-diccionario.txt",
                         (RAIZ / "detectame" / "datos" / "LICENCIA-diccionario.txt").read_text(encoding="utf-8"))

    out += [RAYA, "PARTE 4. TEXTOS COMPLETOS DE LAS LICENCIAS COMUNES", RAYA, ""]
    mit = (
        "MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy of this software "
        "and associated documentation files (the \"Software\"), to deal in the Software without restriction, including "
        "without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies "
        "of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following "
        "conditions:\n\nThe above copyright notice and this permission notice shall be included in all copies or "
        "substantial portions of the Software.\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, "
        "EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR "
        "PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, "
        "DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN "
        "CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."
    )
    out += _bloque_texto("MIT (libffi, Expat y paquetes MIT sin archivo propio)", mit)
    for nombre, titulo in (
        ("Apache-2.0.txt", "Apache License 2.0 (OpenSSL, requests, python-multipart, opentelemetry-api…)"),
        ("MPL-2.0.txt", "Mozilla Public License 2.0 (certifi)"),
        ("MPL-1.1.txt", "Mozilla Public License 1.1 (lista de palabras es_ES.dic.txt)"),
        ("LGPL-3.0.txt", "GNU Lesser General Public License 3.0 (fpdf2)"),
        ("GPL-3.0.txt", "GNU General Public License 3.0 (a la que remite la LGPL 3.0 de fpdf2)"),
    ):
        out += _bloque_texto(titulo, _licencia_repo(nombre))
    texto = "\n".join(out)
    return re.sub(r"[ \t]+\n", "\n", texto).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--salida", type=Path, default=SALIDA)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(RAIZ))
    from detectame import __version__

    args.salida.write_text(generar(__version__), encoding="utf-8", newline="\n")
    print(f"Escrito {args.salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
