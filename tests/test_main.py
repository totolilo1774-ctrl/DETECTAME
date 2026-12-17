import pytest
import sys
from types import ModuleType, SimpleNamespace

import uvicorn

from detectame import __main__ as lanzador


def test_instancia_unica_abre_navegador_y_no_arranca_servidor(monkeypatch):
    abiertas = []
    arrancado = []

    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: True)
    monkeypatch.setattr(lanzador.webbrowser, "open", lambda url: abiertas.append(url))
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: arrancado.append(1))
    monkeypatch.setattr(lanzador, "_solo_ventana", lambda url: False)  # sin ventana posible: navegador

    codigo = lanzador.main({"DETECTAME_PUERTO": "8765"})
    assert codigo == 0
    assert abiertas == ["http://127.0.0.1:8765"]
    assert not arrancado


def test_instancia_unica_abre_otra_ventana(monkeypatch):
    ventanas, abiertas = [], []
    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: True)
    monkeypatch.setattr(lanzador.webbrowser, "open", lambda url: abiertas.append(url))
    monkeypatch.setattr(lanzador, "_solo_ventana", lambda url: ventanas.append(url) or True)
    assert lanzador.main({"DETECTAME_PUERTO": "8765"}) == 0
    assert ventanas == ["http://127.0.0.1:8765"] and abiertas == []


def test_primer_arranque_usa_ventana_y_si_no_puede_el_servidor(monkeypatch):
    llamadas = []
    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: False)
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: llamadas.append("servidor"))
    monkeypatch.setattr(lanzador, "_abrir_ventana", lambda url, puerto, ent: llamadas.append("ventana") or True)
    assert lanzador.main({"DETECTAME_PUERTO": "8765"}) == 0
    assert llamadas == ["ventana"]
    llamadas.clear()
    monkeypatch.setattr(lanzador, "_abrir_ventana", lambda url, puerto, ent: llamadas.append("ventana") or False)
    assert lanzador.main({"DETECTAME_PUERTO": "8765"}) == 0
    assert llamadas == ["ventana", "servidor"]
    llamadas.clear()
    assert lanzador.main({"DETECTAME_PUERTO": "8765", "DETECTAME_NAVEGADOR": "1"}) == 0
    assert llamadas == ["servidor"]


def test_abrir_ventana_sin_pywebview_vuelve_al_navegador(monkeypatch):
    import builtins

    real = builtins.__import__

    def falso(nombre, *a, **kw):
        if nombre == "webview":
            raise ImportError("sin pywebview")
        return real(nombre, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", falso)
    assert lanzador._abrir_ventana("http://127.0.0.1:1", 1, {}) is False


# --- Ventana de resultados (pywebview falso: en las pruebas no se abre ninguna ventana) ----------

class EventoFalso:
    def __init__(self):
        self.manejadores = []

    def __iadd__(self, f):
        self.manejadores.append(f)
        return self

    def set(self):
        for f in list(self.manejadores):
            f()


class VentanaFalsa:
    def __init__(self, titulo, url=None, html=None, js_api=None, width=800, height=600, x=None, y=None, **opciones):
        self.titulo, self.url, self.html, self.js_api = titulo, url, html, js_api
        self.width, self.height, self.x, self.y = width, height, x, y
        self.opciones = opciones
        self.events = SimpleNamespace(closed=EventoFalso(), minimized=EventoFalso(), restored=EventoFalso())
        self.llamadas = []
        self.scripts = []

    def load_url(self, url):
        self.llamadas.append(("load_url", url))
        self.url = url

    def load_html(self, html):
        self.llamadas.append(("load_html", html))

    def show(self):
        self.llamadas.append(("show",))

    def restore(self):
        self.llamadas.append(("restore",))

    def destroy(self):
        self.llamadas.append(("destroy",))
        self.events.closed.set()

    def evaluate_js(self, script):
        self.scripts.append(script)


@pytest.fixture(autouse=True)
def _sin_registro_ni_sesion_reales(monkeypatch):
    """Las pruebas no escriben en el registro ni leen la sesión de la carpeta de datos de verdad."""
    monkeypatch.setattr(lanzador, "configurar_registro", lambda entorno=None: None)
    monkeypatch.setattr(lanzador, "leer_sesion", lambda entorno, puerto: None)


@pytest.fixture(autouse=True)
def _sin_escala(monkeypatch):
    """Por defecto, pantalla al 100 %: las pruebas no dependen del escalado del ordenador que las corre."""
    monkeypatch.setattr(lanzador, "_escala_pantalla", lambda: 1.0, raising=False)


def webview_falso(monkeypatch, pantallas=()):
    modulo = ModuleType("webview")
    modulo.settings = {}
    modulo.screens = list(pantallas)
    modulo.ventanas = []

    def create_window(*a, **kw):
        v = VentanaFalsa(*a, **kw)
        modulo.ventanas.append(v)
        return v

    modulo.create_window = create_window
    modulo.start = lambda *a, **kw: None
    monkeypatch.setitem(sys.modules, "webview", modulo)
    return modulo


def principal_falsa(x=100, y=50, width=1280, height=860):
    return VentanaFalsa("Detectame", x=x, y=y, width=width, height=height)


def test_abrir_resultados_crea_la_ventana_a_la_derecha(monkeypatch):
    webview = webview_falso(monkeypatch, [SimpleNamespace(x=0, y=0, width=3000, height=1600)])
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    api._vincular(principal_falsa())
    assert api.abrir_resultados("abc 1") is True
    (v,) = webview.ventanas
    assert v.titulo == "Detectame · Resultados"
    assert v.url == "http://127.0.0.1:8799/resultados?de=abc%201"
    assert (v.width, v.height) == (560, 860)
    assert (v.x, v.y) == (100 + 1280, 50)


def test_abrir_resultados_sin_salirse_de_la_pantalla(monkeypatch):
    webview = webview_falso(monkeypatch, [SimpleNamespace(x=0, y=0, width=1920, height=1080)])
    api = lanzador.ApiVentana("http://127.0.0.1:8799/")
    api._vincular(principal_falsa(x=200, y=400))
    api.abrir_resultados("")
    (v,) = webview.ventanas
    assert v.url == "http://127.0.0.1:8799/resultados"
    assert (v.x, v.y) == (1920 - 560, 1080 - 860)


def test_abrir_resultados_dos_veces_la_vuelve_a_ensenar(monkeypatch):
    webview = webview_falso(monkeypatch)
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    api._vincular(principal_falsa())
    api.abrir_resultados("a")
    (v,) = webview.ventanas
    assert api.abrir_resultados("a") is True
    assert len(webview.ventanas) == 1 and v.llamadas == [("show",)]
    v.events.minimized.set()
    api.abrir_resultados("b")  # la principal se ha recargado con otro id: se lleva la ventana a su dirección
    assert v.llamadas[1:] == [("load_url", "http://127.0.0.1:8799/resultados?de=b"), ("restore",), ("show",)]


def test_cerrar_resultados_avisa_a_la_principal_y_permite_abrir_otra(monkeypatch):
    webview = webview_falso(monkeypatch)
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    principal = principal_falsa()
    api._vincular(principal)
    api.abrir_resultados("a")
    webview.ventanas[0].events.closed.set()  # el autor cierra la ventana de resultados
    assert principal.scripts and "detectameResultadosCerrada" in principal.scripts[0]
    api.abrir_resultados("a")
    assert len(webview.ventanas) == 2


def test_cerrar_la_principal_cierra_la_de_resultados(monkeypatch):
    webview = webview_falso(monkeypatch)
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    principal = principal_falsa()
    api._vincular(principal)
    api.abrir_resultados("a")
    principal.events.closed.set()
    assert webview.ventanas[0].llamadas == [("destroy",)]
    assert principal.scripts == []  # la principal ya no está para recibir avisos


def test_la_api_solo_publica_abrir_resultados_y_el_aviso_al_cerrar():
    publicos = [n for n in dir(lanzador.ApiVentana("http://x")) if not n.startswith("_")]
    assert publicos == ["abrir_resultados", "aviso_al_cerrar"]


def test_la_ventana_pregunta_al_cerrar_solo_si_la_pagina_avisa(monkeypatch):
    webview = webview_falso(monkeypatch)
    monkeypatch.setattr(lanzador, "_hay_webview2", lambda: True)
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: None)
    monkeypatch.setattr(lanzador, "_parar_servidor", lambda: None)
    lanzador._abrir_ventana("http://127.0.0.1:8799", 8799, {})
    (principal,) = webview.ventanas
    # Al abrir no pregunta; el diálogo de Windows, en español.
    assert principal.opciones["confirm_close"] is False
    pregunta = principal.opciones["localization"]["global.quitConfirmation"]
    assert pregunta == lanzador.PREGUNTA_AL_CERRAR and "se pierden" in pregunta and pregunta.endswith("?")
    api = principal.js_api
    assert api.aviso_al_cerrar(True) is True and principal.confirm_close is True
    assert api.aviso_al_cerrar(False) is True and principal.confirm_close is False
    principal.events.closed.set()
    assert api.aviso_al_cerrar(True) is False  # ya cerrada: no se toca


def test_salir_no_vuelve_a_preguntar_al_cerrar(monkeypatch):
    webview = webview_falso(monkeypatch)
    monkeypatch.setattr(lanzador, "_hay_webview2", lambda: True)
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: None)
    monkeypatch.setattr(lanzador, "_parar_servidor", lambda: None)
    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: True)
    monkeypatch.setitem(lanzador._sesion, "token", "tok")
    hilos = []
    def start(f=None, *a, **kw):
        webview.ventanas[0].js_api.aviso_al_cerrar(True)  # la página tenía trabajo a medias…
        f()

    monkeypatch.setattr(webview, "start", start)
    real = lanzador.threading.Thread

    class HiloInmediato(real):
        def start(self):
            hilos.append(self)
            super().start()

    monkeypatch.setattr(lanzador.threading, "Thread", HiloInmediato)
    lanzador._abrir_ventana("http://127.0.0.1:8799", 8799, {})
    for h in hilos:
        h.join(timeout=5)
    (principal,) = webview.ventanas
    # …pero el autor ya ha confirmado en «Salir» (el servidor se ha apagado): se cierra sin otra pregunta.
    assert ("destroy",) in principal.llamadas
    assert principal.confirm_close is False


def test_abrir_ventana_pasa_la_api_a_la_principal(monkeypatch):
    webview = webview_falso(monkeypatch)
    monkeypatch.setattr(lanzador, "_hay_webview2", lambda: True)
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: None)
    monkeypatch.setattr(lanzador, "_parar_servidor", lambda: None)
    assert lanzador._abrir_ventana("http://127.0.0.1:8799", 8799, {}) is True
    (principal,) = webview.ventanas
    assert isinstance(principal.js_api, lanzador.ApiVentana)
    assert principal.js_api._principal is principal
    assert webview.settings["ALLOW_DOWNLOADS"] is True  # el PDF también se descarga desde la de resultados


def test_instancia_unica_respeta_sin_navegador(monkeypatch):
    abiertas = []
    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: True)
    monkeypatch.setattr(lanzador.webbrowser, "open", lambda url: abiertas.append(url))
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no debe arrancar")))

    codigo = lanzador.main({"DETECTAME_PUERTO": "8765", "DETECTAME_SIN_NAVEGADOR": "1"})
    assert codigo == 0
    assert abiertas == []


def test_arranque_seguro_sin_stdout_ni_stderr(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path))

    ejecutado = []

    class ServidorFalso:
        def __init__(self, config):
            self.config = config
            self.should_exit = False

        def run(self):
            assert sys.stdout is not None and sys.stderr is not None
            assert self.config.log_config is None
            ejecutado.append((self.config.host, self.config.port))

    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: False)
    monkeypatch.setattr(uvicorn, "Server", ServidorFalso)

    codigo = lanzador.main({"DETECTAME_DATOS": str(tmp_path), "DETECTAME_SIN_NAVEGADOR": "1", "DETECTAME_PUERTO": "8799"})
    assert codigo == 0
    assert ejecutado == [("127.0.0.1", 8799)]


def test_preparar_salidas_sin_consola_no_toca_el_registro(monkeypatch, tmp_path):
    """Sin consola, stdout y stderr van a la nada: lo que importa va por el registro (que rota)."""
    ruta_log = tmp_path / "detectame.log"
    ruta_log.write_text("previo", encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    lanzador._preparar_salidas({"DETECTAME_DATOS": str(tmp_path)})
    try:
        assert sys.stdout is not None and sys.stderr is not None
        sys.stderr.write("algo")
        assert ruta_log.read_text(encoding="utf-8") == "previo"
    finally:
        if sys.stdout is not None and not sys.stdout.closed:
            sys.stdout.close()


def test_abrir_resultados_con_pantalla_escalada_al_150(monkeypatch):
    """Caso real del ThinkPad: pywebview da la pantalla en píxeles (1920 × 1080) y las ventanas en
    puntos escalados (1280 × 720). La ventana de resultados tiene que caer dentro de los 1280 puntos."""
    webview = webview_falso(monkeypatch, [SimpleNamespace(x=0, y=0, width=1920, height=1080)])
    monkeypatch.setattr(lanzador, "_escala_pantalla", lambda: 1.5)
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    api._vincular(principal_falsa(x=0, y=0, width=1280, height=720))
    assert api.abrir_resultados("abc") is True
    (v,) = webview.ventanas
    assert 0 <= v.x and v.x + v.width <= 1280
    assert 0 <= v.y and v.y + v.height <= 720


def test_abrir_resultados_con_la_principal_minimizada(monkeypatch):
    webview = webview_falso(monkeypatch, [SimpleNamespace(x=0, y=0, width=1920, height=1080)])
    monkeypatch.setattr(lanzador, "_escala_pantalla", lambda: 1.5)
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    api._vincular(principal_falsa(x=-21333, y=-21333, width=160, height=28))
    api.abrir_resultados("abc")
    (v,) = webview.ventanas
    assert 0 <= v.x and v.x + v.width <= 1280


# --- Contraseña de la sesión y tamaño del texto ---------------------------------------------

def test_url_de_entrada_lleva_la_contrasena():
    assert lanzador.url_de_entrada("http://127.0.0.1:8765", None) == "http://127.0.0.1:8765"
    assert lanzador.url_de_entrada("http://127.0.0.1:8765/", "a b") == "http://127.0.0.1:8765/entrar?t=a%20b"


def test_sesion_se_guarda_y_se_lee_por_puerto(tmp_path, monkeypatch):
    from detectame.__main__ import borrar_sesion, guardar_sesion

    monkeypatch.undo()  # la fixture automática sustituye leer_sesion: aquí se prueba la de verdad
    entorno = {"DETECTAME_DATOS": str(tmp_path)}
    guardar_sesion(entorno, 8799, "tok")
    assert lanzador.leer_sesion(entorno, 8799) == "tok"
    assert lanzador.leer_sesion(entorno, 8798) is None
    borrar_sesion(entorno, "otro")  # solo borra la suya
    assert lanzador.leer_sesion(entorno, 8799) == "tok"
    borrar_sesion(entorno, "tok")
    assert lanzador.leer_sesion(entorno, 8799) is None


def test_segunda_instancia_abre_con_la_contrasena_de_la_primera(monkeypatch):
    abiertas = []
    monkeypatch.setattr(lanzador, "_salud_activa", lambda puerto, timeout=0.5: True)
    monkeypatch.setattr(lanzador, "leer_sesion", lambda entorno, puerto: "tok")
    monkeypatch.setattr(lanzador.webbrowser, "open", lambda url: abiertas.append(url))
    monkeypatch.setattr(lanzador, "_solo_ventana", lambda url: False)
    assert lanzador.main({"DETECTAME_PUERTO": "8765"}) == 0
    assert abiertas == ["http://127.0.0.1:8765/entrar?t=tok"]


def test_las_ventanas_dejan_agrandar_el_texto(monkeypatch):
    webview = webview_falso(monkeypatch)
    monkeypatch.setattr(lanzador, "_hay_webview2", lambda: True)
    monkeypatch.setattr(lanzador, "_arrancar_servidor", lambda *a, **kw: None)
    monkeypatch.setattr(lanzador, "_parar_servidor", lambda: None)
    lanzador._abrir_ventana("http://127.0.0.1:8799", 8799, {})
    (principal,) = webview.ventanas
    assert principal.opciones.get("zoomable") is True
    api = lanzador.ApiVentana("http://127.0.0.1:8799")
    api._vincular(principal_falsa())
    api.abrir_resultados("a")
    assert webview.ventanas[-1].opciones.get("zoomable") is True
    webview.ventanas.clear()
    assert lanzador._solo_ventana("http://127.0.0.1:8799") is True
    assert webview.ventanas[0].opciones.get("zoomable") is True
