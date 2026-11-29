"""Informe PDF del modo juez (spec §7.4 y §7.7).

Se compone a partir de la vista del informe (`vista.vista_informe`), la misma que pinta la web,
para que el PDF diga exactamente lo mismo que la página. Las fuentes DejaVu van dentro del
paquete: no se depende de ninguna fuente del sistema.
"""

from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from detectame.vista import UMBRAL_SOPORTE, fecha_larga

FUENTES = Path(__file__).parent / "fuentes"
MAX_PRUEBAS = 300
MAX_CITA = 600
NOTA_FINAL = "Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente."
_FAMILIA = "DejaVu"
_GRIS = (90, 90, 90)
_ROJO = (150, 40, 40)


class _Pdf(FPDF):
    def footer(self) -> None:
        self.set_y(-14)
        self.set_font(_FAMILIA, "", 8)
        self.set_text_color(*_GRIS)
        self.cell(0, 8, f"Página {self.page_no()} de {{nb}}", align="C")


def _nuevo() -> _Pdf:
    pdf = _Pdf(orientation="P", unit="mm", format="A4")
    pdf.add_font(_FAMILIA, "", str(FUENTES / "DejaVuSans.ttf"))
    pdf.add_font(_FAMILIA, "B", str(FUENTES / "DejaVuSans-Bold.ttf"))
    pdf.set_margins(20, 18, 20)
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title("Informe de Detectame")
    pdf.set_creator("Detectame")
    pdf.alias_nb_pages()
    pdf.add_page()
    return pdf


def _texto(pdf: FPDF, texto: str, tam: float = 10, negrita: bool = False, color=(0, 0, 0), sangria: float = 0,
           alto: float | None = None, antes: float = 0, despues: float = 1.5) -> None:
    if antes:
        pdf.ln(antes)
    pdf.set_font(_FAMILIA, "B" if negrita else "", tam)
    pdf.set_text_color(*color)
    pdf.set_x(pdf.l_margin + sangria)
    pdf.multi_cell(0, alto or tam * 0.52, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if despues:
        pdf.ln(despues)


def _titulo(pdf: FPDF, texto: str, nivel: int = 1) -> None:
    _texto(pdf, texto, tam=13 if nivel == 1 else 11, negrita=True, antes=4 if nivel == 1 else 2, despues=1.5)


def _cabecera(pdf: FPDF, v: dict, d: dict) -> None:
    _texto(pdf, "Informe de Detectame", tam=20, negrita=True, despues=2)
    _texto(pdf, f"{fecha_larga(d['fecha'])} · modo {d['modo']} · {d['palabras_texto']} palabras · "
                f"análisis {'rápido' if d['nivel'] == 'rapido' else 'completo'}", color=_GRIS, despues=3)
    cifra = f"{v['porcentaje_texto']} de IA · {v['categoria']}" if v["porcentaje_texto"] else v["categoria"].capitalize()
    _texto(pdf, cifra, tam=16, negrita=True, despues=1)
    _texto(pdf, f"Fuente: {v['fuente_texto']}")
    if v["sin_veredicto_texto"]:
        _texto(pdf, v["sin_veredicto_texto"])
    if v["segunda_opinion_texto"]:
        _texto(pdf, f"Segunda opinión. {v['segunda_opinion_texto']}")
    if v["discrepancia"]:
        _texto(pdf, f"Discrepancia. {v['discrepancia']}")
    if v["aviso"]:
        _texto(pdf, v["aviso"], color=_ROJO)
    if v["fiabilidad"]:
        _texto(pdf, v["fiabilidad"], color=_GRIS)
    if v["lectura_claude_texto"]:
        _texto(pdf, v["lectura_claude_texto"], color=_GRIS)
    for aviso in d["avisos"]:
        if aviso != v["aviso"] and aviso not in (v["aviso"] or ""):
            _texto(pdf, f"• {aviso}", color=_ROJO, sangria=3)


def _resumen(pdf: FPDF, d: dict) -> None:
    r = d["resumen_libro"]
    if len(d["capitulos"]) < 2 or not (r["capitulos_sospechosos"] or r["rasgos_frecuentes"]):
        return
    _titulo(pdf, "Resumen del libro")
    _texto(pdf, r["veredicto_texto"], negrita=True)
    if r["capitulos_sospechosos"]:
        _texto(pdf, "Capítulos más sospechosos: " + " · ".join(
            f"{c['titulo']} ({c['porcentaje_texto']})" for c in r["capitulos_sospechosos"]))
    if r["rasgos_frecuentes"]:
        _texto(pdf, "Rasgos más frecuentes frente a tu base: " + " · ".join(r["rasgos_frecuentes"]))


def _tabla_capitulos(pdf: FPDF, d: dict, conteo: dict[int, int]) -> None:
    if len(d["capitulos"]) < 2:
        return
    _titulo(pdf, "Capítulos")
    pdf.set_font(_FAMILIA, "", 9)
    pdf.set_text_color(0, 0, 0)
    with pdf.table(col_widths=(110, 25, 35), text_align=("LEFT", "RIGHT", "RIGHT"), line_height=5.5,
                   first_row_as_headings=True) as tabla:
        fila = tabla.row()
        for cab in ("Capítulo", "% IA", "Pruebas"):
            fila.cell(cab)
        for i, c in enumerate(d["capitulos"]):
            fila = tabla.row()
            fila.cell(c["titulo"])
            fila.cell(c["porcentaje_texto"])
            fila.cell(str(conteo.get(i, 0)))
    pdf.ln(2)


def _cita(texto: str, a: int, b: int, maximo: int = MAX_CITA) -> str:
    t = texto[a:b]
    t = f"{t[:maximo].rstrip()}…" if len(t) > maximo else t
    return f"«{t}»"


def _prueba_marca(d: dict, m: dict) -> list[tuple[str, str]]:
    lineas = [("cita", _cita(d["texto"], m["inicio"], m["fin"]))]
    lineas += [("cifra", t) for t in m["predicciones_texto"] + m["evidencias_texto"]]
    if m["rasgos"]:
        lineas.append(("rasgos", "Rasgos: " + " · ".join(m["rasgos"])))
    if m["opinion_del_modelo"]:
        lineas.append(("tenue", "Opinión del modelo: no encaja en ningún rasgo de la lista."))
    if m["explicacion"]:
        lineas.append(("normal", m["explicacion"]))
    if m["pangram_texto"]:
        lineas.append(("tenue", f"Pangram en este tramo: {m['pangram_texto']}"))
    return lineas


def _prueba_grupo(d: dict, g: dict) -> list[tuple[str, str]]:
    return [("cita", _cita(d["texto"], g["inicio"], g["fin"], 300)), ("cifra", g["texto"])] + [
        ("cifra", t) for t in g["evidencias_texto"]]


def _prueba_suelta(d: dict, m: dict) -> list[tuple[str, str]]:
    return [("cita", _cita(d["texto"], m["inicio"], m["fin"], 90))] + [("cifra", t) for t in m["evidencias_texto"]]


_ESTILOS = {
    "cita": dict(negrita=False, color=(40, 40, 40), sangria=4),
    "cifra": dict(color=(0, 0, 0), sangria=4),
    "rasgos": dict(color=(0, 0, 0), sangria=4),
    "normal": dict(color=(0, 0, 0), sangria=4),
    "tenue": dict(color=_GRIS, sangria=4),
}


def _escribir_prueba(pdf: FPDF, n: int, lineas: list[tuple[str, str]]) -> None:
    if pdf.get_y() > pdf.h - 45:
        pdf.add_page()
    pdf.set_font(_FAMILIA, "B", 9)
    pdf.set_text_color(*_GRIS)
    pdf.cell(0, 5, f"{n}.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    for estilo, texto in lineas:
        _texto(pdf, texto, tam=9.5, alto=4.8, despues=0.8, **_ESTILOS[estilo])
    pdf.ln(2.5)


def _bloque(pdf: FPDF, d: dict, elementos: list[dict], pintar, restantes: list[int], contador: list[int]) -> None:
    """Escribe `elementos` agrupados por capítulo (si hay varios) gastando de `restantes` el tope."""
    varios = len(d["capitulos"]) > 1
    actual = None
    for e in elementos:
        if restantes[0] <= 0:
            return
        if varios and e["capitulo"] != actual:
            actual = e["capitulo"]
            _titulo(pdf, d["capitulos"][actual]["titulo"], nivel=2)
        restantes[0] -= 1
        contador[0] += 1
        _escribir_prueba(pdf, contador[0], pintar(d, e))


def _pruebas(pdf: FPDF, d: dict) -> None:
    hallazgos = [m for m in d["marcas"] if m["tipo"] == "hallazgo"]
    confirmadas = [m for m in hallazgos if not m["solo_claude"]]
    indicios = [m for m in hallazgos if m["solo_claude"]]
    sueltas = [m for m in d["marcas"] if m["tipo"] == "evidencia"]
    grupos = [] if hallazgos else [g for g in d["grupos"] if g["intensidad"] >= 2]
    principales, pintar = (confirmadas, _prueba_marca) if confirmadas or not grupos else (grupos, _prueba_grupo)
    total = len(principales) + len(indicios) + len(sueltas)
    restantes, contador = [MAX_PRUEBAS], [0]

    _titulo(pdf, "Pruebas")
    if principales:
        if pintar is _prueba_grupo:
            _texto(pdf, "Sin lectura de Claude: estos son los grupos de párrafos que el detector propio marca.", color=_GRIS)
        _bloque(pdf, d, principales, pintar, restantes, contador)
    else:
        _texto(pdf, "Ninguna prueba confirmada en este análisis.", color=_GRIS)
    if indicios and restantes[0] > 0:
        _titulo(pdf, "Indicios no confirmados por Pangram")
        _texto(pdf, f"Claude los señala, pero ni Pangram ni el detector propio dan a ese tramo una puntuación de "
                    f"{str(UMBRAL_SOPORTE).replace('.', ',')} o más.", color=_GRIS)
        _bloque(pdf, d, indicios, _prueba_marca, restantes, contador)
    if sueltas and restantes[0] > 0:
        _titulo(pdf, "Otras cifras de la base")
        _bloque(pdf, d, sueltas, _prueba_suelta, restantes, contador)
    if total > contador[0]:
        n = total - contador[0]
        _texto(pdf, f"… y {n} {'prueba' if n == 1 else 'pruebas'} más", color=_GRIS, antes=1)


def _base(pdf: FPDF, d: dict) -> None:
    capas = d.get("base_capas") or []
    if not capas:
        return
    _titulo(pdf, "Base de referencia usada")
    _texto(pdf, " · ".join(f"{c['capa']}: {c['palabras_texto']} palabras" for c in capas))


def generar_pdf(informe: dict) -> bytes:
    """PDF A4 del informe del juez. `informe` es la vista (`vista.vista_informe`) más `base_capas`."""
    pdf = _nuevo()
    v = informe["veredicto"]
    _cabecera(pdf, v, informe)
    _resumen(pdf, informe)
    _tabla_capitulos(pdf, informe, _conteo(informe))
    _pruebas(pdf, informe)
    _base(pdf, informe)
    _texto(pdf, NOTA_FINAL, negrita=True, color=_GRIS, antes=6)
    return bytes(pdf.output())


def _conteo(d: dict) -> dict[int, int]:
    hallazgos = [m for m in d["marcas"] if m["tipo"] == "hallazgo"]
    confirmadas = [m for m in hallazgos if not m["solo_claude"]]
    fuente = confirmadas or ([] if hallazgos else [g for g in d["grupos"] if g["intensidad"] >= 2])
    conteo: dict[int, int] = {}
    for e in fuente:
        conteo[e["capitulo"]] = conteo.get(e["capitulo"], 0) + 1
    return conteo
