"""Pruebas de exportación de Word (.docx) con comentarios al margen."""

from __future__ import annotations

import io
import json
import zipfile

import docx
import pytest

from detectame.docx_anotado import anotar_docx
from tests.test_web import DetectorFalso, TestClient, app_prueba, deps, parrafos, rutas  # noqa: F401


def _crear_docx_con_formato() -> bytes:
    d = docx.Document()
    p1 = d.add_paragraph()
    p1.add_run("El viento de octubre barría las hojas secas con ")
    r_cur = p1.add_run("lentitud perezosa")
    r_cur.italic = True
    p1.add_run(" contra la verja de hierro.")

    p2 = d.add_paragraph()
    r_neg = p2.add_run("Cabe destacar")
    r_neg.bold = True
    p2.add_run(" que en última instancia resulta fundamental explorar este tapiz de emociones.")

    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _informe_con_marcas() -> dict:
    p1 = "El viento de octubre barría las hojas secas con lentitud perezosa contra la verja de hierro."
    p2 = "Cabe destacar que en última instancia resulta fundamental explorar este tapiz de emociones."
    texto = f"{p1}\n\n{p2}"
    ini = texto.index("Cabe destacar")
    fin = ini + len("Cabe destacar que en última instancia")
    return {
        "texto": texto,
        "modo": "corrector",
        "nivel": "completo",
        "palabras": 29,
        "palabras_texto": "29",
        "fecha_texto": "04/12/2026",
        "capitulos": [{"indice": 0, "titulo": "", "tramo": {"inicio": 0, "fin": len(texto)}, "hallazgos": 1}],
        "veredicto": {"fuente": "propio", "porcentaje_ia": 0.8, "porcentaje_texto": "80 %", "categoria": "probablemente IA"},
        "marcas": [
            {
                "id": 0, "tipo": "hallazgo", "inicio": ini, "fin": fin, "capitulo": 0, "intensidad": 3,
                "solo_claude": False, "rasgos": ["Muletilla de cierre"], "claves": ["muletilla"],
                "evidencias_texto": ["Aparece 4 veces más que en tu base humana."],
                "predicciones_texto": [], "explicacion": "Fórmula típica de redacción automática.",
            }
        ],
        "grupos": [],
        "avisos": [],
        "bloques_fallidos": [],
    }


def test_anotar_docx_conserva_formato_y_anade_comentarios():
    original = _crear_docx_con_formato()
    salida, n = anotar_docx(original, _informe_con_marcas())
    assert n == 1

    # El texto y las cursivas/negritas del autor siguen exactamente igual.
    doc = docx.Document(io.BytesIO(salida))
    assert doc.paragraphs[0].text == "El viento de octubre barría las hojas secas con lentitud perezosa contra la verja de hierro."
    assert any(r.italic and r.text == "lentitud perezosa" for r in doc.paragraphs[0].runs)
    assert any(r.bold and r.text == "Cabe destacar" for r in doc.paragraphs[1].runs)

    # El archivo contiene word/comments.xml con el texto del comentario y las cifras.
    with zipfile.ZipFile(io.BytesIO(salida)) as z:
        assert "word/comments.xml" in z.namelist()
        xml = z.read("word/comments.xml").decode("utf-8")
        assert "Detectame" in xml
        assert "Muletilla de cierre" in xml
        assert "4 veces más" in xml


def test_anotar_docx_rechaza_archivo_invalido():
    with pytest.raises(ValueError):
        anotar_docx(b"no soy un zip", _informe_con_marcas())


def test_endpoint_exportar_docx(rutas):
    cliente = TestClient(app_prueba(deps(detector=DetectorFalso(0.8)), rutas))
    original = _crear_docx_con_formato()
    inf = _informe_con_marcas()

    r = cliente.post(
        "/api/exportar_docx",
        files={"archivo": ("mi novela.docx", original, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"informe": json.dumps(inf)},
    )
    assert r.status_code == 200
    assert "mi-novela-comentarios.docx" in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert "word/comments.xml" in z.namelist()

    # Rechaza un archivo que no es .docx
    r_mal = cliente.post(
        "/api/exportar_docx",
        files={"archivo": ("texto.txt", b"hola", "text/plain")},
        data={"informe": json.dumps(inf)},
    )
    assert r_mal.status_code == 422


def test_anotar_docx_con_control_de_cambios_conserva_formato():
    original = _crear_docx_con_formato()
    cambios = [{"original": "Cabe destacar que en última instancia", "nuevo": "Conviene decir que al final"}]
    salida, _ = anotar_docx(original, _informe_con_marcas(), cambios=cambios)

    with zipfile.ZipFile(io.BytesIO(salida)) as z:
        doc_xml = z.read("word/document.xml").decode("utf-8")
        assert "<w:del " in doc_xml
        assert "<w:ins " in doc_xml
        assert "Cabe destacar que en última instancia" in doc_xml
        assert "Conviene decir que al final" in doc_xml
        assert 'w:author="Detectame"' in doc_xml

    doc = docx.Document(io.BytesIO(salida))
    # El primer párrafo con cursiva permanece intacto
    assert any(r.italic and r.text == "lentitud perezosa" for r in doc.paragraphs[0].runs)
