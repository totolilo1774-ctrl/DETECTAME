import sys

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


def test_preparar_salidas_trunca_log_grande(monkeypatch, tmp_path):
    ruta_log = tmp_path / "detectame.log"
    ruta_log.write_text("x" * (lanzador.MAX_BYTES_LOG + 100), encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    lanzador._preparar_salidas({"DETECTAME_DATOS": str(tmp_path)})
    try:
        assert sys.stdout is not None and sys.stderr is not None
        assert ruta_log.stat().st_size == 0
    finally:
        if sys.stdout is not None and not sys.stdout.closed:
            sys.stdout.close()
