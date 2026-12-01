"""Un solo número de versión: `detectame.__version__`, del que beben el servidor, el PDF y el instalador."""

import re
from pathlib import Path

import detectame
from detectame.informe_pdf import generar_pdf
from tests.test_informe_pdf import extraer_texto_pdf, informe_ejemplo

RAIZ = Path(__file__).resolve().parent.parent


def test_version_unica_y_con_formato():
    assert detectame.__version__ == "2.0.0"
    assert re.fullmatch(r"\d+\.\d+\.\d+", detectame.__version__)


def test_primera_linea_de_init_es_la_que_lee_el_instalador():
    """instalador.iss saca la versión de la primera línea de __init__.py: tiene que seguir así."""
    primera = (RAIZ / "detectame" / "__init__.py").read_text(encoding="utf-8").splitlines()[0]
    assert primera == f'__version__ = "{detectame.__version__}"'


def test_instalador_lee_la_version_del_paquete():
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8")
    assert "__init__.py" in iss and "FileRead" in iss
    assert '"0.1.0"' not in iss


def test_workflow_lee_la_version_del_paquete_y_compara_con_la_etiqueta():
    yml = (RAIZ / ".github" / "workflows" / "windows.yml").read_text(encoding="utf-8")
    assert "detectame.__version__" in yml
    assert "${{ inputs.version }}" not in yml  # nada interpolado dentro del script
    assert "no coincide" in yml


def test_pdf_lleva_la_version():
    texto = extraer_texto_pdf(generar_pdf(informe_ejemplo()))
    assert f"Detectame {detectame.__version__}" in texto
