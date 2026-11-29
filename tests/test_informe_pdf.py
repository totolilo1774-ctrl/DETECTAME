import io

from pypdf import PdfReader

from detectame.analisis import Informe, ResumenCapitulo
from detectame.claude_lector import HallazgoVerificado
from detectame.comparador import Evidencia
from detectame.detector import Contribucion, Prediccion
from detectame.informe_pdf import generar_pdf
from detectame.metricas import cargar_rasgos
from detectame.pangram_cliente import VentanaPangram
from detectame.textos import Tramo
from detectame.veredicto import AVISO_RESPALDO, Veredicto
from detectame.vista import vista_informe


def extraer_texto_pdf(datos: bytes) -> str:
    lector = PdfReader(io.BytesIO(datos))
    return "\n".join(pagina.extract_text() or "" for pagina in lector.pages)


def _evidencia(tramo: Tramo, texto: str, clave: str = "variacion_frases") -> Evidencia:
    return Evidencia(
        tramo=tramo,
        tipo="metrica",
        clave=clave,
        valor=1.2,
        percentil=0.8,
        percentil_por_capa={"clasicos": 0.5},
        frecuencia_texto=None,
        frecuencia_base=None,
        parecido_control=True,
        texto=texto,
    )


def informe_ejemplo(
    *,
    porcentaje: float | None = 0.82,
    fuente: str = "pangram",
    categoria: str | None = None,
    aviso: str | None = None,
    discrepancia: str | None = None,
    lectura_claude: str = "probablemente IA",
    segunda_opinion: float | None = None,
    fiabilidad: str | None = None,
    pangram_parcial: bool = False,
    pangram_bloques: tuple[int, int] | None = None,
    texto: str | None = None,
    hallazgos: list[HallazgoVerificado] | None = None,
    evidencias: list[Evidencia] | None = None,
    ventanas: list[VentanaPangram] | None = None,
    predicciones: list[Prediccion] | None = None,
    capitulos: list[ResumenCapitulo] | None = None,
    avisos: list[str] | None = None,
    nivel: str = "completo",
) -> Informe:
    texto = texto or (
        "En definitiva, el pueblo permanecía tranquilo aquella mañana de otoño. "
        "No solo había niebla en las calles, sino también un silencio perfecto y sereno."
    )
    if categoria is None:
        if porcentaje is None:
            categoria = "mixto"
        elif porcentaje >= 0.7:
            categoria = "probablemente IA"
        elif porcentaje <= 0.3:
            categoria = "probablemente humano"
        else:
            categoria = "mixto"
    if fuente == "respaldo" and aviso is None:
        aviso = AVISO_RESPALDO

    t_cita = Tramo(0, texto.index(".") + 1, texto[: texto.index(".") + 1])
    ev_defecto = _evidencia(
        t_cita,
        "Solo el 0,8 % de los párrafos humanos de tu base tiene las frases tan uniformes en longitud.",
    )
    if evidencias is None:
        evidencias = [ev_defecto]
    if hallazgos is None:
        hallazgos = [
            HallazgoVerificado(
                tramo=t_cita,
                rasgos=["no_solo_sino"],
                opinion_del_modelo=False,
                explicacion="Abre el párrafo con una muletilla habitual en textos generados.",
                sugerencia=None,
                intensidad=3,
                evidencias=[ev_defecto],
            )
        ]
    if ventanas is None:
        punt = porcentaje if porcentaje is not None else 0.85
        ventanas = [VentanaPangram(0, len(texto), punt, "AI", "High")] if fuente != "respaldo" else []
    if capitulos is None:
        capitulos = [ResumenCapitulo(Tramo(0, len(texto), texto), "Texto completo", porcentaje, len(hallazgos))]

    return Informe(
        modo="juez",
        texto=texto,
        palabras=len(texto.split()),
        veredicto=Veredicto(
            fuente=fuente,
            porcentaje_ia=porcentaje,
            categoria=categoria,
            aviso=aviso,
            discrepancia=discrepancia,
            lectura_claude=lectura_claude,
            segunda_opinion=segunda_opinion,
            fiabilidad=fiabilidad,
            pangram_parcial=pangram_parcial,
            pangram_bloques=pangram_bloques,
        ),
        ventanas=ventanas,
        hallazgos=hallazgos,
        evidencias=evidencias,
        metricas=[],
        avisos=avisos or [],
        fecha="2026-11-28T10:30:00",
        predicciones=predicciones or [],
        capitulos=capitulos,
        nivel=nivel,
    )


def test_pdf_contiene_lo_esencial():
    pdf = generar_pdf(informe_ejemplo(porcentaje=0.82, fuente="pangram"))
    assert pdf.startswith(b"%PDF")
    texto = extraer_texto_pdf(pdf)
    for trozo in (
        "Detectame",
        "82 %",
        "Pangram",
        "«",
        "»",
        "Pruebas",
        "Solo el 0,8 %",
        "ningún detector es infalible",
    ):
        assert trozo in texto


def test_pdf_respaldo_lleva_aviso():
    pdf = generar_pdf(informe_ejemplo(porcentaje=None, fuente="respaldo"))
    texto = extraer_texto_pdf(pdf)
    assert "fiabilidad es claramente menor" in texto
    assert "respaldo" in texto


def test_pdf_propio_con_fiabilidad_y_segunda_opinion():
    inf = informe_ejemplo(
        porcentaje=0.86,
        fuente="propio",
        segunda_opinion=0.74,
        fiabilidad="Este detector confunde el 3 % de los párrafos humanos con IA (el 2 % de los tuyos).",
        pangram_parcial=True,
        pangram_bloques=(4, 10),
    )
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert "86 %" in texto
    assert "detector propio" in texto
    assert "confunde el 3 % de los párrafos humanos con IA" in texto
    assert "Pangram: 74 % de IA (sobre 4 de 10 bloques)" in texto


def test_pdf_libro_con_tabla_de_capitulos_y_pruebas_agrupadas():
    cap1 = "Capítulo 1\n\nEn definitiva, el tren llegó tarde aquella tarde gris."
    cap2 = "Capítulo 2\n\nCabe destacar que nadie abrió la puerta principal."
    texto_completo = f"{cap1}\n\n{cap2}"
    ini2 = texto_completo.index(cap2)
    c1_ini = texto_completo.index("En definitiva")
    c1_fin = texto_completo.index("gris.") + 5
    c2_ini = texto_completo.index("Cabe destacar")
    c2_fin = texto_completo.index("principal.") + 10

    t1 = Tramo(c1_ini, c1_fin, texto_completo[c1_ini:c1_fin])
    t2 = Tramo(c2_ini, c2_fin, texto_completo[c2_ini:c2_fin])
    inf = informe_ejemplo(
        porcentaje=0.78,
        fuente="propio",
        texto=texto_completo,
        hallazgos=[
            HallazgoVerificado(t1, ["cierre_resumen"], False, "Muletilla en el primero.", None, 3, []),
            HallazgoVerificado(t2, ["cabe_destacar"], False, "Giro académico en el segundo.", None, 2, []),
        ],
        evidencias=[],
        ventanas=[
            VentanaPangram(0, ini2, 0.80, "AI", "High"),
            VentanaPangram(ini2, len(texto_completo), 0.72, "AI", "High"),
        ],
        capitulos=[
            ResumenCapitulo(Tramo(0, ini2, cap1), "Capítulo 1", 0.81, 1),
            ResumenCapitulo(Tramo(ini2, len(texto_completo), cap2), "Capítulo 2", 0.72, 1),
        ],
    )
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert "Capítulos" in texto
    assert "Hallazgos" in texto
    assert "Capítulo 1" in texto and "81 %" in texto
    assert "Capítulo 2" in texto and "72 %" in texto
    assert "Muletilla en el primero." in texto
    assert "Giro académico en el segundo." in texto
    # Pruebas agrupadas por capítulo tras la cabecera «Pruebas».
    bloque_pruebas = texto.split("Pruebas", 1)[1]
    assert bloque_pruebas.index("Capítulo 1") < bloque_pruebas.index("Muletilla en el primero.")
    assert bloque_pruebas.index("Capítulo 2") < bloque_pruebas.index("Giro académico en el segundo.")


def test_pdf_indicios_no_confirmados_y_base_por_capa():
    texto_orig = (
        "En definitiva, el pueblo permanecía tranquilo aquella mañana de otoño. "
        "Además, el reloj dio las doce en punto sin prisa alguna."
    )
    t1 = Tramo(0, texto_orig.index(".") + 1, texto_orig[: texto_orig.index(".") + 1])
    ini2 = texto_orig.index("Además")
    t2 = Tramo(ini2, len(texto_orig), texto_orig[ini2:])
    inf = informe_ejemplo(
        porcentaje=0.55,
        fuente="pangram",
        texto=texto_orig,
        hallazgos=[
            HallazgoVerificado(t1, ["cierre_resumen"], False, "Confirmado por Pangram.", None, 2, []),
            HallazgoVerificado(t2, ["muletilla_ademas"], False, "Solo Claude lo marca.", None, 1, []),
        ],
        evidencias=[],
        ventanas=[
            VentanaPangram(0, t1.fin, 0.85, "AI", "High"),
            VentanaPangram(t2.inicio, t2.fin, 0.15, "Human", "High"),
        ],
    )
    capas = {
        "clasicos": 150_000,
        "moderna": 80_000,
        "propia": 25_000,
        "traducida": 12_000,
        "ia_control": 35_000,
    }
    texto = extraer_texto_pdf(generar_pdf(inf, palabras_por_capa=capas))
    assert "Indicios no confirmados por Pangram" in texto
    assert "Solo Claude lo marca." in texto
    assert "Base de referencia" in texto
    for esperado in ("150.000", "80.000", "25.000", "12.000", "35.000", "tus libros", "IA de control"):
        assert esperado in texto


def test_pdf_palabras_largas_y_unicode_no_rompen():
    larga = "x" * 200
    texto_orig = (
        f"—¿Qué dices, «Ñoño»? —preguntó Ángel con 12,50 € → {larga}. "
        "Luego siguió caminando sin mirar atrás ni una sola vez."
    )
    t = Tramo(0, len(texto_orig), texto_orig)
    inf = informe_ejemplo(
        porcentaje=0.88,
        fuente="pangram",
        texto=texto_orig,
        hallazgos=[
            HallazgoVerificado(t, [], True, f"Contiene símbolos — «», €, →, · y {larga}.", None, 2, []),
        ],
        evidencias=[],
        ventanas=[VentanaPangram(0, len(texto_orig), 0.88, "AI", "High")],
    )
    pdf = generar_pdf(inf)
    assert pdf.startswith(b"%PDF")
    texto = extraer_texto_pdf(pdf)
    for simbolo in ("—", "«", "»", "Ñoño", "Ángel", "€", "→", "·"):
        assert simbolo in texto
    assert "xxxxxxxxxx" in texto


def test_pdf_acepta_informe_dataclass_y_dict():
    inf = informe_ejemplo(porcentaje=0.82, fuente="pangram")
    rasgos = cargar_rasgos()
    pdf_dc = generar_pdf(inf, rasgos=rasgos)
    pdf_vista = generar_pdf(vista_informe(inf, rasgos))
    pdf_crudo = generar_pdf(inf.a_dict(), rasgos=rasgos)
    for datos in (pdf_dc, pdf_vista, pdf_crudo):
        assert datos.startswith(b"%PDF")
        txt = extraer_texto_pdf(datos)
        assert "82 %" in txt and "Pangram" in txt and "ningún detector es infalible" in txt


def test_pdf_rapido_con_grupos_y_cifras_sueltas_y_discrepancia():
    texto_orig = "Primer párrafo bastante uniforme con frases de quince palabras exactas. Segundo tramo parecido."
    t = Tramo(0, len(texto_orig), texto_orig)
    ev = _evidencia(t, "Ningún párrafo humano de tu base tiene las frases tan uniformes en longitud.")
    pred = Prediccion(
        tramo=t,
        probabilidad_ia=0.88,
        contribuciones=[Contribucion("variacion_frases", "la uniformidad de las frases", 100.0)],
        texto="88 % IA. El 100 % del peso viene de la uniformidad de las frases.",
    )
    inf = informe_ejemplo(
        porcentaje=0.88,
        fuente="propio",
        discrepancia="El detector propio da un 88 % de IA y Pangram un 15 %. No coinciden: mira las pruebas antes de fiarte de ninguno.",
        lectura_claude="",
        segunda_opinion=0.15,
        texto=texto_orig,
        hallazgos=[],
        evidencias=[ev],
        ventanas=[],
        predicciones=[pred],
        nivel="rapido",
    )
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert "Discrepancia" in texto
    assert "88 % IA. El 100 % del peso viene de la uniformidad de las frases." in texto
    assert "Cifras fuera de lo normal sin hallazgo de Claude" in texto
    assert "análisis rápido" in texto


def test_pdf_emojis_y_caracteres_de_control():
    texto_orig = (
        "Hola mundo 😀 con controles \x00\x07\x7f\x85\x9f en mitad del texto. "
        "Segunda frase limpia para comprobar la extracción."
    )
    t = Tramo(0, len(texto_orig), texto_orig)
    inf = informe_ejemplo(
        porcentaje=0.81,
        fuente="pangram",
        texto=texto_orig,
        hallazgos=[
            HallazgoVerificado(t, [], False, "Explicación con 😀 y controles \x00\x07\x7f\x9f limpios.", None, 2, []),
        ],
        evidencias=[],
        ventanas=[VentanaPangram(0, len(texto_orig), 0.81, "AI", "High")],
        capitulos=[
            ResumenCapitulo(Tramo(0, 40, texto_orig[:40]), "", 0.81, 1),
            ResumenCapitulo(Tramo(40, len(texto_orig), texto_orig[40:]), "Cap\x7f 2", 0.50, 0),
        ],
    )
    pdf = generar_pdf(inf)
    assert pdf.startswith(b"%PDF")
    texto = extraer_texto_pdf(pdf)
    assert "Hola mundo" in texto
    assert "Segunda frase limpia" in texto
    assert "Explicación con" in texto
    assert "Cap 2" in texto
    for ctrl in ("\x00", "\x07", "\x7f", "\x85", "\x9f"):
        assert ctrl not in texto


def test_pdf_multipagina_con_pie_de_pagina():
    bloques = [
        f"En definitiva, el bloque número {i} presenta una cadencia muy uniforme y cerrada en el relato."
        for i in range(1, 22)
    ]
    texto_orig = " ".join(bloques)
    hallazgos = []
    pos = 0
    for i, b in enumerate(bloques, start=1):
        ini = texto_orig.index(b, pos)
        fin = ini + len(b)
        pos = fin
        t = Tramo(ini, fin, b)
        hallazgos.append(
            HallazgoVerificado(
                t,
                ["no_solo_sino"],
                False,
                f"Explicación detallada del bloque {i}: estructura repetitiva y tono excesivamente simétrico.",
                None,
                3,
                [],
            )
        )
    inf = informe_ejemplo(
        porcentaje=0.89,
        fuente="pangram",
        texto=texto_orig,
        hallazgos=hallazgos,
        evidencias=[],
        ventanas=[VentanaPangram(0, len(texto_orig), 0.89, "AI", "High")],
    )
    pdf = generar_pdf(inf)
    lector = PdfReader(io.BytesIO(pdf))
    total = len(lector.pages)
    assert total >= 2
    pag1 = lector.pages[0].extract_text() or ""
    pag2 = lector.pages[1].extract_text() or ""
    assert f"Página 1 de {total}" in pag1
    assert f"Página 2 de {total}" in pag2


def test_pdf_opinion_del_modelo_y_sin_veredicto():
    texto_orig = "Un párrafo curioso que el modelo marca solo por intuición sin rasgo de la lista."
    t = Tramo(0, len(texto_orig), texto_orig)
    inf_opinion = informe_ejemplo(
        porcentaje=0.77,
        fuente="pangram",
        texto=texto_orig,
        hallazgos=[
            HallazgoVerificado(t, [], True, "Parece redactado con plantilla.", None, 2, []),
        ],
        evidencias=[],
        ventanas=[VentanaPangram(0, len(texto_orig), 0.77, "AI", "High")],
    )
    txt_opinion = extraer_texto_pdf(generar_pdf(inf_opinion))
    assert "Opinión del modelo: no encaja en ningún rasgo de la lista." in txt_opinion

    inf_sin = informe_ejemplo(
        porcentaje=None,
        fuente="respaldo",
        categoria="sin veredicto",
        aviso="Análisis rápido sin detector entrenado: solo hay cifras de comparación.",
        lectura_claude="",
        texto=texto_orig,
        hallazgos=[],
        evidencias=[],
        ventanas=[],
        nivel="rapido",
    )
    txt_sin = extraer_texto_pdf(generar_pdf(inf_sin))
    assert "Sin veredicto" in txt_sin
    assert "El análisis rápido no da porcentaje sin el detector propio." in txt_sin


def test_pdf_validacion_dict_invalido_lanza_value_error():
    import pytest

    base = {
        "texto": "Texto de ejemplo válido.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.5, "categoria": "mixto"},
    }
    invalidos = [
        {"texto": "x", "veredicto": "no-dict"},
        {**base, "veredicto": {"fuente": "pangram", "porcentaje_ia": float("nan")}},
        {**base, "veredicto": {"fuente": "pangram", "porcentaje_ia": True}},
        {**base, "veredicto": {"fuente": "propio", "segunda_opinion": float("inf")}},
        {**base, "veredicto": {"fuente": "propio", "pangram_bloques": "42"}},
        {**base, "veredicto": {"fuente": "propio", "pangram_bloques": [True, 2]}},
        {**base, "avisos": "esto-no-es-lista"},
        {**base, "avisos": [123]},
        {**base, "marcas": [123]},
        {**base, "marcas": [{"inicio": "mal"}]},
        {**base, "capitulos": ["no-dict"]},
        {**base, "grupos": [42]},
        {**base, "hallazgos": ["x"]},
        {**base, "evidencias": ["x"]},
        {**base, "ventanas": ["x"]},
        {**base, "predicciones": ["x"]},
    ]
    for malo in invalidos:
        with pytest.raises(ValueError):
            generar_pdf(malo)
