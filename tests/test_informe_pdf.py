import io

from fastapi.testclient import TestClient
from pypdf import PdfReader

from detectame.analisis import ResumenCapitulo
from detectame.config import Ajustes
from detectame.informe_pdf import MAX_PRUEBAS, generar_pdf
from detectame.pangram_cliente import VentanaPangram
from detectame.vista import vista_informe, vista_base
from tests.test_vista import RASGOS, evidencia, hallazgo, informe, tramo, veredicto, TEXTO
from tests.test_web import app_prueba, deps, esperar, analizar, rutas  # noqa: F401
from tests.test_analisis import parrafos


def texto_pdf(datos: bytes) -> str:
    lector = PdfReader(io.BytesIO(datos))
    return "\n".join(p.extract_text() for p in lector.pages)


def plano(texto: str) -> str:
    return " ".join(texto.split())


def vista_ejemplo(porcentaje=0.82, fuente="pangram", capitulos=None, hallazgos=None, **v):
    caps = capitulos or [ResumenCapitulo(tramo(0, 54), "Capítulo 1", 0.9, 1), ResumenCapitulo(tramo(56, len(TEXTO)), "Capítulo 2", 0.1, 0)]
    hs = hallazgos if hallazgos is not None else [hallazgo(0, 24, intensidad=3, rasgos=["x"], evidencias=[evidencia(0, 24)])]
    ventanas = [VentanaPangram(0, 54, 0.9, "x", "High")]
    inf = informe(hs, ventanas=ventanas, capitulos=caps, v=veredicto(
        fuente=fuente, porcentaje_ia=porcentaje, categoria="probablemente IA" if porcentaje else "sin veredicto", **v))
    inf.modo = "juez"
    d = vista_informe(inf, RASGOS)
    d["base_capas"] = [{"capa": "clásicos", "palabras_texto": "1.234.567"}, {"capa": "tus libros", "palabras_texto": "89.000"}]
    return d


def test_pdf_contiene_lo_esencial():
    d = vista_ejemplo()
    datos = generar_pdf(d)
    assert datos.startswith(b"%PDF")
    t = plano(texto_pdf(datos))
    for trozo in ("Informe de Detectame", "28 de noviembre de 2026", "82 %", "Pangram", "«Primera frase del texto.", "Pruebas",
                  "Solo el 1 % de los párrafos humanos es tan uniforme.", "Suena plano.", "clásicos: 1.234.567 palabras",
                  "tus libros: 89.000 palabras", "Página 1 de 1",
                  "Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente."):
        assert trozo in t, trozo
    assert "traducciones" not in t


def test_pdf_respaldo_lleva_aviso():
    t = plano(texto_pdf(generar_pdf(vista_ejemplo(
        porcentaje=None, fuente="respaldo", aviso="Sin detector entrenado ni Pangram: veredicto orientativo. La fiabilidad es claramente menor."))))
    assert "fiabilidad es claramente menor" in t and "Sin veredicto" in t


def test_pdf_fiabilidad_y_segunda_opinion_parcial():
    d = vista_ejemplo(fuente="propio", fiabilidad="Acierta el 91 % en tus pruebas.", segunda_opinion=0.7,
                      pangram_parcial=True, pangram_bloques=(2, 5))
    t = plano(texto_pdf(generar_pdf(d)))
    assert "Acierta el 91 % en tus pruebas." in t
    assert "Pangram: 70 % de IA (sobre 2 de 5 bloques)" in t


def test_pdf_tabla_de_capitulos_y_pruebas_por_capitulo():
    caps = [ResumenCapitulo(tramo(0, 24), "Uno", 0.9, 1), ResumenCapitulo(tramo(24, 54), "Dos", 0.4, 0),
            ResumenCapitulo(tramo(56, len(TEXTO)), "Tres", None, 0)]
    t = plano(texto_pdf(generar_pdf(vista_ejemplo(capitulos=caps))))
    assert "Capítulos" in t and "Señalados" in t and "Uno 90 % 1" in t and "Dos 40 % 0" in t and "Tres — 0" in t
    assert t.index("Pruebas") < t.rindex("Uno")


def test_pdf_unicode_y_cita_larga():
    d = vista_ejemplo()
    d["texto"] = "ñandú — «cita» " + "palabra" * 300
    d["marcas"][0]["inicio"], d["marcas"][0]["fin"] = 0, len(d["texto"])
    t = plano(texto_pdf(generar_pdf(d)))
    assert "«ñandú — «cita» palabra" in t and "…»" in t


def test_pdf_tope_de_pruebas():
    d = vista_ejemplo()
    d["marcas"] = [{**d["marcas"][0], "id": i} for i in range(MAX_PRUEBAS + 25)]
    datos = generar_pdf(d)
    assert "… y 25 pruebas más" in plano(texto_pdf(datos))
    assert len(PdfReader(io.BytesIO(datos)).pages) > 1


def test_pdf_indicios_no_confirmados():
    d = vista_ejemplo(hallazgos=[hallazgo(0, 24, intensidad=3)])
    d["marcas"][0].update(solo_claude=True)
    t = plano(texto_pdf(generar_pdf(d)))
    assert "Indicios no confirmados por Pangram" in t


def test_tabla_capitulo_solo_con_indicios_sin_confirmar():
    caps = [ResumenCapitulo(tramo(0, 54), "Uno", 0.3, 1), ResumenCapitulo(tramo(56, len(TEXTO)), "Dos", 0.2, 0)]
    d = vista_ejemplo(capitulos=caps, hallazgos=[hallazgo(0, 24, intensidad=3)])
    d["marcas"][0].update(solo_claude=True)
    d = vista_informe_con(d)
    assert d["capitulos"][0]["senalados_texto"] == "1 (1 sin confirmar)" and d["capitulos"][1]["senalados_texto"] == "0"
    t = plano(texto_pdf(generar_pdf(d)))
    assert "Uno 30 % 1 (1 sin confirmar)" in t
    assert "Opinión del modelo" not in t and "algunos no responden a ninguno de los rasgos medidos" in t


def vista_informe_con(d):
    # Recalcula solo las columnas de capítulos tras retocar las marcas a mano.
    from detectame.vista import _senalados
    for i, c in enumerate(d["capitulos"]):
        sin = sum(1 for m in d["marcas"] if m["tipo"] == "hallazgo" and m["solo_claude"] and m["capitulo"] == i)
        c["sin_confirmar"] = min(sin, c["hallazgos"])
        c["senalados_texto"] = _senalados(c["hallazgos"], c["sin_confirmar"])
    return d


def test_titulo_enorme_se_acorta():
    caps = [ResumenCapitulo(tramo(0, 54), "T" * 5000, 0.3, 1), ResumenCapitulo(tramo(56, len(TEXTO)), "Dos", 0.2, 0)]
    d = vista_ejemplo(capitulos=caps)
    assert len(d["capitulos"][0]["titulo_corto"]) == 120 and d["capitulos"][0]["titulo_corto"].endswith("…")
    assert generar_pdf(d).startswith(b"%PDF")


def test_glifos_ausentes_se_ven():
    d = vista_ejemplo()
    d["texto"] = "hola 字 mundo 漢 uno\tdos"
    d["marcas"][0]["inicio"], d["marcas"][0]["fin"] = 0, len(d["texto"])
    t = plano(texto_pdf(generar_pdf(d)))
    assert "«hola \ufffd mundo \ufffd uno dos»" in t


def test_fuente_respaldo_en_claro():
    t = plano(texto_pdf(generar_pdf(vista_ejemplo(porcentaje=None, fuente="respaldo"))))
    assert "Fuente: lectura orientativa de Claude y cifras de la base" in t


def test_vista_base_omite_capas_vacias():
    assert vista_base({"clasicos": 50000, "moderna": 0, "propia": 12, "traducida": 0, "ia_control": 0}) == [
        {"capa": "clásicos", "palabras_texto": "50.000"}, {"capa": "tus libros", "palabras_texto": "12"}]


# --- Ruta ---------------------------------------------------------------------------------


def test_ruta_pdf(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    id_tarea = analizar(cliente, modo="juez").json()["tarea"]
    estado = esperar(cliente, id_tarea)
    assert estado["estado"] == "hecho"
    r = cliente.post("/api/informe.pdf", json={"tarea": id_tarea})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    fecha = estado["informe"]["fecha"][:10]
    assert r.headers["content-disposition"] == f'attachment; filename="detectame-informe-{fecha}.pdf"'
    assert "Ningún detector es infalible" in plano(texto_pdf(r.content))


def test_ruta_pdf_libro_con_tres_capitulos(rutas):
    cliente = TestClient(app_prueba(deps(ajustes=Ajustes("x", "p", "claude-opus-5-5", 200)), rutas))
    texto = "\n\n".join(f"Capítulo {i}\n\n{parrafos(3, 60, primero=10 * i)}" for i in (1, 2, 3))
    id_tarea = analizar(cliente, texto=texto, modo="juez").json()["tarea"]
    estado = esperar(cliente, id_tarea)
    assert len(estado["informe"]["capitulos"]) == 3
    t = plano(texto_pdf(cliente.post("/api/informe.pdf", json={"tarea": id_tarea}).content))
    assert "Capítulos" in t and t.count("Capítulo 1") >= 1 and "Capítulo 3" in t


def test_ruta_pdf_tarea_desconocida(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    r = cliente.post("/api/informe.pdf", json={"tarea": "no-existe"})
    assert r.status_code == 404 and "No encuentro ese análisis" in r.json()["error"]


def test_ruta_pdf_tarea_sin_terminar(rutas):
    import threading
    from detectame.demo import ClaudeDemo

    suelta = threading.Event()

    class Lento(ClaudeDemo):
        def _create(self, **kwargs):
            suelta.wait(10)
            return super()._create(**kwargs)

    cliente = TestClient(app_prueba(deps(claude=Lento()), rutas))
    id_tarea = analizar(cliente, modo="juez").json()["tarea"]
    try:
        r = cliente.post("/api/informe.pdf", json={"tarea": id_tarea})
        assert r.status_code == 409 and "todavía no ha terminado" in r.json()["error"]
    finally:
        suelta.set()
        esperar(cliente, id_tarea)


def test_ruta_pdf_sin_cuerpo(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    assert cliente.post("/api/informe.pdf", json={}).status_code == 422


def test_ruta_pdf_solo_local(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    r = cliente.post("/api/informe.pdf", json={"tarea": "x"}, headers={"Host": "ejemplo.com"})
    assert r.status_code == 403
