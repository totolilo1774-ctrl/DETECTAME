"""Pruebas del modo Juez por lotes (/api/juez_lote)."""

from __future__ import annotations

import io

import docx

from tests.test_web import DetectorFalso, TestClient, app_prueba, deps, parrafos, rutas  # noqa: F401


def test_juez_lote_analiza_txt_y_docx_y_detecta_duplicados(rutas):
    cliente = TestClient(app_prueba(deps(detector=DetectorFalso(0.85)), rutas))
    texto = parrafos(4, 60)

    r1 = cliente.post(
        "/api/juez_lote",
        files={"archivo": ("plica-01.txt", texto.encode("utf-8"), "text/plain")},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["archivo"] == "plica-01.txt"
    assert d1["palabras"] > 100
    assert d1["etiqueta"] and d1["porcentaje_texto"]
    assert d1["huella"]

    # Mismo texto con espacios distintos en un .docx -> misma huella (duplicado detectable)
    doc = docx.Document()
    for p in texto.split("\n\n"):
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)

    r2 = cliente.post(
        "/api/juez_lote",
        files={"archivo": ("plica-02.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["huella"] == d1["huella"]


def test_juez_lote_rechaza_formato_no_admitido(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    r = cliente.post(
        "/api/juez_lote",
        files={"archivo": ("raro.rtf", b"{\\rtf1 hola}", "application/rtf")},
    )
    assert r.status_code == 422
