"""Generación del informe PDF del modo juez (spec §7.4, §7.6 y §7.7).

Usa `fpdf2` con las fuentes DejaVuSans incluidas en `detectame/fuentes/` para asegurar
comillas latinas «», rayas —, tildes, ñ y símbolos (€, →, ·).
"""

import math
from collections.abc import Mapping
from pathlib import Path

from fpdf import FPDF

from detectame.analisis import Informe
from detectame.formato import num, pct
from detectame.metricas import Rasgo, cargar_rasgos
from detectame.referencia import CAPAS, CAPAS_ORIGINALES
from detectame.rutas import ruta_paquete
from detectame.textos import contar_palabras
from detectame.veredicto import AVISO_RESPALDO, SIN_VEREDICTO
from detectame.vista import (
    FUENTES as FUENTES_VEREDICTO,
    LECTURAS_CLAUDE,
    SIN_CIFRA,
    SIN_VEREDICTO_TEXTO,
    UMBRAL_SOPORTE,
    fecha_texto,
    intensidad,
    vista_informe,
)

CARPETA_FUENTES = ruta_paquete("fuentes")
FAMILIA = "DejaVu"

NOMBRES_CAPA = {
    "clasicos": "clásicos",
    "moderna": "moderna",
    "propia": "tus libros",
    "traducida": "traducciones",
    "ia_control": "IA de control",
}

NOTA_LIMITES = "Nota de límites: ningún detector es infalible. Este informe es un indicio, no una prueba concluyente."
NOTA_SIN_PRUEBAS = "Ninguna prueba confirmada en este análisis."
NOTA_GRUPOS_RAPIDO = "Sin lectura de Claude: estos son los grupos de párrafos que el detector propio marca."
NOTA_INDICIOS = "Claude los señala, pero ni Pangram ni el detector propio dan a ese tramo una puntuación de 0,5 o más."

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
    bloques = veredicto.get("pangram_bloques")
    if bloques is not None:
        if (
            not isinstance(bloques, (list, tuple))
            or len(bloques) != 2
            or not _es_entero(bloques[0])
            or not _es_entero(bloques[1])
        ):
            raise ValueError("El campo «pangram_bloques» debe contener exactamente dos números enteros.")

    _lista_textos(d.get("avisos"), "avisos")
    for campo in ("marcas", "capitulos", "grupos", "hallazgos", "evidencias", "ventanas", "predicciones"):
        _lista_dicts(d.get(campo), campo)

    capas = d.get("palabras_por_capa")
    if capas is not None:
        if not isinstance(capas, Mapping) or not all(isinstance(k, str) and _es_entero(v) for k, v in capas.items()):
            raise ValueError("El campo «palabras_por_capa» del informe no tiene el formato esperado.")


def _solapa(a: int, b: int, c: int, d: int) -> bool:
    return a < d and c < b


def _sin_repetir(textos: list[str]) -> list[str]:
    return list(dict.fromkeys(t for t in textos if t))


def _capitulo_de(capitulos: list[dict], posicion: int) -> int:
    for i, c in enumerate(capitulos):
        tramo = c.get("tramo") or {}
        if tramo.get("inicio", 0) <= posicion < tramo.get("fin", 0):
            return i
    for i, c in enumerate(capitulos):
        if (c.get("tramo") or {}).get("inicio", 0) > posicion:
            return i
    return max(len(capitulos) - 1, 0)


def _normalizar_veredicto(raw: Mapping) -> dict:
    v = dict(raw)
    fuente = str(v.get("fuente") or "respaldo")
    porcentaje_ia = _a_numero_finito(v["porcentaje_ia"], "porcentaje_ia") if v.get("porcentaje_ia") is not None else None
    porcentaje_texto = v.get("porcentaje_texto")
    if porcentaje_texto is None and porcentaje_ia is not None:
        porcentaje_texto = pct(100 * porcentaje_ia)
    categoria = str(v.get("categoria") or "")
    segunda = _a_numero_finito(v["segunda_opinion"], "segunda_opinion") if v.get("segunda_opinion") is not None else None
    segunda_texto = v.get("segunda_opinion_texto")
    if segunda_texto is None and segunda is not None:
        segunda_texto = f"Pangram: {pct(100 * segunda)} de IA"
        bloques = v.get("pangram_bloques")
        if v.get("pangram_parcial") and bloques is not None:
            segunda_texto += f" (sobre {bloques[0]} de {bloques[1]} bloques)"
    sin_veredicto = v.get("sin_veredicto_texto")
    if sin_veredicto is None and categoria == SIN_VEREDICTO:
        sin_veredicto = SIN_VEREDICTO_TEXTO
    lectura = str(v.get("lectura_claude") or "")
    lectura_texto = v.get("lectura_claude_texto")
    if lectura_texto is None and lectura:
        lectura_texto = LECTURAS_CLAUDE.get(lectura, f"Claude, por su parte, lo ve {lectura}.")
    aviso = v.get("aviso")
    if fuente == "respaldo" and not aviso and categoria != SIN_VEREDICTO:
        aviso = AVISO_RESPALDO
    return {
        "fuente": fuente,
        "fuente_texto": str(v.get("fuente_texto") or FUENTES_VEREDICTO.get(fuente, fuente)),
        "porcentaje_ia": porcentaje_ia,
        "porcentaje_texto": None if porcentaje_texto is None else str(porcentaje_texto),
        "categoria": categoria,
        "aviso": None if aviso is None else str(aviso),
        "discrepancia": None if v.get("discrepancia") is None else str(v["discrepancia"]),
        "lectura_claude": lectura,
        "lectura_claude_texto": None if lectura_texto is None else str(lectura_texto),
        "segunda_opinion": segunda,
        "segunda_opinion_texto": None if segunda_texto is None else str(segunda_texto),
        "fiabilidad": None if v.get("fiabilidad") is None else str(v["fiabilidad"]),
        "sin_veredicto_texto": None if sin_veredicto is None else str(sin_veredicto),
    }


def _normalizar_capitulos(raw: list[dict] | None, largo_texto: int) -> list[dict]:
    salida = []
    for c in raw or []:
        tramo = _tramo_dict(c.get("tramo"), "capitulos.tramo")
        inicio = _a_entero(tramo.get("inicio", 0), "capitulos.tramo.inicio")
        fin = _a_entero(tramo.get("fin", largo_texto), "capitulos.tramo.fin")
        p = _a_numero_finito(c["porcentaje_ia"], "capitulos.porcentaje_ia") if c.get("porcentaje_ia") is not None else None
        pct_txt = c.get("porcentaje_texto")
        if not pct_txt:
            pct_txt = pct(100 * p) if p is not None else SIN_CIFRA
        hallazgos = _a_entero(c.get("hallazgos", 0) if c.get("hallazgos") is not None else 0, "capitulos.hallazgos")
        salida.append({
            "tramo": {"inicio": inicio, "fin": fin, "texto": str(tramo.get("texto", ""))},
            "titulo": str(c.get("titulo") or ""),
            "porcentaje_ia": p,
            "porcentaje_texto": str(pct_txt),
            "hallazgos": hallazgos,
        })
    return salida


def _marcas_desde_crudo(d: Mapping, capitulos: list[dict], nombres: dict[str, str]) -> list[dict]:
    ventanas = d.get("ventanas") or []
    predicciones = d.get("predicciones") or []
    hallazgos = d.get("hallazgos") or []
    evidencias = d.get("evidencias") or []

    ventanas_norm = [
        (
            _a_entero(v.get("inicio", 0), "ventanas.inicio"),
            _a_entero(v.get("fin", 0), "ventanas.fin"),
            _a_numero_finito(v.get("puntuacion", 0.0), "ventanas.puntuacion"),
        )
        for v in ventanas
    ]
    preds_norm = []
    for p in predicciones:
        pt = _tramo_dict(p.get("tramo"), "predicciones.tramo")
        preds_norm.append((
            _a_entero(pt.get("inicio", 0), "predicciones.tramo.inicio"),
            _a_entero(pt.get("fin", 0), "predicciones.tramo.fin"),
            _a_numero_finito(p.get("probabilidad_ia", 0.0), "predicciones.probabilidad_ia"),
            str(p.get("texto") or ""),
        ))

    def respaldo(a: int, b: int) -> tuple[float | None, float | None, list[str]]:
        vs = [punt for vi, vf, punt in ventanas_norm if _solapa(a, b, vi, vf)]
        ps = [(prob, txt) for pi, pf, prob, txt in preds_norm if _solapa(a, b, pi, pf)]
        pv = max(vs) if vs else None
        pp = max((prob for prob, _ in ps), default=None)
        return pv, pp, _sin_repetir([txt for _, txt in ps])

    marcas = []
    usadas: set[tuple[int, int, str]] = set()
    for h in hallazgos:
        tramo = _tramo_dict(h.get("tramo"), "hallazgos.tramo")
        a = _a_entero(tramo.get("inicio", 0), "hallazgos.tramo.inicio")
        b = _a_entero(tramo.get("fin", 0), "hallazgos.tramo.fin")
        pv, pp, textos_pred = respaldo(a, b)
        apoyos = [x for x in (pv, pp) if x is not None]
        soporte = max(apoyos) if apoyos else None
        solo = soporte is None or soporte < UMBRAL_SOPORTE
        evs_h = _lista_dicts(h.get("evidencias"), "hallazgos.evidencias")
        for e in evs_h:
            et = _tramo_dict(e.get("tramo"), "evidencias.tramo")
            usadas.add((
                _a_entero(et.get("inicio", 0), "evidencias.tramo.inicio"),
                _a_entero(et.get("fin", 0), "evidencias.tramo.fin"),
                str(e.get("clave", "")),
            ))
        inten = _a_entero(h.get("intensidad", 1), "hallazgos.intensidad")
        rasgos_h = _lista_textos(h.get("rasgos"), "hallazgos.rasgos")
        marcas.append({
            "tipo": "hallazgo",
            "inicio": a,
            "fin": b,
            "cita": tramo.get("texto"),
            "intensidad": 1 if solo else max(inten, intensidad(soporte)),
            "solo_claude": solo,
            "predicciones_texto": textos_pred,
            "evidencias_texto": _sin_repetir([str(e.get("texto") or "") for e in evs_h]),
            "rasgos": [nombres.get(r, r) for r in rasgos_h],
            "opinion_del_modelo": bool(h.get("opinion_del_modelo")),
            "explicacion": h.get("explicacion"),
            "pangram_texto": None if pv is None else num(pv, 2),
        })

    sueltas: dict[tuple[int, int], list[str]] = {}
    for e in evidencias:
        et = _tramo_dict(e.get("tramo"), "evidencias.tramo")
        clave = (
            _a_entero(et.get("inicio", 0), "evidencias.tramo.inicio"),
            _a_entero(et.get("fin", 0), "evidencias.tramo.fin"),
            str(e.get("clave", "")),
        )
        if clave not in usadas:
            sueltas.setdefault((clave[0], clave[1]), []).append(str(e.get("texto") or ""))
    for (a, b), textos in sueltas.items():
        pv, pp, textos_pred = respaldo(a, b)
        apoyos = [x for x in (pv, pp) if x is not None]
        marcas.append({
            "tipo": "evidencia",
            "inicio": a,
            "fin": b,
            "cita": None,
            "intensidad": intensidad(max(apoyos)) if apoyos else 1,
            "solo_claude": False,
            "predicciones_texto": textos_pred,
            "evidencias_texto": _sin_repetir(textos),
            "rasgos": [],
            "opinion_del_modelo": False,
            "explicacion": None,
            "pangram_texto": None if pv is None else num(pv, 2),
        })
    marcas.sort(key=lambda m: (m["inicio"], -m["fin"]))
    for m in marcas:
        m["capitulo"] = _capitulo_de(capitulos, m["inicio"])
    return marcas


def _grupos_desde_crudo(d: Mapping, capitulos: list[dict]) -> list[dict]:
    evidencias = d.get("evidencias") or []
    evs_norm = []
    for e in evidencias:
        et = _tramo_dict(e.get("tramo"), "evidencias.tramo")
        evs_norm.append((
            _a_entero(et.get("inicio", 0), "evidencias.tramo.inicio"),
            _a_entero(et.get("fin", 0), "evidencias.tramo.fin"),
            str(e.get("texto") or ""),
        ))
    grupos = []
    for p in d.get("predicciones") or []:
        tramo = _tramo_dict(p.get("tramo"), "predicciones.tramo")
        a = _a_entero(tramo.get("inicio", 0), "predicciones.tramo.inicio")
        b = _a_entero(tramo.get("fin", 0), "predicciones.tramo.fin")
        prob = _a_numero_finito(p.get("probabilidad_ia", 0.0), "predicciones.probabilidad_ia")
        grupos.append({
            "inicio": a,
            "fin": b,
            "cita": tramo.get("texto"),
            "probabilidad": prob,
            "porcentaje_texto": pct(100 * prob),
            "intensidad": intensidad(prob) if prob >= UMBRAL_SOPORTE else 0,
            "texto": str(p.get("texto") or ""),
            "evidencias_texto": _sin_repetir([txt for ei, ef, txt in evs_norm if _solapa(a, b, ei, ef)]),
            "capitulo": _capitulo_de(capitulos, a),
        })
    return grupos


def _normalizar_informe(informe: Informe | Mapping, rasgos: list[Rasgo] | None) -> dict:
    if isinstance(informe, Informe):
        d = vista_informe(informe, rasgos if rasgos is not None else cargar_rasgos())
        aviso_v = d["veredicto"].get("aviso") or ""
        d["avisos"] = _sin_repetir([a for a in d.get("avisos") or [] if a and a != aviso_v and a not in aviso_v])
        return d
    if not isinstance(informe, Mapping):
        raise ValueError("El informe debe ser un objeto Informe o un diccionario.")

    validar_informe_dict(informe)
    d = dict(informe)
    texto = d.get("texto") or ""
    palabras = d.get("palabras")
    if palabras is None:
        palabras = contar_palabras(texto)
    palabras_texto = str(d.get("palabras_texto") or num(palabras))
    nivel = str(d.get("nivel") or "completo")
    fecha_txt = d.get("fecha_texto")
    if not fecha_txt and d.get("fecha"):
        try:
            fecha_txt = fecha_texto(str(d["fecha"]))
        except ValueError:
            fecha_txt = str(d["fecha"])
    veredicto = _normalizar_veredicto(d["veredicto"])
    capitulos = _normalizar_capitulos(d.get("capitulos"), len(texto))

    if d.get("marcas") is not None:
        max_cap = max(len(capitulos) - 1, 0)
        marcas = []
        for m in d["marcas"]:
            inicio = _a_entero(m.get("inicio", 0), "marcas.inicio")
            fin = _a_entero(m.get("fin", inicio), "marcas.fin")
            inten = _a_entero(m.get("intensidad", 1), "marcas.intensidad")
            cap_idx = _a_entero(m["capitulo"], "marcas.capitulo") if m.get("capitulo") is not None else _capitulo_de(capitulos, inicio)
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
                "pangram_texto": m.get("pangram_texto"),
                "capitulo": min(max(cap_idx, 0), max_cap),
            })
    else:
        lista_rasgos = rasgos if rasgos is not None else cargar_rasgos()
        marcas = _marcas_desde_crudo(d, capitulos, {r.id: r.nombre for r in lista_rasgos})

    if d.get("grupos") is not None:
        max_cap = max(len(capitulos) - 1, 0)
        grupos = []
        for g in d["grupos"]:
            inicio = _a_entero(g.get("inicio", 0), "grupos.inicio")
            fin = _a_entero(g.get("fin", inicio), "grupos.fin")
            inten = _a_entero(g.get("intensidad", 0), "grupos.intensidad")
            cap_idx = _a_entero(g["capitulo"], "grupos.capitulo") if g.get("capitulo") is not None else _capitulo_de(capitulos, inicio)
            grupos.append({
                "inicio": inicio,
                "fin": fin,
                "cita": g.get("cita"),
                "intensidad": inten,
                "texto": str(g.get("texto") or ""),
                "evidencias_texto": [x for x in _lista_textos(g.get("evidencias_texto"), "grupos.evidencias_texto") if x],
                "capitulo": min(max(cap_idx, 0), max_cap),
            })
    else:
        grupos = _grupos_desde_crudo(d, capitulos)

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
        "fecha_texto": str(fecha_txt or ""),
        "veredicto": veredicto,
        "capitulos": capitulos,
        "marcas": marcas,
        "grupos": grupos,
        "avisos": avisos,
        "palabras_por_capa": d.get("palabras_por_capa"),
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
    trozo = texto[inicio:fin] if texto and inicio < len(texto) else str(item.get("cita") or "")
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
        self.set_title("Detectame · Informe de análisis")
        self.set_creator("Detectame")

    def footer(self) -> None:
        self.set_y(-14)
        self.set_draw_color(*_BORDE)
        self.set_line_width(0.25)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)
        self.set_font(FAMILIA, "", 8)
        self.set_text_color(*_TENUE)
        mitad = self.epw / 2
        self.cell(mitad, 4.5, "Detectame · Informe de análisis", align="L")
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


def _pintar_cabecera(pdf: _DocumentoPDF, inf: dict) -> None:
    pdf.set_font(FAMILIA, "B", 16)
    pdf.set_text_color(*_TINTA)
    pdf.cell(pdf.epw, 8, "Detectame · Informe de análisis", align="L", new_x="LMARGIN", new_y="NEXT")
    nivel_txt = "análisis rápido" if inf["nivel"] == "rapido" else "análisis completo"
    meta = [t for t in (inf["fecha_texto"], f"{inf['palabras_texto']} palabras", nivel_txt) if t]
    pdf.parrafo(" · ".join(meta), tamano=9, alto=4.6, color=_TENUE, espacio_despues=2.5)
    pdf.set_draw_color(*_ACENTO)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)


def _pintar_veredicto(pdf: _DocumentoPDF, inf: dict) -> None:
    v = inf["veredicto"]
    pdf.titulo_seccion("Veredicto")
    if v["porcentaje_texto"]:
        titular = f"{v['porcentaje_texto']} de IA"
        if v["categoria"]:
            titular += f" · {v['categoria']}"
    else:
        cat = v["categoria"]
        titular = cat[:1].upper() + cat[1:] if cat else "Sin veredicto"
    pdf.parrafo(titular, estilo="B", tamano=14, alto=7.0, color=_TINTA, espacio_despues=1.5)
    pdf.parrafo(f"Fuente: {v['fuente_texto']}", tamano=9.5, alto=5.0, color=_TENUE, espacio_despues=2.0)

    if v.get("sin_veredicto_texto"):
        pdf.parrafo(v["sin_veredicto_texto"], tamano=9.3, alto=4.9, espacio_despues=2.0)
    if v.get("fiabilidad"):
        pdf.parrafo(v["fiabilidad"], tamano=9.3, alto=4.9, color=_TENUE, espacio_despues=2.0)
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


def _pintar_base_referencia(pdf: _DocumentoPDF, palabras_por_capa: Mapping[str, int]) -> None:
    pdf.titulo_seccion("Base de referencia utilizada")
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


def _pintar_tabla_capitulos(pdf: _DocumentoPDF, capitulos: list[dict]) -> None:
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
        pdf.cell(w_hal, 5.2, _limpiar(num(cap["hallazgos"])), align="R")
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


def generar_pdf(
    informe: Informe | dict,
    palabras_por_capa: Mapping[str, int] | None = None,
    rasgos: list[Rasgo] | None = None,
) -> bytes:
    """Genera el informe PDF del modo juez como bytes."""
    inf = _normalizar_informe(informe, rasgos)
    capas = palabras_por_capa if palabras_por_capa is not None else inf.get("palabras_por_capa")

    pdf = _DocumentoPDF()
    pdf.add_page()
    _pintar_cabecera(pdf, inf)
    _pintar_veredicto(pdf, inf)
    if capas is not None:
        _pintar_base_referencia(pdf, capas)
    if len(inf["capitulos"]) > 1:
        _pintar_tabla_capitulos(pdf, inf["capitulos"])
    _pintar_pruebas_e_indicios(pdf, inf)
    _pintar_nota_limites(pdf)
    return bytes(pdf.output())
