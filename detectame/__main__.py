"""Punto de entrada de `python -m detectame` y del ejecutable empaquetado (spec §7.9)."""

import json
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Mapping

from detectame.config import leer_entorno
from detectame.rutas import carpeta_datos

HOST = "127.0.0.1"
PUERTO = 8765
MAX_BYTES_LOG = 1024 * 1024
_ESTILO = ("<style>body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;"
           "background:#1b1814;color:#e9e1d3;font:17px Georgia,serif}</style>")
PAGINA_CARGANDO = f"<!doctype html><meta charset='utf-8'>{_ESTILO}<p>Abriendo Detectame…</p>"
PAGINA_ERROR = (f"<!doctype html><meta charset='utf-8'>{_ESTILO}<p>Detectame no ha podido arrancar. "
                "Cierra esta ventana y vuelve a abrirlo; si se repite, mira el archivo detectame.log "
                "de tu carpeta de datos.</p>")
_OPENER_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _preparar_salidas(entorno: Mapping[str, str] | None = None) -> None:
    """Garantiza stdout/stderr válidos cuando la aplicación corre sin consola (PyInstaller --noconsole)."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        carpeta = carpeta_datos(entorno)
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta_log = carpeta / "detectame.log"
        modo = "w" if ruta_log.exists() and ruta_log.stat().st_size > MAX_BYTES_LOG else "a"
        destino = open(ruta_log, modo, encoding="utf-8", buffering=1)
    except OSError:
        destino = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = destino
    if sys.stderr is None:
        sys.stderr = destino


def _salud_activa(puerto: int, timeout: float = 0.5) -> bool:
    """Devuelve True si ya hay una instancia de Detectame respondiendo en `127.0.0.1:<puerto>`."""
    url = f"http://{HOST}:{puerto}/api/salud"
    try:
        with _OPENER_LOCAL.open(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            datos = json.loads(resp.read().decode("utf-8"))
            return bool(isinstance(datos, dict) and datos.get("ok") is True)
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return False


def _abrir_navegador_cuando_listo(
    url: str,
    puerto: int,
    parada: threading.Event,
    espera_max: float = 15.0,
) -> None:
    limite = time.monotonic() + espera_max
    while not parada.is_set() and time.monotonic() < limite:
        if _salud_activa(puerto, timeout=0.4):
            webbrowser.open(url)
            return
        parada.wait(0.15)


def _arrancar_servidor(puerto: int, entorno: Mapping[str, str] | None, sin_navegador: bool) -> None:
    import uvicorn

    from detectame import web

    app = web.app_desde_entorno(entorno)
    # La ventana mantiene conexiones abiertas: sin este tope, «Salir» esperaría a que se cerraran solas.
    config = uvicorn.Config(app, host=web.HOST, port=puerto, log_config=None, timeout_graceful_shutdown=2)
    servidor = uvicorn.Server(config)
    web.registrar_servidor(servidor)

    parada = threading.Event()
    if not sin_navegador:
        url = f"http://{web.HOST}:{puerto}"
        threading.Thread(
            target=_abrir_navegador_cuando_listo,
            args=(url, puerto, parada),
            daemon=True,
        ).start()

    try:
        servidor.run()
    finally:
        parada.set()
        web.registrar_servidor(None)


ANCHO_RESULTADOS = 560
ALTO_RESULTADOS = 860
TITULO_RESULTADOS = "Detectame · Resultados"


def _escala_pantalla() -> float:
    """Escalado de Windows (1,5 con «150 %»). Fuera de Windows, o si no se puede saber, 1."""
    try:
        import ctypes

        return ctypes.windll.user32.GetDpiForSystem() / 96
    except Exception:
        return 1.0


class ApiVentana:
    """Lo que la página puede pedir a la ventana nativa: `window.pywebview.api.abrir_resultados(id)`.

    pywebview publica los métodos y atributos sin guion bajo; por eso todo lo demás va con guion bajo."""

    def __init__(self, url_base: str) -> None:
        self._url_base = url_base.rstrip("/")
        self._principal = None
        self._resultados = None
        self._url_resultados: str | None = None
        self._minimizada = False
        self._principal_cerrada = False
        self._cerrojo = threading.Lock()

    def _vincular(self, principal) -> None:
        """Asocia la ventana principal: al cerrarse, se cierra también la de resultados."""
        self._principal = principal
        principal.events.closed += self._al_cerrar_principal

    def abrir_resultados(self, de: str = "") -> bool:
        """Abre la ventana de resultados, o la vuelve a enseñar si ya existe."""
        import webview

        url = f"{self._url_base}/resultados" + (f"?de={urllib.parse.quote(str(de), safe='')}" if de else "")
        with self._cerrojo:
            ventana = self._resultados
            if ventana is not None:
                try:
                    if url != self._url_resultados:
                        ventana.load_url(url)
                        self._url_resultados = url
                    if self._minimizada:
                        ventana.restore()
                    ventana.show()
                    return True
                except Exception:
                    logging.warning("La ventana de resultados no responde; se abre otra.", exc_info=True)
                    self._resultados = None
            x, y, ancho, alto = self._posicion()
            ventana = webview.create_window(
                TITULO_RESULTADOS, url, width=ancho, height=alto, x=x, y=y,
                min_size=(420, 480), text_select=True,
            )
            if ventana is None:
                return False
            self._resultados = ventana
            self._url_resultados = url
            self._minimizada = False
            ventana.events.closed += lambda v=ventana: self._al_cerrar_resultados(v)
            ventana.events.minimized += self._al_minimizar
            ventana.events.restored += self._al_restaurar
            return True

    def _posicion(self) -> tuple[int | None, int | None, int, int]:
        """A la derecha de la principal, sin salirse de la pantalla; si no cabe, pegada al borde derecho.

        Ojo con las unidades: pywebview da las pantallas en píxeles reales y las ventanas en puntos
        escalados (con Windows al 150 %, 1920 píxeles son 1280 puntos). Se pasa todo a puntos."""
        ancho, alto = ANCHO_RESULTADOS, ALTO_RESULTADOS
        principal = self._principal
        try:
            import webview

            # La escala de la propia ventana (la que usa pywebview para sus medidas); si no, la del sistema.
            escala = getattr(getattr(principal, "native", None), "_scale", None) or _escala_pantalla() or 1.0
            pantallas = [
                (s.x / escala, s.y / escala, s.width / escala, s.height / escala) for s in (webview.screens or [])
            ]
            px, py = (int(principal.x), int(principal.y)) if principal is not None else (None, None)
            minimizada = px is None or px <= -10000  # Windows aparca ahí las ventanas minimizadas
            if not pantallas:
                return (None, None, ancho, alto) if minimizada else (px + int(principal.width), py, ancho, alto)
            p = pantallas[0]
            if not minimizada:
                for c in pantallas:
                    if c[0] <= px < c[0] + c[2]:
                        p = c
                        break
            sx, sy, sw, sh = p
            ancho, alto = min(ancho, int(sw)), min(alto, int(sh))
            x = sx + sw - ancho if minimizada else px + int(principal.width)
            y = sy if minimizada else py
            x = max(sx, min(x, sx + sw - ancho))
            y = max(sy, min(y, sy + sh - alto))
            return int(x), int(y), ancho, alto
        except Exception:
            logging.warning("No he podido calcular dónde poner la ventana de resultados.", exc_info=True)
            return None, None, ancho, alto

    def _al_minimizar(self) -> None:
        self._minimizada = True

    def _al_restaurar(self) -> None:
        self._minimizada = False

    def _al_cerrar_resultados(self, ventana=None) -> None:
        with self._cerrojo:
            if ventana is not None and ventana is not self._resultados:
                return  # aviso tardío de una ventana ya sustituida: la nueva sigue viva
            self._resultados = None
            self._url_resultados = None
        principal = self._principal
        if principal is not None and not self._principal_cerrada:
            # La página principal vuelve a enseñar su columna de resultados aunque la otra no se haya despedido.
            try:
                principal.evaluate_js("window.detectameResultadosCerrada && window.detectameResultadosCerrada()")
            except Exception:
                pass

    def _al_cerrar_principal(self) -> None:
        self._principal_cerrada = True
        self._cerrar_resultados()

    def _cerrar_resultados(self) -> None:
        with self._cerrojo:
            ventana, self._resultados = self._resultados, None
            self._url_resultados = None
        if ventana is not None:
            try:
                ventana.destroy()
            except Exception:
                pass


def _abrir_ventana(url: str, puerto: int, entorno: Mapping[str, str] | None) -> bool:
    """Abre Detectame en su propia ventana (pywebview sobre WebView2, el motor de Edge que trae Windows).

    El servidor corre en un hilo; al cerrar la ventana se apaga, y si el servidor se apaga solo
    (botón «Salir»), se cierra la ventana. Devuelve False si no hay ventana posible, para que
    `main` vuelva al navegador de siempre."""
    if not _hay_webview2():
        return False
    import webview

    hilo = threading.Thread(target=_arrancar_servidor, args=(puerto, entorno, True), daemon=True)
    hilo.start()

    webview.settings["ALLOW_DOWNLOADS"] = True  # el PDF del juez se descarga desde la ventana
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    # La ventana sale al instante con un aviso; la aplicación tarda unos segundos en estar lista.
    api = ApiVentana(url)
    ventana = webview.create_window(
        "Detectame", html=PAGINA_CARGANDO, js_api=api, width=1280, height=860, min_size=(900, 600), confirm_close=False,
    )
    api._vincular(ventana)

    def cargar_y_vigilar() -> None:
        limite = time.monotonic() + 120
        while not _salud_activa(puerto, timeout=0.4):
            if not hilo.is_alive() or time.monotonic() > limite:
                logging.error("El servidor no ha arrancado.")
                ventana.load_html(PAGINA_ERROR)
                return
            time.sleep(0.2)
        ventana.load_url(url)
        hilo.join()
        # «Salir» cierra las dos ventanas. Se marca la principal como cerrada antes, para que el aviso
        # de cierre de la de resultados no intente hablar con una ventana a punto de desaparecer.
        api._al_cerrar_principal()
        try:
            ventana.destroy()
        except Exception:
            pass

    def al_arrancar() -> None:
        threading.Thread(target=cargar_y_vigilar, daemon=True).start()

    try:
        webview.start(al_arrancar, gui="edgechromium", private_mode=False)
    except Exception:
        logging.exception("No se ha podido abrir la ventana; se abre el navegador.")
        webbrowser.open(url)
        hilo.join()
        return True
    _parar_servidor()
    hilo.join(timeout=10)
    return True


def _hay_webview2() -> bool:
    """True si hay pywebview y el motor de Edge (WebView2). Sin él, pywebview caería en el motor de
    Internet Explorer, que no puede con la página: mejor el navegador."""
    try:
        import webview  # noqa: F401
        from webview.platforms.winforms import _is_chromium

        return bool(_is_chromium())
    except Exception:
        logging.warning("Sin ventana propia (falta pywebview o WebView2); se usa el navegador.", exc_info=True)
        return False


def _solo_ventana(url: str) -> bool:
    if not _hay_webview2():
        return False
    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        api = ApiVentana(url)
        api._vincular(webview.create_window("Detectame", url, js_api=api, width=1280, height=860, min_size=(900, 600)))
        webview.start(gui="edgechromium", private_mode=False)
        return True
    except Exception:
        logging.warning("No se ha podido abrir otra ventana.", exc_info=True)
        return False


def _parar_servidor() -> None:
    from detectame import web

    servidor = getattr(web, "_servidor_activo", None)
    if servidor is not None:
        servidor.should_exit = True


def main(entorno: Mapping[str, str] | None = None) -> int:
    _preparar_salidas(entorno)
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    ent = leer_entorno(entorno)
    puerto = int(ent.get("DETECTAME_PUERTO", "").strip() or PUERTO)
    sin_navegador = ent.get("DETECTAME_SIN_NAVEGADOR", "").strip() == "1"
    url = f"http://{HOST}:{puerto}"

    if _salud_activa(puerto):
        # Ya hay un Detectame en marcha: otra ventana sobre el mismo programa (o el navegador si no hay ventana).
        if not sin_navegador and not _solo_ventana(url):
            webbrowser.open(url)
        return 0

    if not sin_navegador and ent.get("DETECTAME_NAVEGADOR", "").strip() != "1":
        if _abrir_ventana(url, puerto, entorno):
            return 0
    _arrancar_servidor(puerto, entorno, sin_navegador)
    return 0


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()  # los procesos de «Recalcular» no deben arrancar otro Detectame
    raise SystemExit(main())
