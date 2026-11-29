"""Humanizador en la web (spec §7.8) y reanálisis de un capítulo."""

from fastapi.testclient import TestClient

from detectame import analisis
from detectame.analisis import Dependencias, analizar
from detectame.demo import ClaudeDemo, DetectorDemo
from detectame.metricas import cargar_rasgos
from detectame.referencia import BaseReferencia
from detectame.textos import detectar_capitulos
from tests.test_analisis import parrafos
from tests.test_humanizador import BUENAS, FRAGMENTO, TEXTO, ClaudeHumanizadorFalso, DetectorMejora
from tests.test_web import AJUSTES, app_prueba, esperar, rutas  # noqa: F401  (fixture)

RASGOS = cargar_rasgos()
LARGO = TEXTO + "\n\n" + parrafos(4, 60)  # pasa del mínimo de 80 palabras


def deps(**cambios):
    datos = dict(pangram=None, claude=ClaudeDemo(), ajustes=AJUSTES, base=None, rasgos=RASGOS, detector=DetectorDemo())
    datos.update(cambios)
    return Dependencias(**datos)


def analizado(cliente, texto=LARGO, modo="corrector", nivel="rapido"):
    r = cliente.post("/api/analizar", json={"texto": texto, "modo": modo, "nivel": nivel})
    assert r.status_code == 200, r.text
    tarea = r.json()["tarea"]
    assert esperar(cliente, tarea)["estado"] == "hecho"
    return tarea


def rango():
    i = LARGO.index(FRAGMENTO)
    return i, i + len(FRAGMENTO)


def test_humanizar_devuelve_alternativas_con_cifras(rutas):
    claude = ClaudeHumanizadorFalso(BUENAS)
    cliente = TestClient(app_prueba(deps(claude=claude, detector=DetectorMejora(0.5)), rutas))
    tarea = analizado(cliente)
    inicio, fin = rango()
    r = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": inicio, "fin": fin})
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["alternativas"]) == 3
    a = d["alternativas"][0]
    assert a["texto"] in BUENAS and "% de IA" in a["resumen_cifras"] and a["veredicto_juez"]["significado"] is True
    assert d["descartadas"] == {"cifras": 0, "sentido": 0, "trampas": 0}
    assert d["descartadas_texto"] == "Ninguna descartada."
    assert d["aviso"] == "Sin libros tuyos en la base: las propuestas no imitan tu voz."
    assert (d["inicio"], d["fin"], d["original"]) == (inicio, fin, FRAGMENTO)
    # El redactor recibe el fragmento del informe guardado en el servidor, no uno enviado por la página.
    assert f"<fragmento>\n{FRAGMENTO}\n</fragmento>" in claude.redactor()["messages"][0]["content"]


def test_humanizar_sin_supervivientes_lo_dice(rutas):
    cliente = TestClient(app_prueba(deps(claude=ClaudeHumanizadorFalso(BUENAS), detector=DetectorMejora(0.01)), rutas))
    tarea = analizado(cliente)
    inicio, fin = rango()
    d = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": inicio, "fin": fin}).json()
    assert d["alternativas"] == [] and d["aviso"] == "No he encontrado una alternativa que mejore sin traicionar el texto."
    assert d["descartadas_texto"] == "Descartadas: 4 por las cifras."


def test_humanizar_en_modo_juez_da_422(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    tarea = analizado(cliente, modo="juez")
    inicio, fin = rango()
    r = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": inicio, "fin": fin})
    assert r.status_code == 422 and "modo corrector" in r.json()["error"]
    r = cliente.post("/api/humanizar/presupuesto", json={"tarea": tarea, "inicio": inicio, "fin": fin})
    assert r.status_code == 422


def test_humanizar_sin_clave_da_422(rutas):
    cliente = TestClient(app_prueba(deps(claude=None), rutas))
    tarea = analizado(cliente)
    inicio, fin = rango()
    r = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": inicio, "fin": fin})
    assert r.status_code == 422 and r.json()["error"].startswith("Falta la clave de Anthropic")


def test_humanizar_rango_y_tarea_invalidos(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    tarea = analizado(cliente)
    assert cliente.post("/api/humanizar", json={"tarea": "nada", "inicio": 0, "fin": 5}).status_code == 404
    for inicio, fin in ((5, 5), (-1, 4), (0, len(LARGO) + 1), (10, 3)):
        r = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": inicio, "fin": fin})
        assert r.status_code == 422 and "fragmento" in r.json()["error"]
    r = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": 0, "fin": len(LARGO)})
    assert r.status_code == 422 and "demasiado largo" in r.json()["error"]


def test_humanizar_tarea_sin_terminar_da_409(rutas):
    app = app_prueba(deps(), rutas)
    from detectame.web import Tarea

    app.state.detectame.tareas["x"] = Tarea(total=1)
    r = TestClient(app).post("/api/humanizar", json={"tarea": "x", "inicio": 0, "fin": 5})
    assert r.status_code == 409


def test_presupuesto_del_humanizador(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    tarea = analizado(cliente)
    inicio, fin = rango()
    d = cliente.post("/api/humanizar/presupuesto", json={"tarea": tarea, "inicio": inicio, "fin": fin}).json()
    assert d["resumen"].startswith("Esto hace hasta 5 llamadas a Claude (")


def test_humanizar_en_demo_propone_algo(rutas):
    """El redactor y el juez de demostración construyen alternativas a partir del fragmento."""
    cliente = TestClient(app_prueba(deps(), rutas))
    tarea = analizado(cliente)
    inicio, fin = rango()
    d = cliente.post("/api/humanizar", json={"tarea": tarea, "inicio": inicio, "fin": fin}).json()
    assert d["alternativas"], d
    for a in d["alternativas"]:
        assert a["texto"] != FRAGMENTO and "% de IA" in a["resumen_cifras"]


def test_estado_dice_si_hay_humanizador(rutas):
    assert TestClient(app_prueba(deps(), rutas)).get("/api/estado").json()["claude"] is True


# --- Reanalizar un capítulo -----------------------------------------------------------------

CAP1 = "Capítulo 1\n\n" + parrafos(2, 60, primero=10)
CAP2 = "Capítulo 2\n\n" + parrafos(2, 60, primero=20)
CAP3 = "Capítulo 3\n\n" + parrafos(2, 60, primero=30)
LIBRO = "\n\n".join([CAP1, CAP2, CAP3])


def test_reanalizar_capitulo_empalma_el_informe(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    tarea = analizado(cliente, texto=LIBRO)
    nuevo = "Capítulo 2\n\n" + parrafos(3, 50, primero=40)
    r = cliente.post("/api/reanalizar-capitulo", json={"tarea": tarea, "capitulo": 1, "texto": nuevo})
    assert r.status_code == 200, r.text
    estado = esperar(cliente, r.json()["tarea"])
    assert estado["estado"] == "hecho", estado
    inf = estado["informe"]
    assert inf["texto"] == "\n\n".join([CAP1, nuevo, CAP3])
    assert [c["titulo"] for c in inf["capitulos"]] == ["Capítulo 1", "Capítulo 2", "Capítulo 3"]
    for g in inf["grupos"]:  # todas las posiciones apuntan al texto nuevo
        assert inf["texto"][g["inicio"]:g["fin"]].strip()
    c3 = inf["capitulos"][2]["tramo"]
    assert inf["texto"][c3["inicio"]:c3["fin"]] == CAP3
    assert any("veredicto" in a for a in inf["avisos"])


def test_reanalizar_capitulo_errores(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    tarea = analizado(cliente, texto=LIBRO)
    r = cliente.post("/api/reanalizar-capitulo", json={"tarea": tarea, "capitulo": 7, "texto": CAP2})
    assert r.status_code == 422 and "capítulo" in r.json()["error"]
    r = cliente.post("/api/reanalizar-capitulo", json={"tarea": tarea, "capitulo": 1, "texto": "Corto."})
    assert r.status_code == 422 and "corto" in r.json()["error"]
    r = cliente.post("/api/reanalizar-capitulo", json={"tarea": "nada", "capitulo": 0, "texto": CAP2})
    assert r.status_code == 404


def test_empalmar_capitulo_desplaza_y_sustituye(tmp_path):
    base = BaseReferencia(tmp_path / "b.sqlite")
    d = Dependencias(pangram=None, claude=None, ajustes=AJUSTES, base=base, rasgos=RASGOS, detector=DetectorDemo())
    viejo = analizar(LIBRO, "corrector", d, nivel="rapido")
    cap = detectar_capitulos(LIBRO)[1]
    nuevo_txt = "Capítulo 2\n\n" + parrafos(4, 40, primero=50)
    nuevo = analizar(nuevo_txt, "corrector", d, nivel="rapido")
    empalmado = analisis.empalmar_capitulo(viejo, cap, nuevo)
    assert empalmado.texto == LIBRO[:cap.inicio] + nuevo_txt + LIBRO[cap.fin:]
    for p in empalmado.predicciones + [m for m in empalmado.metricas]:
        assert empalmado.texto[p.tramo.inicio:p.tramo.fin] == p.tramo.texto
    assert len(empalmado.capitulos) == 3 and empalmado.veredicto == viejo.veredicto
