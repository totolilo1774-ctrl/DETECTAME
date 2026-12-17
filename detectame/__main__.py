"""Punto de entrada de `python -m detectame` y del ejecutable empaquetado (spec §7.9)."""

import json
import logging
import logging.handlers
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Mapping
from pathlib import Path

from detectame import __version__
from detectame.config import leer_entorno
from detectame.rutas import carpeta_datos

HOST = "127.0.0.1"
PUERTO = 8765
MAX_BYTES_LOG = 1024 * 1024
COPIAS_LOG = 3
ARCHIVO_SESION = "sesion.json"
log = logging.getLogger("detectame")
_ESTILO = ("<style>body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;"
           "background:#1b1814;color:#e9e1d3;font:17px Georgia,serif}</style>")
PAGINA_CARGANDO = f"<!doctype html><meta charset='utf-8'>{_ESTILO}<p>Abriendo Detectame…</p>"
PAGINA_ERROR = (f"<!doctype html><meta charset='utf-8'>{_ESTILO}<p>Detectame no ha podido arrancar. "
                "Cierra esta ventana y vuelve a abrirlo; si se repite, mira el archivo detectame.log "
                "de tu carpeta de datos.</p>")
_OPENER_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _preparar_salidas(entorno: Mapping[str, str] | None = None) -> None:
    """Garantiza stdout/stderr válidos cuando la aplicación corre sin consola (PyInstaller --noconsole).
    Van a la nada: lo que importa (errores, trazas, excepciones sin capturar) va por el registro
    (`configurar_registro`), que es quien escribe y hace rotar detectame.log."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    destino = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = destino
    if sys.stderr is None:
        sys.stderr = destino


class _SinClaves(logging.Filter):
    """Tacha en el registro lo que parezca una clave de API (las de Anthropic empiezan por «sk-ant-»)."""

    _PATRONES = (
        (re.compile(r"sk-ant-[A-Za-z0-9_\-]+"), "sk-ant-***"),
        (re.compile(r"(?i)((?:api[_-]?key|x-api-key|authorization|clave)\s*[=:]\s*)\S+"), r"\1***"),
    )

    def _tachar(self, texto: str) -> str:
        for patron, cambio in self._PATRONES:
            texto = patron.sub(cambio, texto)
        return texto

    def filter(self, registro: logging.LogRecord) -> bool:
        registro.msg = self._tachar(registro.getMessage())
        registro.args = None
        if registro.exc_info and not registro.exc_text:
            registro.exc_text = logging.Formatter().formatException(registro.exc_info)
        if registro.exc_text:
            registro.exc_text = self._tachar(registro.exc_text)
        return True


def configurar_registro(entorno: Mapping[str, str] | None = None) -> Path | None:
    """Registro de errores en `<carpeta de datos>/detectame.log` (1 MB y 3 copias que rotan), en todos los modos.
    Recoge también las excepciones que nadie captura (hilos incluidos). Nunca se registran claves ni el
    texto de los libros: los mensajes son genéricos y las claves que se cuelen, se tachan.
    Devuelve la ruta del registro, o None si la carpeta de datos no se puede escribir."""
    raiz = logging.getLogger()
    for h in list(raiz.handlers):
        if getattr(h, "_detectame", False):
            raiz.removeHandler(h)
            h.close()
    formato = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    filtro = _SinClaves()
    ruta: Path | None = None
    manejadores: list[logging.Handler] = []
    try:
        carpeta = carpeta_datos(entorno)
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / "detectame.log"
        manejadores.append(logging.handlers.RotatingFileHandler(
            ruta, maxBytes=MAX_BYTES_LOG, backupCount=COPIAS_LOG, encoding="utf-8",
        ))
    except OSError:
        ruta = None
    if sys.stderr is not None:
        consola = logging.StreamHandler(sys.stderr)
        consola.setLevel(logging.WARNING)
        manejadores.append(consola)
    for h in manejadores:
        h._detectame = True  # type: ignore[attr-defined]
        h.setFormatter(formato)
        h.addFilter(filtro)
        raiz.addHandler(h)
    if raiz.level == logging.NOTSET or raiz.level > logging.WARNING:
        raiz.setLevel(logging.WARNING)
    log.setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)  # nada de direcciones pedidas
    logging.captureWarnings(True)

    def sin_capturar(tipo, valor, traza):
        log.critical("Error sin capturar", exc_info=(tipo, valor, traza))

    sys.excepthook = sin_capturar
    threading.excepthook = lambda a: log.critical(
        "Error sin capturar en el hilo %s", getattr(a.thread, "name", "?"),
        exc_info=(a.exc_type, a.exc_value, a.exc_traceback),
    )
    log.info("Detectame %s arranca (Python %s)", __version__, sys.version.split()[0])
    return ruta


def guardar_sesion(entorno: Mapping[str, str] | None, puerto: int, token: str) -> None:
    """Deja la contraseña de la sesión en la carpeta de datos (solo la lee el propio usuario de Windows),
    para que un segundo arranque abra otra ventana sobre el mismo programa."""
    try:
        carpeta = carpeta_datos(entorno)
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / ARCHIVO_SESION
        ruta.write_text(json.dumps({"puerto": puerto, "token": token}), encoding="utf-8")
        if os.name != "nt":
            os.chmod(ruta, 0o600)
    except OSError:
        log.warning("No he podido guardar la sesión en la carpeta de datos.", exc_info=True)


def leer_sesion(entorno: Mapping[str, str] | None, puerto: int) -> str | None:
    try:
        datos = json.loads((carpeta_datos(entorno) / ARCHIVO_SESION).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(datos, dict) and datos.get("puerto") == puerto and isinstance(datos.get("token"), str):
        return datos["token"]
    return None


def borrar_sesion(entorno: Mapping[str, str] | None, token: str) -> None:
    """Borra el archivo de sesión al cerrar, si sigue siendo el de esta sesión."""
    ruta = carpeta_datos(entorno) / ARCHIVO_SESION
    try:
        if json.loads(ruta.read_text(encoding="utf-8")).get("token") == token:
            ruta.unlink()
    except (OSError, ValueError, AttributeError):
        pass


def url_de_entrada(url: str, token: str | None) -> str:
    """Dirección con la que se abre la ventana o el navegador: /entrar cambia la contraseña por una cookie."""
    if not token:
        return url
    return f"{url.rstrip('/')}/entrar?t={urllib.parse.quote(token, safe='')}"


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


_sesion: dict[str, str] = {}  # la contraseña de la sesión de este proceso, cuando ya hay servidor


def _arrancar_servidor(puerto: int, entorno: Mapping[str, str] | None, sin_navegador: bool) -> None:
    import uvicorn

    from detectame import web

    app = web.app_desde_entorno(entorno)
    token = app.state.token
    # La ventana mantiene conexiones abiertas: sin este tope, «Salir» esperaría a que se cerraran solas.
    config = uvicorn.Config(app, host=web.HOST, port=puerto, log_config=None, timeout_graceful_shutdown=2)
    servidor = uvicorn.Server(config)
    web.registrar_servidor(servidor)

    parada = threading.Event()

    def publicar_sesion_cuando_escuche() -> None:
        # Solo cuando ESTE servidor ya escucha: si otro Detectame tenía el puerto, el bind falla y
        # este proceso no debe pisar ni borrar la sesión del que sí funciona (doble clic rápido).
        while not parada.is_set():
            if servidor.started:
                _sesion["token"] = token
                guardar_sesion(entorno, puerto, token)
                return
            parada.wait(0.1)

    threading.Thread(target=publicar_sesion_cuando_escuche, daemon=True).start()
    if not sin_navegador:
        url = url_de_entrada(f"http://{web.HOST}:{puerto}", token)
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
        if _sesion.get("token") == token:  # solo la sesión que este proceso publicó
            borrar_sesion(entorno, token)


ANCHO_RESULTADOS = 560
ALTO_RESULTADOS = 860
TITULO_RESULTADOS = "Detectame · Resultados"
# Lo que pregunta Windows al cerrar la ventana principal con trabajo que se perdería (ver `aviso_al_cerrar`).
PREGUNTA_AL_CERRAR = (
    "Hay un análisis en marcha o cambios en el texto que todavía no has llevado a ningún sitio. "
    "Si cierras Detectame ahora, se pierden. ¿Cerrar de todas formas?"
)
LOCALIZACION = {"global.quitConfirmation": PREGUNTA_AL_CERRAR}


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

    def aviso_al_cerrar(self, preguntar: bool = False) -> bool:
        """La página avisa de si hay algo que se perdería al cerrar (un análisis en marcha, cambios en el
        texto). Con eso se enciende o se apaga `confirm_close` de la ventana principal: pywebview lo mira en
        el momento de cerrar y, si está encendido, Windows enseña su propio diálogo («Aceptar»/«Cancelar»)
        con `PREGUNTA_AL_CERRAR`.

        Se elige así, y no el evento `closing`, porque no hay que preguntar nada a la página al cerrar: el
        diálogo nativo sale en el hilo de la ventana, sin esperar a JavaScript (un `evaluate_js` dentro de
        `closing` puede quedarse colgado si la página no contesta) y sin depender de que la página siga viva.
        Si la página falla y nunca llama aquí, la ventana se cierra como siempre."""
        principal = self._principal
        if principal is None or self._principal_cerrada:
            return False
        principal.confirm_close = bool(preguntar)
        return True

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
                min_size=(420, 480), text_select=True, zoomable=True,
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
        "Detectame", html=PAGINA_CARGANDO, js_api=api, width=1280, height=860, min_size=(900, 600),
        # Solo pregunta al cerrar cuando la página avisa de que hay algo que perder (`ApiVentana.aviso_al_cerrar`).
        confirm_close=False, localization=LOCALIZACION,
        zoomable=True,  # Ctrl + rueda agranda el texto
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
        # Si quien responde es otro Detectame (este no llegó a escuchar), se entra con su sesión.
        espera = time.monotonic() + 5
        token = _sesion.get("token")
        while not token and time.monotonic() < espera:
            token = _sesion.get("token") or (None if hilo.is_alive() else leer_sesion(entorno, puerto))
            time.sleep(0.1)
        ventana.load_url(url_de_entrada(url, token or leer_sesion(entorno, puerto)))
        hilo.join()
        # «Salir» cierra las dos ventanas. Se marca la principal como cerrada antes, para que el aviso
        # de cierre de la de resultados no intente hablar con una ventana a punto de desaparecer.
        api._al_cerrar_principal()
        ventana.confirm_close = False  # el autor ya ha dicho que sí en «Salir»: no se pregunta otra vez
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
        webbrowser.open(url_de_entrada(url, _sesion.get("token")))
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
        partes = urllib.parse.urlsplit(url)  # `url` puede ser la de entrada (/entrar?t=…): la API quiere la base
        api = ApiVentana(f"{partes.scheme}://{partes.netloc}")
        api._vincular(webview.create_window(
            "Detectame", url, js_api=api, width=1280, height=860, min_size=(900, 600), zoomable=True,
            confirm_close=False, localization=LOCALIZACION,
        ))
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
    configurar_registro(entorno)
    ent = leer_entorno(entorno)
    puerto = int(ent.get("DETECTAME_PUERTO", "").strip() or PUERTO)
    sin_navegador = ent.get("DETECTAME_SIN_NAVEGADOR", "").strip() == "1"
    url = f"http://{HOST}:{puerto}"

    if _salud_activa(puerto):
        # Ya hay un Detectame en marcha: otra ventana sobre el mismo programa (o el navegador si no hay ventana),
        # con la contraseña de su sesión, que ha dejado en la carpeta de datos.
        entrada = url_de_entrada(url, leer_sesion(entorno, puerto))
        if not sin_navegador and not _solo_ventana(entrada):
            webbrowser.open(entrada)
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
