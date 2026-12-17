"""Generación del informe PDF del modo juez (spec §7.4, §7.6 y §7.7).

Usa `fpdf2` con las fuentes DejaVuSans incluidas en `detectame/fuentes/` para asegurar
comillas latinas «», rayas —, tildes, ñ y símbolos (€, →, ·).
"""

import math
import re
import unicodedata
from collections.abc import Mapping
from types import SimpleNamespace

from fpdf import FPDF

from detectame import __version__
from detectame.analisis import Informe
from detectame.anexo import cargar_anexo
from detectame.formato import num, pct
from detectame.metricas import METRICAS, Rasgo, cargar_rasgos
from detectame.preferencias import VARIEDADES, nombre_variedad
from detectame.referencia import CAPAS, CAPAS_ORIGINALES
from detectame.rutas import ruta_paquete
from detectame.textos import Tramo, contar_palabras
from detectame.veredicto import FIABILIDAD_SIN_MEDIR
from detectame.vista import (
    SIN_CIFRA,
    _capitulo,
    _grupos,
    _marcas,
    _porcentaje,
    _sin_repetir,
    _veredicto,
    fecha_texto,
    vista_informe,
)

CARPETA_FUENTES = ruta_paquete("fuentes")
FAMILIA = "DejaVu"
_SIN_GLIFO = "□"  # □: sustituye a lo que DejaVu no sabe dibujar (emojis)
MAX_MARCAS_PDF = 5000
TITULO_BASE_UTILIZADA = "Base de referencia utilizada"
TITULO_BASE_ACTUAL = "Base de referencia actual (al exportar)"
_DECIMAL_UNITARIO = re.compile(r"^[01](?:[.,]\d+)?$")

NOMBRES_CAPA = {
    "clasicos": "clásicos",
    "moderna": "moderna",
    "propia": "tus libros",
    "traducida": "traducciones",
    "ia_control": "IA de control",
}

NOTA_LIMITES = "Nota de límites: ningún detector es infalible. Este informe es un indicio, no una prueba concluyente."
AVISO_USO = "Para uso literario y editorial. No es una prueba concluyente ni sirve para decidir sanciones académicas."
NOTA_USO_RESPONSABLE = (
    "Este informe es una estimación automática. No prueba quién escribió el texto ni si se usó inteligencia "
    "artificial. Los detectores se equivocan, también con personas que escriben de forma sencilla, con quienes "
    "escriben en una lengua que no es la suya y con textos muy corregidos. No uses este informe como única base "
    "para acusar, sancionar, suspender, rechazar o despedir a nadie. Antes de decidir, una persona debe revisar "
    "el texto, hablar con su autor y darle ocasión de explicarse. La persona evaluada tiene derecho a saber que "
    "se ha usado esta herramienta."
)
TITULO_FIABILIDAD = "Fiabilidad del detector propio"
NOTA_SIN_PRUEBAS = "Ninguna prueba confirmada en este análisis."
NOTA_GRUPOS_RAPIDO = "Sin lectura de Claude: estos son los grupos de párrafos que el detector propio marca."
NOTA_INDICIOS = "Claude los señala, pero ni Pangram ni el detector propio dan a ese tramo una puntuación de 0,5 o más."
TITULO_ANEXO = "Anexo: rasgos de IA que aparecen en este texto"
NOTA_ANEXO_VACIO = "En este informe no aparece como prueba ningún rasgo de IA ni ninguna medida de las frases o del vocabulario."

# Paleta editorial sobria (RGB), coherente con la interfaz web.
_TINTA = (34, 31, 26)
_TENUE = (95, 88, 77)
_ACENTO = (122, 59, 18)
_CIFRAS = (31, 107, 117)
_BORDE = (218, 208, 194)
_FONDO_SUAVE = (247, 244, 238)
_AVISO_FONDO = (251, 241, 217)
_AVISO_BORDE = (201, 149, 42)
_DISCREPANCIA_FONDO = (248, 227, 223)
_DISCREPANCIA_BORDE = (163, 35, 27)


# --- Validación y normalización de entrada -------------------------------------------------


def _es_entero(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _es_numero_finito(valor: object) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def _a_entero(valor: object, campo: str) -> int:
    if _es_entero(valor):
        return valor
    raise ValueError(f"El campo «{campo}» del informe debe ser un número entero.")


def _a_numero_finito(valor: object, campo: str) -> float:
    if _es_numero_finito(valor):
        return float(valor)
    raise ValueError(f"El campo «{campo}» del informe debe ser un número válido.")


def _lista_textos(valor: object, campo: str) -> list[str]:
    if valor is None:
        return []
    if not isinstance(valor, list) or not all(isinstance(x, str) for x in valor):
        raise ValueError(f"El campo «{campo}» del informe debe ser una lista de textos.")
    return valor


def _lista_dicts(valor: object, campo: str) -> list[dict]:
    if valor is None:
        return []
    if not isinstance(valor, list) or not all(isinstance(x, dict) for x in valor):
        raise ValueError(f"El campo «{campo}» del informe debe ser una lista de objetos.")
    return valor


def _tramo_dict(valor: object, campo: str) -> dict:
    if valor is None:
        return {}
    if not isinstance(valor, dict):
        raise ValueError(f"El campo «{campo}» del informe no tiene el formato esperado.")
    return valor


_CAMPOS_ACOTADOS = ("marcas", "hallazgos", "evidencias", "grupos", "capitulos", "avisos")


def _comprobar_tope(lista: list, campo: str) -> None:
    if len(lista) > MAX_MARCAS_PDF:
        raise ValueError(
            f"El informe tiene demasiados elementos en «{campo}»: el máximo son {num(MAX_MARCAS_PDF)}."
        )


def _normalizar_pangram_texto(valor: object) -> str | None:
    if valor is None:
        return None
    if _es_numero_finito(valor):
        v = float(valor)
        return pct(100 * v) if 0.0 <= v <= 1.0 else num(v, 2)
    if not isinstance(valor, str):
        raise ValueError("El campo «marcas.pangram_texto» del informe debe ser una cadena de texto.")
    limpio = valor.strip()
    if not limpio:
        return None
    if _DECIMAL_UNITARIO.match(limpio):
        v = float(limpio.replace(",", "."))
        if 0.0 <= v <= 1.0:
            return pct(100 * v)
    return limpio


def validar_informe_dict(d: Mapping, *, exigir_texto: bool = False) -> None:
    """Valida los tipos clave de un diccionario de informe y lanza `ValueError` en español si falla."""
    if not isinstance(d, Mapping):
        raise ValueError("El informe debe ser un objeto válido.")
    texto = d.get("texto")
    if exigir_texto:
        if not isinstance(texto, str):
            raise ValueError("El informe no es válido: falta el texto.")
    elif texto is not None and not isinstance(texto, str):
        raise ValueError("El campo «texto» del informe debe ser una cadena de texto.")

    if d.get("palabras") is not None:
        _a_entero(d["palabras"], "palabras")

    veredicto = d.get("veredicto")
    if not isinstance(veredicto, dict):
        raise ValueError("El informe no es válido: falta el veredicto.")
    if veredicto.get("porcentaje_ia") is not None:
        _a_numero_finito(veredicto["porcentaje_ia"], "porcentaje_ia")
    if veredicto.get("segunda_opinion") is not None:
        _a_numero_finito(veredicto["segunda_opinion"], "segunda_opinion")
    if veredicto.get("margen") is not None:
        _a_numero_finito(veredicto["margen"], "margen")
    if veredicto.get("margen_palabras") is not None:
        _a_entero(veredicto["margen_palabras"], "margen_palabras")
    if d.get("variedad") is not None and not isinstance(d["variedad"], str):
        raise ValueError("El campo «variedad» del informe debe ser una cadena de texto.")
    bloques = veredicto.get("pangram_bloques")
    if bloques is not None:
        if (
            not isinstance(bloques, (list, tuple))
            or len(bloques) != 2
            or not _es_entero(bloques[0])
            or not _es_entero(bloques[1])
        ):
            raise ValueError("El campo «pangram_bloques» debe contener exactamente dos números enteros.")

    avisos = _lista_textos(d.get("avisos"), "avisos")
    _comprobar_tope(avisos, "avisos")
    for campo in ("marcas", "capitulos", "grupos", "hallazgos", "evidencias", "ventanas", "predicciones"):
        lista = _lista_dicts(d.get(campo), campo)
        if campo in _CAMPOS_ACOTADOS:
            _comprobar_tope(lista, campo)

    capas = d.get("palabras_por_capa")
    if capas is not None:
        if not isinstance(capas, Mapping) or not all(
            isinstance(k, str) and _es_entero(v) and v >= 0 for k, v in capas.items()
        ):
            raise ValueError("El campo «palabras_por_capa» del informe no tiene el formato esperado.")


def _normalizar_veredicto(raw: Mapping) -> dict:
    porcentaje_ia = _a_numero_finito(raw["porcentaje_ia"], "porcentaje_ia") if raw.get("porcentaje_ia") is not None else None
    segunda = _a_numero_finito(raw["segunda_opinion"], "segunda_opinion") if raw.get("segunda_opinion") is not None else None
    bloques = raw.get("pangram_bloques")
    crudo = {
        "fuente": str(raw.get("fuente") or "respaldo"),
        "porcentaje_ia": porcentaje_ia,
        "categoria": str(raw.get("categoria") or ""),
        "aviso": None if raw.get("aviso") is None else str(raw["aviso"]),
        "discrepancia": None if raw.get("discrepancia") is None else str(raw["discrepancia"]),
        "lectura_claude": str(raw.get("lectura_claude") or ""),
        "segunda_opinion": segunda,
        "fiabilidad": None if raw.get("fiabilidad") is None else str(raw["fiabilidad"]),
        "pangram_parcial": bool(raw.get("pangram_parcial")),
        "pangram_bloques": (bloques[0], bloques[1]) if bloques is not None else None,
        "margen": _a_numero_finito(raw["margen"], "margen") if raw.get("margen") is not None else None,
        "margen_palabras": _a_entero(raw["margen_palabras"], "margen_palabras") if raw.get("margen_palabras") is not None else None,
        "detector_no_fiable": None if raw.get("detector_no_fiable") is None else str(raw["detector_no_fiable"]),
    }
    return _veredicto(crudo)


def _normalizar_capitulos(raw: list[dict] | None, largo_texto: int) -> list[dict]:
    salida = []
    for c in raw or []:
        tramo = _tramo_dict(c.get("tramo"), "capitulos.tramo")
        inicio = _a_entero(tramo.get("inicio", 0), "capitulos.tramo.inicio")
        fin = _a_entero(tramo.get("fin", largo_texto), "capitulos.tramo.fin")
        p = _a_numero_finito(c["porcentaje_ia"], "capitulos.porcentaje_ia") if c.get("porcentaje_ia") is not None else None
        hallazgos = _a_entero(c.get("hallazgos", 0) if c.get("hallazgos") is not None else 0, "capitulos.hallazgos")
        salida.append({
            "tramo": {"inicio": inicio, "fin": fin, "texto": str(tramo.get("texto", ""))},
            "titulo": str(c.get("titulo") or ""),
            "porcentaje_ia": p,
            "porcentaje_texto": _porcentaje(p) or SIN_CIFRA,
            "hallazgos": hallazgos,
        })
    return salida


def _a_tramo(valor: object, campo: str) -> Tramo:
    t = _tramo_dict(valor, campo)
    return Tramo(
        _a_entero(t.get("inicio", 0), f"{campo}.inicio"),
        _a_entero(t.get("fin", 0), f"{campo}.fin"),
        str(t.get("texto") or ""),
    )


def _a_evidencia_obj(e: dict) -> SimpleNamespace:
    return SimpleNamespace(
        tramo=_a_tramo(e.get("tramo"), "evidencias.tramo"),
        clave=str(e.get("clave") or ""),
        texto=str(e.get("texto") or ""),
    )


def _construir_crudo(d: Mapping, capitulos: list[dict]) -> SimpleNamespace:
    ventanas = [
        SimpleNamespace(
            inicio=_a_entero(v.get("inicio", 0), "ventanas.inicio"),
            fin=_a_entero(v.get("fin", 0), "ventanas.fin"),
            puntuacion=_a_numero_finito(v.get("puntuacion", 0.0), "ventanas.puntuacion"),
        )
        for v in (d.get("ventanas") or [])
    ]
    predicciones = [
        SimpleNamespace(
            tramo=_a_tramo(p.get("tramo"), "predicciones.tramo"),
            probabilidad_ia=_a_numero_finito(p.get("probabilidad_ia", 0.0), "predicciones.probabilidad_ia"),
            texto=str(p.get("texto") or ""),
        )
        for p in (d.get("predicciones") or [])
    ]
    evidencias = [_a_evidencia_obj(e) for e in (d.get("evidencias") or [])]
    hallazgos = [
        SimpleNamespace(
            tramo=_a_tramo(h.get("tramo"), "hallazgos.tramo"),
            intensidad=_a_entero(h.get("intensidad", 1), "hallazgos.intensidad"),
            evidencias=[_a_evidencia_obj(e) for e in _lista_dicts(h.get("evidencias"), "hallazgos.evidencias")],
            rasgos=_lista_textos(h.get("rasgos"), "hallazgos.rasgos"),
            opinion_del_modelo=bool(h.get("opinion_del_modelo")),
            explicacion=h.get("explicacion"),
            sugerencia=h.get("sugerencia"),
        )
        for h in (d.get("hallazgos") or [])
    ]
    caps_obj = [
        SimpleNamespace(tramo=Tramo(c["tramo"]["inicio"], c["tramo"]["fin"], c["tramo"]["texto"]))
        for c in capitulos
    ]
    return SimpleNamespace(
        ventanas=ventanas,
        predicciones=predicciones,
        evidencias=evidencias,
        hallazgos=hallazgos,
        capitulos=caps_obj,
    )


def _variedad(valor: object) -> str | None:
    """El nombre de la variedad del español para el PDF; un valor desconocido no se pinta."""
    return nombre_variedad(valor) if isinstance(valor, str) and valor in VARIEDADES else None


def _normalizar_informe(informe: Informe | Mapping, rasgos: list[Rasgo] | None) -> dict:
    if isinstance(informe, Informe):
        d = vista_informe(informe, rasgos if rasgos is not None else cargar_rasgos())
        aviso_v = d["veredicto"].get("aviso") or ""
        d["avisos"] = _sin_repetir([a for a in d.get("avisos") or [] if a and a != aviso_v and a not in aviso_v])
        d["variedad_texto"] = None
        return d
    if not isinstance(informe, Mapping):
        raise ValueError("El informe debe ser un objeto Informe o un diccionario.")

    validar_informe_dict(informe)
    d = dict(informe)
    texto = d.get("texto") or ""
    palabras = d.get("palabras")
    if palabras is None:
        palabras = contar_palabras(texto)
    palabras_texto = num(palabras)
    nivel = str(d.get("nivel") or "completo")
    if d.get("fecha"):
        try:
            fecha_txt = fecha_texto(str(d["fecha"]))
        except ValueError:
            fecha_txt = str(d["fecha"])
    else:
        fecha_txt = str(d.get("fecha_texto") or "")
    veredicto = _normalizar_veredicto(d["veredicto"])
    capitulos = _normalizar_capitulos(d.get("capitulos"), len(texto))
    crudo = _construir_crudo(d, capitulos)

    tiene_crudos_marcas = d.get("hallazgos") is not None or d.get("evidencias") is not None
    if tiene_crudos_marcas or d.get("marcas") is None:
        lista_rasgos = rasgos if rasgos is not None else cargar_rasgos()
        marcas = _marcas(crudo, {r.id: r.nombre for r in lista_rasgos})
        _comprobar_tope(marcas, "marcas")
    else:
        max_cap = max(len(capitulos) - 1, 0)
        marcas = []
        for m in d["marcas"]:
            inicio = _a_entero(m.get("inicio", 0), "marcas.inicio")
            fin = _a_entero(m.get("fin", inicio), "marcas.fin")
            inten = _a_entero(m.get("intensidad", 1), "marcas.intensidad")
            cap_idx = _a_entero(m["capitulo"], "marcas.capitulo") if m.get("capitulo") is not None else _capitulo(crudo, inicio)
            marcas.append({
                "tipo": str(m.get("tipo") or "hallazgo"),
                "inicio": inicio,
                "fin": fin,
                "cita": m.get("cita"),
                "intensidad": inten,
                "solo_claude": bool(m.get("solo_claude")),
                "predicciones_texto": [x for x in _lista_textos(m.get("predicciones_texto"), "marcas.predicciones_texto") if x],
                "evidencias_texto": [x for x in _lista_textos(m.get("evidencias_texto"), "marcas.evidencias_texto") if x],
                "rasgos": [x for x in _lista_textos(m.get("rasgos"), "marcas.rasgos") if x],
                "opinion_del_modelo": bool(m.get("opinion_del_modelo")),
                "explicacion": m.get("explicacion"),
                "pangram_texto": _normalizar_pangram_texto(m.get("pangram_texto")),
                "capitulo": min(max(cap_idx, 0), max_cap),
            })

    if d.get("predicciones") is not None or d.get("grupos") is None:
        grupos = _grupos(crudo)
        _comprobar_tope(grupos, "grupos")
    else:
        max_cap = max(len(capitulos) - 1, 0)
        grupos = []
        for g in d["grupos"]:
            inicio = _a_entero(g.get("inicio", 0), "grupos.inicio")
            fin = _a_entero(g.get("fin", inicio), "grupos.fin")
            inten = _a_entero(g.get("intensidad", 0), "grupos.intensidad")
            cap_idx = _a_entero(g["capitulo"], "grupos.capitulo") if g.get("capitulo") is not None else _capitulo(crudo, inicio)
            grupos.append({
                "inicio": inicio,
                "fin": fin,
                "cita": g.get("cita"),
                "intensidad": inten,
                "texto": str(g.get("texto") or ""),
                "evidencias_texto": [x for x in _lista_textos(g.get("evidencias_texto"), "grupos.evidencias_texto") if x],
                "capitulo": min(max(cap_idx, 0), max_cap),
            })

    aviso_veredicto = veredicto.get("aviso") or ""
    avisos = _sin_repetir([
        a for a in (d.get("avisos") or [])
        if a and a != aviso_veredicto and a not in aviso_veredicto
    ])
    return {
        "texto": texto,
        "palabras": palabras,
        "palabras_texto": palabras_texto,
        "nivel": nivel,
        "fecha_texto": fecha_txt,
        "veredicto": veredicto,
        "capitulos": capitulos,
        "marcas": marcas,
        "grupos": grupos,
        "avisos": avisos,
        "palabras_por_capa": d.get("palabras_por_capa"),
        "variedad_texto": _variedad(d.get("variedad")),
    }


# --- Construcción del PDF ------------------------------------------------------------------


def _limpiar(texto: str) -> str:
    limpio = texto.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return "".join(
        c for c in limpio
        if c == "\n" or (ord(c) >= 32 and not (0x7F <= ord(c) <= 0x9F))
    )


def _extraer_cita(texto: str, item: Mapping, maximo: int | None = None) -> str:
    inicio = max(0, int(item.get("inicio", 0)))
    fin = max(inicio, int(item.get("fin", inicio)))
    trozo = texto[inicio:fin] if texto and inicio < fin <= len(texto) else ""
    if not trozo.strip():
        trozo = str(item.get("cita") or "")
    trozo = " ".join(trozo.split())
    if maximo and len(trozo) > maximo:
        return trozo[:maximo].rstrip() + "…"
    return trozo


class _DocumentoPDF(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_margins(18, 18, 18)
        self.set_auto_page_break(auto=True, margin=20)
        self.alias_nb_pages()
        self.add_font(FAMILIA, "", str(CARPETA_FUENTES / "DejaVuSans.ttf"))
        self.add_font(FAMILIA, "B", str(CARPETA_FUENTES / "DejaVuSans-Bold.ttf"))
        self.add_font(FAMILIA, "I", str(CARPETA_FUENTES / "DejaVuSans-Oblique.ttf"))
        self.pie = "Informe de análisis"
        self.set_title("Detectame · Informe de análisis")
        self.set_creator(f"Detectame {__version__}")

    def normalize_text(self, text: str) -> str:
        """DejaVu no trae emojis: cada carácter sin glifo en la fuente actual se cambia por un cuadro
        neutro (los que no ocupan sitio, como el ZWJ, se quitan) y el resto del texto queda igual."""
        texto = super().normalize_text(text)
        cmap = getattr(getattr(self, "current_font", None), "cmap", None)
        if not cmap:
            return texto
        return "".join(
            c if c == "\n" or ord(c) in cmap else ("" if unicodedata.category(c) in ("Mn", "Cf") else _SIN_GLIFO)
            for c in texto
        )

    def footer(self) -> None:
        self.set_y(-14)
        self.set_draw_color(*_BORDE)
        self.set_line_width(0.25)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)
        self.set_font(FAMILIA, "", 8)
        self.set_text_color(*_TENUE)
        mitad = self.epw / 2
        self.cell(mitad, 4.5, f"Detectame {__version__} · {self.pie}", align="L")
        self.cell(mitad, 4.5, f"Página {self.page_no()} de {{nb}}", align="R")

    def asegurar_espacio(self, minimo_mm: float) -> None:
        if self.get_y() + minimo_mm > self.page_break_trigger:
            self.add_page()

    def _trocear_palabras_largas(self, texto: str, ancho: float) -> str:
        """Divide solo las palabras más anchas que `ancho`, para conservar el corte natural por palabras."""
        limite = max(ancho - 1.5, 6.0)
        lineas_out = []
        for linea in _limpiar(texto).split("\n"):
            if not linea or self.get_string_width(linea) <= limite:
                lineas_out.append(linea)
                continue
            partes = []
            for palabra in linea.split(" "):
                if self.get_string_width(palabra) <= limite:
                    partes.append(palabra)
                    continue
                actual = ""
                for ch in palabra:
                    if actual and self.get_string_width(actual + ch) > limite:
                        partes.append(actual)
                        actual = ch
                    else:
                        actual += ch
                if actual:
                    partes.append(actual)
            lineas_out.append(" ".join(partes))
        return "\n".join(lineas_out)

    def parrafo(
        self,
        texto: str,
        *,
        estilo: str = "",
        tamano: float = 9.5,
        alto: float = 5.0,
        color: tuple[int, int, int] = _TINTA,
        sangria: float = 0.0,
        espacio_despues: float = 1.5,
    ) -> None:
        if not texto:
            return
        self.set_font(FAMILIA, estilo, tamano)
        self.set_text_color(*color)
        ancho = max(self.epw - sangria, 12.0)
        self.set_x(self.l_margin + sangria)
        preparado = self._trocear_palabras_largas(texto, ancho)
        self.multi_cell(ancho, alto, preparado, align="L", new_x="LMARGIN", new_y="NEXT")
        if espacio_despues:
            self.ln(espacio_despues)

    def titulo_seccion(self, titulo: str) -> None:
        self.asegurar_espacio(22)
        self.ln(3)
        self.set_font(FAMILIA, "B", 11)
        self.set_text_color(*_ACENTO)
        self.set_x(self.l_margin)
        self.cell(self.epw, 6, _limpiar(titulo), align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*_BORDE)
        self.set_line_width(0.35)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    def subtitulo_capitulo(self, titulo: str) -> None:
        self.asegurar_espacio(16)
        self.ln(1.5)
        self.parrafo(titulo, estilo="B", tamano=9.5, alto=5.0, color=_TENUE, espacio_despues=1.5)

    def caja(
        self,
        texto: str,
        *,
        fondo: tuple[int, int, int],
        borde: tuple[int, int, int],
        estilo: str = "",
        tamano: float = 9.2,
        alto: float = 4.8,
        color: tuple[int, int, int] = _TINTA,
    ) -> None:
        if not texto:
            return
        relleno_h, relleno_v = 3.5, 2.5
        ancho_texto = max(self.epw - 2 * relleno_h - 1.5, 12.0)
        self.set_font(FAMILIA, estilo, tamano)
        preparado = self._trocear_palabras_largas(texto, ancho_texto)
        lineas = self.multi_cell(ancho_texto, alto, preparado, align="L", dry_run=True, output="LINES")
        altura = len(lineas) * alto + 2 * relleno_v
        altura_pagina = self.page_break_trigger - self.t_margin
        if altura <= altura_pagina:
            self.asegurar_espacio(altura + 2)
            x0, y0 = self.l_margin, self.get_y()
            self.set_fill_color(*fondo)
            self.rect(x0, y0, self.epw, altura, style="F")
            self.set_fill_color(*borde)
            self.rect(x0, y0, 1.3, altura, style="F")
            self.set_xy(x0 + relleno_h + 1.0, y0 + relleno_v)
            self.set_text_color(*color)
            self.multi_cell(ancho_texto, alto, preparado, align="L", new_x="LMARGIN", new_y="NEXT")
            self.set_y(y0 + altura + 2.5)
        else:
            # Si un bloque fuera más alto que una página entera, fluye sin recortarse.
            self.parrafo(texto, estilo=estilo, tamano=tamano, alto=alto, color=color, sangria=3.0, espacio_despues=2.5)


# --- Secciones del informe -----------------------------------------------------------------


def _meta(inf: dict) -> list[str]:
    nivel_txt = "análisis rápido" if inf["nivel"] == "rapido" else "análisis completo"
    variedad = f"Variedad del español: {inf['variedad_texto']}" if inf.get("variedad_texto") else ""
    return [t for t in (inf["fecha_texto"], f"{inf['palabras_texto']} palabras", nivel_txt, variedad) if t]


def _pintar_cifra(pdf: _DocumentoPDF, v: dict) -> None:
    """Palabras primero, la cifra con su margen al lado y, debajo, de dónde sale el margen y la zona gris."""
    if v.get("porcentaje_texto"):
        pdf.parrafo(v.get("etiqueta") or "", estilo="B", tamano=14, alto=7.0, color=_TINTA, espacio_despues=1.0)
        pdf.parrafo(f"{v['porcentaje_texto']} de IA, {v.get('margen_texto') or 'margen sin medir'}",
                    estilo="B", tamano=11, alto=5.8, color=_CIFRAS, espacio_despues=1.2)
        if v.get("margen_nota"):
            pdf.parrafo(v["margen_nota"], tamano=8.9, alto=4.6, color=_TENUE, espacio_despues=1.5)
        if v.get("zona_gris_nota"):
            pdf.caja(v["zona_gris_nota"], fondo=_AVISO_FONDO, borde=_AVISO_BORDE, estilo="B", tamano=9.3, alto=4.9)


def _pintar_cabecera(pdf: _DocumentoPDF, inf: dict) -> None:
    pdf.set_font(FAMILIA, "B", 16)
    pdf.set_text_color(*_TINTA)
    pdf.cell(pdf.epw, 8, "Detectame · Informe de análisis", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.parrafo(" · ".join(_meta(inf)), tamano=9, alto=4.6, color=_TENUE, espacio_despues=2.5)
    pdf.set_draw_color(*_ACENTO)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)
    pdf.caja(AVISO_USO, fondo=_AVISO_FONDO, borde=_AVISO_BORDE, estilo="B", tamano=9.5, alto=5.0)


def _pintar_veredicto(pdf: _DocumentoPDF, inf: dict) -> None:
    v = inf["veredicto"]
    pdf.titulo_seccion("Veredicto")
    if v["porcentaje_texto"]:
        _pintar_cifra(pdf, v)
        if v["categoria"] and not v.get("etiqueta"):
            pdf.parrafo(f"Categoría: {v['categoria']}", tamano=9.5, alto=5.0, color=_TENUE, espacio_despues=1.0)
    else:
        cat = v["categoria"]
        titular = cat[:1].upper() + cat[1:] if cat else "Sin veredicto"
        pdf.parrafo(titular, estilo="B", tamano=14, alto=7.0, color=_TINTA, espacio_despues=1.5)
    if v.get("fuente_texto"):
        pdf.parrafo(f"Fuente: {v['fuente_texto']}", tamano=9.5, alto=5.0, color=_TENUE, espacio_despues=2.0)

    if v.get("sin_veredicto_texto"):
        pdf.parrafo(v["sin_veredicto_texto"], tamano=9.3, alto=4.9, espacio_despues=2.0)
    # La tasa de falsos positivos va siempre, bien visible: sin ella el informe parece más seguro de lo que es.
    pdf.caja(
        f"{TITULO_FIABILIDAD}. {v.get('fiabilidad') or FIABILIDAD_SIN_MEDIR}",
        fondo=_FONDO_SUAVE, borde=_ACENTO, estilo="B", tamano=9.8, alto=5.2,
    )
    if v.get("segunda_opinion_texto"):
        pdf.parrafo(f"Segunda opinión. {v['segunda_opinion_texto']}", estilo="B", tamano=9.5, alto=5.0, espacio_despues=2.0)
    if v.get("discrepancia"):
        pdf.caja(
            f"Discrepancia. {v['discrepancia']}",
            fondo=_DISCREPANCIA_FONDO,
            borde=_DISCREPANCIA_BORDE,
            estilo="B",
        )
    if v.get("lectura_claude_texto"):
        pdf.parrafo(v["lectura_claude_texto"], tamano=9.3, alto=4.9, color=_TENUE, espacio_despues=2.0)
    if v.get("aviso"):
        pdf.caja(v["aviso"], fondo=_AVISO_FONDO, borde=_AVISO_BORDE, estilo="B", tamano=9.5, alto=5.0)
    for aviso in inf["avisos"]:
        pdf.caja(aviso, fondo=_AVISO_FONDO, borde=_AVISO_BORDE)


def _pintar_base_referencia(
    pdf: _DocumentoPDF,
    palabras_por_capa: Mapping[str, int],
    titulo: str = TITULO_BASE_UTILIZADA,
) -> None:
    pdf.titulo_seccion(titulo)
    orden = [c for c in CAPAS if c in palabras_por_capa] + [c for c in palabras_por_capa if c not in CAPAS]
    if not orden:
        pdf.parrafo("Sin datos de palabras por capa.", tamano=9.2, color=_TENUE)
        return

    w_capa = pdf.epw * 0.62
    w_pal = pdf.epw - w_capa
    pdf.set_fill_color(*_FONDO_SUAVE)
    pdf.set_font(FAMILIA, "B", 8.8)
    pdf.set_text_color(*_TENUE)
    pdf.cell(w_capa, 6, "Capa", border="B", fill=True, align="L")
    pdf.cell(w_pal, 6, "Palabras", border="B", fill=True, align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.set_draw_color(*_BORDE)
    pdf.set_line_width(0.2)
    for capa in orden:
        cantidad = int(palabras_por_capa[capa])
        pdf.set_font(FAMILIA, "", 9.2)
        pdf.set_text_color(*_TINTA)
        pdf.cell(w_capa, 5.6, _limpiar(NOMBRES_CAPA.get(capa, capa)), border="B", align="L")
        pdf.cell(w_pal, 5.6, _limpiar(num(cantidad)), border="B", align="R", new_x="LMARGIN", new_y="NEXT")

    originales = sum(int(palabras_por_capa.get(c, 0)) for c in CAPAS_ORIGINALES)
    pdf.set_font(FAMILIA, "B", 9.2)
    pdf.set_text_color(*_TINTA)
    pdf.cell(w_capa, 6, "Total en español original", border="B", align="L")
    pdf.cell(w_pal, 6, num(originales), border="B", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)


def _pintar_tabla_capitulos(pdf: _DocumentoPDF, capitulos: list[dict], con_claude: bool = True) -> None:
    """Sin Claude (nivel rápido) no hay hallazgos que contar: la columna lleva «—», no un 0 engañoso."""
    pdf.asegurar_espacio(28)
    pdf.titulo_seccion("Capítulos")
    w_ia, w_hal = 28.0, 26.0
    w_cap = pdf.epw - w_ia - w_hal

    def cabecera() -> None:
        pdf.set_fill_color(*_FONDO_SUAVE)
        pdf.set_draw_color(*_BORDE)
        pdf.set_line_width(0.25)
        pdf.set_font(FAMILIA, "B", 8.8)
        pdf.set_text_color(*_TENUE)
        pdf.cell(w_cap, 6.2, "Capítulo", border="B", fill=True, align="L")
        pdf.cell(w_ia, 6.2, "IA", border="B", fill=True, align="R")
        pdf.cell(w_hal, 6.2, "Hallazgos", border="B", fill=True, align="R", new_x="LMARGIN", new_y="NEXT")

    cabecera()
    pdf.set_line_width(0.2)
    for cap in capitulos:
        pdf.set_font(FAMILIA, "", 9.2)
        titulo = pdf._trocear_palabras_largas(cap["titulo"] or "—", w_cap - 2)
        lineas = pdf.multi_cell(w_cap - 2, 5.2, titulo, align="L", dry_run=True, output="LINES")
        alto_fila = max(5.8, len(lineas) * 5.2 + 1.2)
        if pdf.get_y() + alto_fila > pdf.page_break_trigger:
            pdf.add_page()
            cabecera()
        y0 = pdf.get_y()
        pdf.set_text_color(*_TINTA)
        pdf.set_xy(pdf.l_margin, y0 + 0.6)
        pdf.multi_cell(w_cap - 2, 5.2, titulo, align="L")
        pdf.set_xy(pdf.l_margin + w_cap, y0 + 0.6)
        pdf.cell(w_ia, 5.2, _limpiar(cap["porcentaje_texto"]), align="R")
        pdf.cell(w_hal, 5.2, _limpiar(num(cap["hallazgos"])) if con_claude else "—", align="R")
        pdf.set_draw_color(*_BORDE)
        pdf.line(pdf.l_margin, y0 + alto_fila, pdf.w - pdf.r_margin, y0 + alto_fila)
        pdf.set_y(y0 + alto_fila)
    pdf.ln(2)


def _pintar_item_prueba(pdf: _DocumentoPDF, numero: int, texto: str, m: dict) -> None:
    pdf.asegurar_espacio(20)
    cita = _extraer_cita(texto, m, maximo=1200)
    pdf.parrafo(f"{numero}. «{cita}»", estilo="I", tamano=9.5, alto=5.0, color=_TINTA, sangria=2.5, espacio_despues=1.2)
    for linea in m["predicciones_texto"]:
        pdf.parrafo(linea, estilo="B", tamano=9.0, alto=4.7, color=_CIFRAS, sangria=5.0, espacio_despues=1.0)
    for linea in m["evidencias_texto"]:
        pdf.parrafo(linea, tamano=9.0, alto=4.7, color=_CIFRAS, sangria=5.0, espacio_despues=1.0)
    if m["rasgos"]:
        pdf.parrafo(f"Rasgos: {' · '.join(m['rasgos'])}", estilo="B", tamano=9.0, alto=4.7, color=_TINTA, sangria=5.0, espacio_despues=1.0)
    if m["opinion_del_modelo"]:
        pdf.parrafo(
            "Opinión del modelo: no encaja en ningún rasgo de la lista.",
            estilo="I",
            tamano=8.8,
            alto=4.6,
            color=_TENUE,
            sangria=5.0,
            espacio_despues=1.0,
        )
    if m["explicacion"]:
        pdf.parrafo(str(m["explicacion"]), tamano=9.2, alto=4.8, color=_TINTA, sangria=5.0, espacio_despues=1.0)
    if m["pangram_texto"]:
        pdf.parrafo(
            f"Pangram en este tramo: {m['pangram_texto']}",
            tamano=8.8,
            alto=4.6,
            color=_TENUE,
            sangria=5.0,
            espacio_despues=1.0,
        )
    pdf.ln(1.8)


def _pintar_item_grupo(pdf: _DocumentoPDF, numero: int, texto: str, g: dict) -> None:
    pdf.asegurar_espacio(18)
    cita = _extraer_cita(texto, g, maximo=400)
    pdf.parrafo(f"{numero}. «{cita}»", estilo="I", tamano=9.5, alto=5.0, color=_TINTA, sangria=2.5, espacio_despues=1.2)
    if g["texto"]:
        pdf.parrafo(g["texto"], estilo="B", tamano=9.0, alto=4.7, color=_CIFRAS, sangria=5.0, espacio_despues=1.0)
    for linea in g["evidencias_texto"]:
        pdf.parrafo(linea, tamano=9.0, alto=4.7, color=_CIFRAS, sangria=5.0, espacio_despues=1.0)
    pdf.ln(1.8)


def _pintar_agrupado(pdf: _DocumentoPDF, inf: dict, items: list[dict], pintar_item) -> None:
    capitulos = inf["capitulos"]
    if len(capitulos) <= 1:
        for i, item in enumerate(items, start=1):
            pintar_item(pdf, i, inf["texto"], item)
        return
    contador = 0
    for idx, cap in enumerate(capitulos):
        aqui = [x for x in items if x["capitulo"] == idx]
        if not aqui:
            continue
        pdf.subtitulo_capitulo(cap.get("titulo") or "—")
        for item in aqui:
            contador += 1
            pintar_item(pdf, contador, inf["texto"], item)


def _pintar_item_evidencia(pdf: _DocumentoPDF, numero: int, texto: str, m: dict) -> None:
    pdf.asegurar_espacio(16)
    cita = _extraer_cita(texto, m, maximo=220)
    pdf.parrafo(f"{numero}. «{cita}»", estilo="I", tamano=9.2, alto=4.8, color=_TINTA, sangria=2.5, espacio_despues=1.0)
    for linea in m["predicciones_texto"]:
        pdf.parrafo(linea, estilo="B", tamano=8.9, alto=4.6, color=_CIFRAS, sangria=5.0, espacio_despues=0.8)
    for linea in m["evidencias_texto"]:
        pdf.parrafo(linea, tamano=8.9, alto=4.6, color=_CIFRAS, sangria=5.0, espacio_despues=0.8)
    if m["pangram_texto"]:
        pdf.parrafo(
            f"Pangram en este tramo: {m['pangram_texto']}",
            tamano=8.8,
            alto=4.5,
            color=_TENUE,
            sangria=5.0,
            espacio_despues=0.8,
        )
    pdf.ln(1.5)


def _pintar_pruebas_e_indicios(pdf: _DocumentoPDF, inf: dict) -> None:
    hallazgos = [m for m in inf["marcas"] if m["tipo"] == "hallazgo"]
    confirmadas = [m for m in hallazgos if not m["solo_claude"]]
    indicios = [m for m in hallazgos if m["solo_claude"]]
    grupos_marcados = [g for g in inf["grupos"] if g["intensidad"] >= 2]
    sueltas = [m for m in inf["marcas"] if m["tipo"] == "evidencia"]

    pdf.titulo_seccion("Pruebas")
    if confirmadas:
        _pintar_agrupado(pdf, inf, confirmadas, _pintar_item_prueba)
    elif not hallazgos and grupos_marcados:
        pdf.parrafo(NOTA_GRUPOS_RAPIDO, tamano=9.0, alto=4.7, color=_TENUE, espacio_despues=2.0)
        _pintar_agrupado(pdf, inf, grupos_marcados, _pintar_item_grupo)
        ev_en_grupos = {t for g in grupos_marcados for t in g["evidencias_texto"]}
        sueltas = [
            {**m, "evidencias_texto": restantes}
            for m in sueltas
            if (restantes := [t for t in m["evidencias_texto"] if t not in ev_en_grupos])
        ]
    else:
        pdf.parrafo(NOTA_SIN_PRUEBAS, tamano=9.2, alto=4.8, color=_TENUE, espacio_despues=2.0)

    if indicios:
        pdf.titulo_seccion("Indicios no confirmados por Pangram")
        pdf.parrafo(NOTA_INDICIOS, tamano=9.0, alto=4.7, color=_TENUE, espacio_despues=2.0)
        _pintar_agrupado(pdf, inf, indicios, _pintar_item_prueba)

    if sueltas:
        pdf.titulo_seccion("Cifras fuera de lo normal sin hallazgo de Claude")
        _pintar_agrupado(pdf, inf, sueltas, _pintar_item_evidencia)


def _pintar_nota_limites(pdf: _DocumentoPDF) -> None:
    pdf.asegurar_espacio(18)
    pdf.ln(3)
    pdf.caja(NOTA_LIMITES, fondo=_FONDO_SUAVE, borde=_TENUE, tamano=9.0, alto=4.8, color=_TENUE)
    pdf.caja(NOTA_USO_RESPONSABLE, fondo=_FONDO_SUAVE, borde=_TENUE, tamano=9.0, alto=4.8, color=_TENUE)


def _clave_de_evidencia(tipo: object, clave: str, rasgos_ids: set[str], metricas_ids: set[str]) -> None:
    if not clave:
        return
    if tipo == "rasgo" or (tipo != "metrica" and clave not in METRICAS):
        rasgos_ids.add(clave)
    else:
        metricas_ids.add(clave)


def claves_del_anexo(informe: Informe | Mapping, rasgos: list[Rasgo] | None = None) -> tuple[set[str], set[str]]:
    """Ids de los rasgos y de las métricas que aparecen como prueba en el informe: los rasgos que
    cita Claude en sus hallazgos y lo que mide el comparador (evidencias sueltas o de un hallazgo)."""
    rasgos_ids: set[str] = set()
    metricas_ids: set[str] = set()
    if isinstance(informe, Informe):
        for e in [*informe.evidencias, *(e for h in informe.hallazgos for e in h.evidencias)]:
            _clave_de_evidencia(e.tipo, e.clave, rasgos_ids, metricas_ids)
        for h in informe.hallazgos:
            rasgos_ids.update(h.rasgos)
        return rasgos_ids, metricas_ids
    hallazgos = informe.get("hallazgos")
    evidencias = informe.get("evidencias")
    if hallazgos is not None or evidencias is not None:
        for e in [*(evidencias or []), *(e for h in hallazgos or [] for e in (h.get("evidencias") or []))]:
            if isinstance(e, Mapping):
                _clave_de_evidencia(e.get("tipo"), str(e.get("clave") or ""), rasgos_ids, metricas_ids)
        for h in hallazgos or []:
            rasgos_ids.update(str(r) for r in (h.get("rasgos") or []))
    else:
        # Solo hay marcas ya redactadas: los rasgos llegan por su nombre.
        por_nombre = {r.nombre: r.id for r in (rasgos if rasgos is not None else cargar_rasgos())}
        for m in informe.get("marcas") or []:
            rasgos_ids.update(por_nombre.get(str(n), str(n)) for n in (m.get("rasgos") or []))
    return rasgos_ids, metricas_ids


def _entre_comillas_o_aparte(texto: str) -> str:
    # «(En un texto literario, no hay nada que poner…)» es una nota, no una frase de ejemplo.
    return texto if texto.startswith("(") else f"«{texto}»"


def _pintar_anexo(
    pdf: _DocumentoPDF, rasgos_ids: set[str], metricas_ids: set[str], titulo: str = TITULO_ANEXO,
) -> None:
    anexo = cargar_anexo()
    de_rasgos = [r for r in anexo["rasgos"] if r["id"] in rasgos_ids]
    # «Inicios repetidos» es a la vez rasgo y métrica: si ya sale como rasgo, no se repite.
    de_metricas = [m for m in anexo["metricas"] if m["id"] in metricas_ids and m["id"] not in rasgos_ids]
    pdf.titulo_seccion(titulo)
    if not (de_rasgos or de_metricas):
        pdf.parrafo(NOTA_ANEXO_VACIO, tamano=9.2, alto=4.8, color=_TENUE, espacio_despues=2.0)
        return
    pdf.parrafo(anexo["aviso"], tamano=8.9, alto=4.6, color=_TENUE, espacio_despues=3.0)

    def entrada(nombre: str, lineas: list[tuple[str, str, tuple[int, int, int]]]) -> None:
        pdf.asegurar_espacio(30)
        pdf.parrafo(nombre, estilo="B", tamano=10, alto=5.4, color=_ACENTO, espacio_despues=1.2)
        for texto, estilo, color in lineas:
            if texto:
                pdf.parrafo(texto, estilo=estilo, tamano=9.2, alto=4.8, color=color, sangria=2.5, espacio_despues=1.0)
        pdf.ln(2.0)

    for r in de_rasgos:
        ejemplo = r["ejemplos"][0]["texto"] if r["ejemplos"] else ""
        entrada(r["nombre"], [
            (f"Por qué suena a IA: {r['por_que']}", "", _TINTA),
            (f"Ejemplo: «{ejemplo}»" if ejemplo else "", "I", _TINTA),
            (f"Escrito por una persona: {_entre_comillas_o_aparte(r['en_su_lugar'])}" if r["en_su_lugar"] else "", "", _TENUE),
        ])
    for m in de_metricas:
        entrada(m["nombre"], [
            (f"Por qué suena a IA: {m['por_que']}", "", _TINTA),
            (f"Ejemplo: {m['ejemplo']}" if m["ejemplo"] else "", "I", _TINTA),
            (f"Cómo lo mide el programa: {m['como_se_mide']}" if m["como_se_mide"] else "", "", _TENUE),
        ])


# --- Informe para el autor ------------------------------------------------------------------
# La misma información, escrita para la persona cuyo texto se ha analizado: tono neutro, qué se midió,
# por qué se señala cada pasaje (con sus cifras), los límites y cómo puede responder.

DESTINATARIOS = ("jurado", "autor")
TITULO_AUTOR = "Informe para el autor"
INTRO_AUTOR = (
    "Este informe explica qué ha medido Detectame en tu texto y por qué señala algunos pasajes. Detectame "
    "compara la forma de escribir con libros escritos por personas y con textos generados por inteligencia "
    "artificial. Es un análisis automático y se equivoca a veces: no es una acusación ni demuestra nada por sí "
    "solo. Te lo enviamos para que conozcas el resultado y puedas explicar cómo trabajas."
)
NOTA_AUTOR_SIN_CIFRA = (
    "Este análisis no da una cifra: solo hay medidas sueltas de algunos pasajes, que se explican más abajo."
)
LIMITES_AUTOR = (
    "La cifra es una estimación hecha a partir de medidas del texto (la longitud de las frases, la variedad "
    "del vocabulario, cómo empiezan las frases y ciertas expresiones). No dice quién escribió el texto ni "
    "cómo.",
    "Muchas personas escriben con frases regulares o con giros que también usan las máquinas. Los textos muy "
    "corregidos, los escritos en una lengua que no es la propia y los de estilo sencillo se confunden más a "
    "menudo.",
    "Una expresión señalada no es un error: puede ser tu estilo. Lo que cuenta es la acumulación, y ni aun "
    "así basta para saber cómo se escribió un texto.",
    "El margen de error y la fiabilidad que aparecen arriba dicen cuánto se equivoca el programa con textos "
    "escritos por personas.",
)
RESPUESTA_AUTOR = (
    "Si quieres explicar tu proceso, estas cosas suelen ayudar:",
    "borradores y versiones anteriores del texto, con sus fechas;",
    "el historial de versiones de tu procesador de textos (Word, Google Docs, Scrivener…), copias de seguridad "
    "o correos en los que enviaste capítulos;",
    "notas, esquemas, fichas de personajes o documentación que usaste al escribir;",
    "una explicación de cómo trabajas: si alguien corrigió el texto, si usaste un corrector automático o "
    "cualquier otra herramienta, y en qué partes.",
    "Tienes derecho a saber que se ha usado esta herramienta y a que una persona revise el texto contigo "
    "antes de que se tome ninguna decisión.",
)
TITULO_ANEXO_AUTOR = "Qué significa cada señal"
NOTA_SIN_PASAJES = "No se ha señalado ningún pasaje concreto en este análisis."
NOTA_SOLO_CLAUDE_AUTOR = "Este pasaje lo señala la lectura de Claude; ninguna cifra lo respalda."
DISCREPANCIA_AUTOR = "Los dos programas que han medido el texto dan cifras muy distintas: ninguna de las dos es concluyente."


def _pintar_cabecera_autor(pdf: _DocumentoPDF, inf: dict) -> None:
    pdf.set_font(FAMILIA, "B", 16)
    pdf.set_text_color(*_TINTA)
    pdf.cell(pdf.epw, 8, f"Detectame · {TITULO_AUTOR}", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.parrafo(" · ".join(_meta(inf)), tamano=9, alto=4.6, color=_TENUE, espacio_despues=2.5)
    pdf.set_draw_color(*_ACENTO)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)
    pdf.caja(INTRO_AUTOR, fondo=_FONDO_SUAVE, borde=_ACENTO, tamano=9.6, alto=5.0)


def _pintar_medido_autor(pdf: _DocumentoPDF, inf: dict, capas: Mapping[str, int] | None) -> None:
    v = inf["veredicto"]
    pdf.titulo_seccion("Qué se ha medido")
    if v["porcentaje_texto"]:
        _pintar_cifra(pdf, v)
    else:
        pdf.parrafo(NOTA_AUTOR_SIN_CIFRA, tamano=9.5, alto=5.0, espacio_despues=2.0)
    if v.get("fuente_texto"):
        pdf.parrafo(f"Programa que da la cifra: {v['fuente_texto']}", tamano=9.3, alto=4.9, color=_TENUE, espacio_despues=1.5)
    if v.get("segunda_opinion_texto"):
        pdf.parrafo(f"Segunda medida. {v['segunda_opinion_texto']}", tamano=9.3, alto=4.9, espacio_despues=1.5)
    if v.get("discrepancia"):
        pdf.parrafo(DISCREPANCIA_AUTOR, tamano=9.3, alto=4.9, espacio_despues=1.5)
    pdf.caja(f"{TITULO_FIABILIDAD}. {v.get('fiabilidad') or FIABILIDAD_SIN_MEDIR}",
             fondo=_FONDO_SUAVE, borde=_ACENTO, tamano=9.4, alto=5.0)
    if v.get("aviso"):
        pdf.caja(v["aviso"], fondo=_AVISO_FONDO, borde=_AVISO_BORDE, estilo="B", tamano=9.3, alto=4.9)
    for aviso in inf["avisos"]:
        if aviso != v.get("aviso") and aviso not in (v.get("aviso") or ""):
            pdf.caja(aviso, fondo=_AVISO_FONDO, borde=_AVISO_BORDE, tamano=9.2, alto=4.8)
    if capas is not None:
        _pintar_base_referencia(pdf, capas, titulo="Con qué libros se ha comparado")


def _pintar_pasajes_autor(pdf: _DocumentoPDF, inf: dict) -> None:
    pdf.titulo_seccion("Pasajes señalados y por qué")
    hallazgos = [m for m in inf["marcas"] if m["tipo"] == "hallazgo"]
    sueltas = [m for m in inf["marcas"] if m["tipo"] == "evidencia"]
    grupos = [g for g in inf["grupos"] if g["intensidad"] >= 2]

    def pasaje(pdf_: _DocumentoPDF, numero: int, texto: str, m: dict) -> None:
        _pintar_item_prueba(pdf_, numero, texto, m)
        if m["solo_claude"]:
            pdf_.parrafo(NOTA_SOLO_CLAUDE_AUTOR, estilo="I", tamano=8.8, alto=4.6, color=_TENUE, sangria=5.0)

    if hallazgos:
        _pintar_agrupado(pdf, inf, hallazgos, pasaje)
    elif grupos:
        pdf.parrafo("Partes del texto en las que la cifra del programa es más alta:", tamano=9.2, alto=4.8,
                    color=_TENUE, espacio_despues=2.0)
        _pintar_agrupado(pdf, inf, grupos, _pintar_item_grupo)
        ev_en_grupos = {t for g in grupos for t in g["evidencias_texto"]}
        sueltas = [
            {**m, "evidencias_texto": restantes}
            for m in sueltas
            if (restantes := [t for t in m["evidencias_texto"] if t not in ev_en_grupos])
        ]
    if sueltas:
        pdf.parrafo("Otras medidas fuera de lo habitual:", estilo="B", tamano=9.4, alto=5.0, espacio_despues=1.5)
        _pintar_agrupado(pdf, inf, sueltas, _pintar_item_evidencia)
    if not (hallazgos or grupos or sueltas):
        pdf.parrafo(NOTA_SIN_PASAJES, tamano=9.2, alto=4.8, color=_TENUE, espacio_despues=2.0)


def _pintar_lista(pdf: _DocumentoPDF, titulo: str, lineas: tuple[str, ...], con_cabeza: bool = False) -> None:
    """Viñetas; con `con_cabeza`, la primera y la última línea van como párrafos sueltos."""
    pdf.titulo_seccion(titulo)
    for i, linea in enumerate(lineas):
        if con_cabeza and i in (0, len(lineas) - 1):
            pdf.parrafo(linea, tamano=9.4, alto=5.0, espacio_despues=1.5)
        else:
            pdf.parrafo(f"• {linea}", tamano=9.4, alto=5.0, sangria=2.5, espacio_despues=1.2)


def _generar_para_autor(
    inf: dict, capas: Mapping[str, int] | None, rasgos_ids: set[str], metricas_ids: set[str],
) -> bytes:
    pdf = _DocumentoPDF()
    pdf.pie = TITULO_AUTOR
    pdf.set_title(f"Detectame · {TITULO_AUTOR}")
    pdf.add_page()
    _pintar_cabecera_autor(pdf, inf)
    _pintar_medido_autor(pdf, inf, capas)
    _pintar_pasajes_autor(pdf, inf)
    _pintar_lista(pdf, "Qué significa y qué no", LIMITES_AUTOR)
    _pintar_lista(pdf, "Cómo puedes responder", RESPUESTA_AUTOR, con_cabeza=True)
    _pintar_anexo(pdf, rasgos_ids, metricas_ids, titulo=TITULO_ANEXO_AUTOR)
    return bytes(pdf.output())


def generar_pdf(
    informe: Informe | dict,
    palabras_por_capa: Mapping[str, int] | None = None,
    rasgos: list[Rasgo] | None = None,
    *,
    titulo_base: str | None = None,
    para: str = "jurado",
) -> bytes:
    """Genera el informe PDF del modo juez como bytes. Con `para="autor"`, la versión para la persona cuyo
    texto se ha analizado: tono neutro, qué se midió, los pasajes con sus motivos, límites y cómo responder."""
    if para not in DESTINATARIOS:
        raise ValueError("Ese tipo de informe no existe: elige el informe del juez o el informe para el autor.")
    inf = _normalizar_informe(informe, rasgos)
    rasgos_ids, metricas_ids = claves_del_anexo(informe, rasgos)
    capas = palabras_por_capa if palabras_por_capa is not None else inf.get("palabras_por_capa")
    if para == "autor":
        return _generar_para_autor(inf, capas, rasgos_ids, metricas_ids)

    pdf = _DocumentoPDF()
    pdf.add_page()
    _pintar_cabecera(pdf, inf)
    _pintar_veredicto(pdf, inf)
    if capas is not None:
        _pintar_base_referencia(pdf, capas, titulo=titulo_base or TITULO_BASE_UTILIZADA)
    if len(inf["capitulos"]) > 1:
        _pintar_tabla_capitulos(pdf, inf["capitulos"], con_claude=inf["nivel"] != "rapido")
    _pintar_pruebas_e_indicios(pdf, inf)
    _pintar_nota_limites(pdf)
    _pintar_anexo(pdf, rasgos_ids, metricas_ids)
    return bytes(pdf.output())
