# -*- mode: python ; coding: utf-8 -*-
"""Especificación de PyInstaller (--onedir, sin consola) para Detectame en Windows."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

RAIZ = Path(SPECPATH).parent

hiddenimports = [
    "sklearn.utils._typedefs",
    "sklearn.utils._heap",
    "sklearn.utils._sorting",
    "sklearn.utils._vector_sentinel",
    "sklearn.utils._cython_blas",
    "sklearn.neighbors._partition_nodes",
    "scipy.special._cdflib",
    "scipy._lib.array_api_compat.numpy.fft",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "python_multipart",
]

for paquete in (
    "sklearn",
    "scipy.sparse",
    "scipy.linalg",
    "scipy.special",
    "joblib",
    "uvicorn",
    "fpdf",
    "pypdf",
    "docx",
    "anthropic",
    "pangram",
    "webview",  # ventana propia (pywebview + WebView2); sus DLL las añade el hook de pyinstaller-hooks-contrib
):
    hiddenimports.extend(collect_submodules(paquete))

hiddenimports = sorted(set(hiddenimports))

datas = [
    (str(RAIZ / "detectame" / "static"), "detectame/static"),
    (str(RAIZ / "detectame" / "rasgos.yaml"), "detectame"),
    (str(RAIZ / "detectame" / "datos"), "detectame/datos"),
    (str(RAIZ / "detectame" / "fuentes"), "detectame/fuentes"),
    # Condiciones, privacidad y avisos de terceros: la app los enseña en Configuración (detectame/legal.py).
    (str(RAIZ / "docs" / "legal" / "condiciones.md"), "detectame/textos_legales"),
    (str(RAIZ / "docs" / "legal" / "privacidad.md"), "detectame/textos_legales"),
    (str(RAIZ / "THIRD-PARTY-NOTICES.txt"), "detectame/textos_legales"),
]

a = Analysis(
    [str(RAIZ / "empaquetado" / "lanzador.py")],
    pathex=[str(RAIZ)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tkinter", "matplotlib", "IPython"],
    noarchive=False,
    optimize=0,
    # fpdf2 es LGPL 3.0: va en archivos .py sueltos (_internal/fpdf) para que el usuario pueda
    # sustituirlo por otra versión, como explica THIRD-PARTY-NOTICES.txt (parte 2).
    module_collection_mode={"fpdf": "py"},
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Detectame",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(RAIZ / "empaquetado" / "icono.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Detectame",
)
