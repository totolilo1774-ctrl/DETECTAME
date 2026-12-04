import io
import re

from pypdf import PdfReader

from detectame.analisis import Informe, ResumenCapitulo
from detectame.claude_lector import HallazgoVerificado
from detectame.comparador import Evidencia
from detectame.detector import Contribucion, Prediccion
from detectame.informe_pdf import AVISO_USO, NOTA_USO_RESPONSABLE, generar_pdf
from detectame.metricas import cargar_rasgos
from detectame.pangram_cliente import VentanaPangram
from detectame.textos import Tramo
from detectame.veredicto import AVISO_RESPALDO, FIABILIDAD_SIN_MEDIR, Veredicto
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
    assert "lectura de Claude" in texto and "respaldo" not in texto


def test_pdf_propio_con_fiabilidad_y_segunda_opinion():
    inf = informe_ejemplo(
        porcentaje=0.86,
        fuente="propio",
        segunda_opinion=0.74,
        fiabilidad="Este detector confunde el 3 % de los párrafos humanos con IA (el 2 % de los tuyos).",
        pangram_parcial=True,
        pangram_bloques=(4, 10),
    )
    texto = " ".join(extraer_texto_pdf(generar_pdf(inf)).split())
    assert "86 %" in texto
    assert "detector propio" in texto
    assert "Fiabilidad del detector propio. Este detector confunde el 3 % de los párrafos humanos con IA" in texto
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
    p1 = "Primer párrafo bastante uniforme con frases de quince palabras exactas."
    p2 = "Segundo párrafo con vocabulario pobre fuera del grupo marcado."
    texto_orig = f"{p1}\n\n{p2}"
    t1 = Tramo(0, len(p1), p1)
    t2 = Tramo(texto_orig.index(p2), len(texto_orig), p2)
    ev1 = _evidencia(t1, "Ningún párrafo humano de tu base tiene las frases tan uniformes en longitud.")
    ev2 = _evidencia(
        t2,
        "Solo el 0,5 % de los párrafos humanos de tu base tiene un vocabulario tan pobre.",
        clave="riqueza_lexica",
    )
    pred = Prediccion(
        tramo=t1,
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
        evidencias=[ev1, ev2],
        ventanas=[],
        predicciones=[pred],
        nivel="rapido",
    )
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert "Discrepancia" in texto
    assert "88 % IA. El 100 % del peso viene de la uniformidad de las frases." in texto
    assert "Cifras fuera de lo normal sin hallazgo de Claude" in texto
    assert "análisis rápido" in texto
    # ev1 ya salió dentro del grupo marcado: no debe repetirse en la sección de cifras sueltas
    assert texto.count("tan uniformes en longitud") == 1
    assert "un vocabulario tan pobre" in texto.split("Cifras fuera de lo normal sin hallazgo de Claude", 1)[1]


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


def test_pdf_pangram_en_tramo_en_porcentaje():
    inf = informe_ejemplo(porcentaje=0.82, fuente="pangram")
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert "Pangram en este tramo: 82 %" in texto
    assert "Pangram en este tramo: 0,82" not in texto

    # Dict sintético sin hallazgos/evidencias ni ventanas con pangram_texto decimal
    sintetico = {
        "texto": "Frase de prueba breve.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.82, "categoria": "probablemente IA"},
        "marcas": [
            {
                "tipo": "hallazgo",
                "inicio": 0,
                "fin": 22,
                "intensidad": 3,
                "solo_claude": False,
                "explicacion": "Prueba sintética.",
                "pangram_texto": "0,82",
            }
        ],
    }
    texto_sin = extraer_texto_pdf(generar_pdf(sintetico))
    assert "Pangram en este tramo: 82 %" in texto_sin
    assert "Pangram en este tramo: 0,82" not in texto_sin


def test_pdf_pangram_bloques_usa_formato_num():
    inf = informe_ejemplo(
        porcentaje=0.86,
        fuente="propio",
        segunda_opinion=0.74,
        pangram_parcial=True,
        pangram_bloques=(12_000, 15_000),
    )
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert "Pangram: 74 % de IA (sobre 12.000 de 15.000 bloques)" in texto


def test_pdf_rapido_sin_evidencias_fuera_de_grupos_omite_seccion_sueltas():
    texto_orig = "Primer párrafo bastante uniforme con frases de quince palabras exactas."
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
        lectura_claude="",
        texto=texto_orig,
        hallazgos=[],
        evidencias=[ev],
        ventanas=[],
        predicciones=[pred],
        nivel="rapido",
    )
    texto = extraer_texto_pdf(generar_pdf(inf))
    assert texto.count("tan uniformes en longitud") == 1
    assert "Cifras fuera de lo normal sin hallazgo de Claude" not in texto


def test_pdf_reconstruye_desde_crudos_e_ignora_textos_manipulados():
    rasgos = cargar_rasgos()
    inf = informe_ejemplo(
        porcentaje=0.82,
        fuente="propio",
        segunda_opinion=0.74,
        pangram_parcial=True,
        pangram_bloques=(4, 10),
    )
    d = vista_informe(inf, rasgos)
    # Simular manipulación desde el navegador de todos los textos pre-formateados
    d["palabras_texto"] = "999.999"
    d["veredicto"]["porcentaje_texto"] = "1 %"
    d["veredicto"]["segunda_opinion_texto"] = "Pangram: 0 % MANIPULADO"
    d["veredicto"]["fuente_texto"] = "FUENTE FALSA"
    d["capitulos"][0]["porcentaje_texto"] = "2 %"
    d["marcas"][0]["evidencias_texto"] = ["CIFRA INVENTADA 99 %"]
    d["marcas"][0]["predicciones_texto"] = ["PREDICCION INVENTADA"]
    d["marcas"][0]["pangram_texto"] = "0,01"

    texto = extraer_texto_pdf(generar_pdf(d, rasgos=rasgos))
    assert "82 %" in texto
    assert "Pangram: 74 % de IA (sobre 4 de 10 bloques)" in texto
    assert "Solo el 0,8 %" in texto
    assert "Pangram en este tramo: 82 %" in texto
    for falso in ("999.999", "MANIPULADO", "FUENTE FALSA", "CIFRA INVENTADA", "PREDICCION INVENTADA"):
        assert falso not in texto


def test_pdf_tope_de_marcas_lanza_value_error():
    import pytest
    from detectame.informe_pdf import MAX_MARCAS_PDF, validar_informe_dict

    base = {
        "texto": "Texto breve.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.5, "categoria": "mixto"},
    }
    for campo in ("marcas", "hallazgos", "evidencias"):
        exceso = {**base, campo: [{} for _ in range(MAX_MARCAS_PDF + 1)]}
        with pytest.raises(ValueError, match="máximo"):
            validar_informe_dict(exceso)


def test_pdf_titulo_base_personalizado():
    inf = informe_ejemplo()
    texto = extraer_texto_pdf(
        generar_pdf(
            inf,
            palabras_por_capa={"clasicos": 1000},
            titulo_base="Base de referencia actual (al exportar)",
        )
    )
    assert "Base de referencia actual (al exportar)" in texto


# --- Anexo de rasgos ------------------------------------------------------------------------

def _plano(texto: str) -> str:
    return " ".join(texto.split())


def _anexo_del_pdf(pdf: bytes) -> str:
    texto = _plano(extraer_texto_pdf(pdf))
    assert "Anexo: rasgos de IA que aparecen en este texto" in texto
    return texto.split("Anexo: rasgos de IA que aparecen en este texto", 1)[1]


def test_pdf_anexo_con_los_rasgos_y_medidas_del_informe():
    from detectame.anexo import cargar_anexo

    anexo = _anexo_del_pdf(generar_pdf(informe_ejemplo()))
    a = cargar_anexo()
    no_solo = next(r for r in a["rasgos"] if r["id"] == "no_solo_sino")
    uniforme = next(m for m in a["metricas"] if m["id"] == "variacion_frases")
    assert no_solo["nombre"] in anexo and uniforme["nombre"] in anexo
    assert "Por qué suena a IA" in anexo and "Escrito por una persona" in anexo
    assert no_solo["ejemplos"][0]["texto"] in anexo and no_solo["en_su_lugar"] in anexo
    assert "Cómo lo mide el programa" in anexo
    # Solo lo que aparece en el informe: ni otros rasgos ni otras medidas.
    otros = [r["nombre"] for r in a["rasgos"] if r["id"] != "no_solo_sino"]
    otros += [m["nombre"] for m in a["metricas"] if m["id"] != "variacion_frases"]
    assert not [n for n in otros if n in anexo]


def test_pdf_anexo_desde_dict_con_crudos_y_desde_marcas():
    from detectame.informe_pdf import claves_del_anexo

    rasgos = cargar_rasgos()
    inf = informe_ejemplo(
        evidencias=[
            Evidencia(Tramo(0, 5, "En de"), "rasgo", "resumen_conclusion", 1.0, None, {}, 9.0, 1.0, None, "x"),
            _evidencia(Tramo(0, 5, "En de"), "y", clave="riqueza_lexica"),
        ],
    )
    d = vista_informe(inf, rasgos)
    assert claves_del_anexo(d, rasgos) == ({"no_solo_sino", "resumen_conclusion"}, {"riqueza_lexica", "variacion_frases"})
    assert claves_del_anexo(inf, rasgos) == claves_del_anexo(d, rasgos)
    # Un dict con solo las marcas redactadas: los rasgos llegan por su nombre.
    solo_marcas = {k: v for k, v in d.items() if k not in ("hallazgos", "evidencias")}
    assert claves_del_anexo(solo_marcas, rasgos) == ({"no_solo_sino"}, set())
    anexo = _anexo_del_pdf(generar_pdf(d, rasgos=rasgos))
    assert next(r.nombre for r in rasgos if r.id == "resumen_conclusion") in anexo


def test_pdf_anexo_inicios_repetidos_no_sale_dos_veces():
    from detectame.anexo import cargar_anexo

    t = Tramo(0, 10, "Ella abrió")
    h = HallazgoVerificado(tramo=t, rasgos=["inicios_repetidos"], opinion_del_modelo=False,
                           explicacion="x", sugerencia=None, intensidad=2, evidencias=[])
    inf = informe_ejemplo(hallazgos=[h], evidencias=[_evidencia(t, "z", clave="inicios_repetidos")])
    anexo = _anexo_del_pdf(generar_pdf(inf))
    metrica = next(m for m in cargar_anexo()["metricas"] if m["id"] == "inicios_repetidos")
    assert metrica["por_que"] not in anexo  # ya lo explica la entrada del rasgo
    assert anexo.count("Por qué suena a IA") == 1


def test_pdf_anexo_vacio_es_una_linea():
    from detectame.informe_pdf import NOTA_ANEXO_VACIO

    pdf = generar_pdf(informe_ejemplo(hallazgos=[], evidencias=[]))
    anexo = _anexo_del_pdf(pdf)
    assert NOTA_ANEXO_VACIO in anexo
    assert "Por qué suena a IA" not in anexo


# --- Honestidad del informe (aviso de uso y fiabilidad) -------------------------------------


def _texto_pdf(datos: bytes) -> str:
    return " ".join(extraer_texto_pdf(datos).split())


def test_pdf_lleva_el_aviso_de_uso_en_la_primera_pagina():
    lector = PdfReader(io.BytesIO(generar_pdf(informe_ejemplo())))
    primera = " ".join((lector.pages[0].extract_text() or "").split())
    assert AVISO_USO == "Para uso literario y editorial. No es una prueba concluyente ni sirve para decidir sanciones académicas."
    assert AVISO_USO in primera
    # Antes del veredicto: es lo primero que se lee.
    assert primera.index(AVISO_USO) < primera.index("Veredicto")


def test_pdf_lleva_el_pie_de_uso_responsable():
    texto = _texto_pdf(generar_pdf(informe_ejemplo()))
    assert NOTA_USO_RESPONSABLE in texto
    assert "única base para acusar, sancionar" in texto


def test_pdf_sin_detector_entrenado_dice_que_la_fiabilidad_esta_sin_medir():
    # Un informe antiguo o de Pangram sin fiabilidad: el PDF no se calla.
    texto = _texto_pdf(generar_pdf(informe_ejemplo(fiabilidad=None)))
    assert f"Fiabilidad del detector propio. {FIABILIDAD_SIN_MEDIR}" in texto
    assert "aún no está entrenado" in texto


def test_pdf_fiabilidad_va_en_el_recuadro_del_veredicto():
    inf = informe_ejemplo(fuente="propio", porcentaje=0.9, fiabilidad="Este detector confunde el 4 % de los párrafos humanos con IA.")
    texto = _texto_pdf(generar_pdf(inf))
    assert texto.index("Veredicto") < texto.index("confunde el 4 %") < texto.index("Pruebas")


def test_pdf_con_emojis_no_falla_ni_pierde_el_texto(caplog):
    import logging

    texto = (
        "—No me lo creo 😂 —dijo ella, y puso los ojos en blanco 🙄 mientras miraba 👀 la puerta. "
        "El pueblo permanecía tranquilo aquella mañana de otoño, con niebla y silencio."
    )
    with caplog.at_level(logging.WARNING):
        pdf = generar_pdf(informe_ejemplo(texto=texto))
    assert not [r for r in caplog.records if "missing the following glyphs" in r.getMessage()]
    extraido = extraer_texto_pdf(pdf)
    assert "No me lo creo" in extraido and "dijo ella" in extraido
    assert "👀" not in extraido and "□" in extraido  # el emoji sin glifo se cambia por un símbolo neutro


def test_pdf_rapido_no_pone_hallazgos_0_en_los_capitulos():
    cap1 = "Capítulo 1\n\nEl tren llegó tarde aquella tarde gris."
    cap2 = "Capítulo 2\n\nNadie abrió la puerta principal."
    texto = f"{cap1}\n\n{cap2}"
    ini2 = texto.index(cap2)
    inf = informe_ejemplo(
        porcentaje=0.4, fuente="propio", texto=texto, hallazgos=[], evidencias=[], ventanas=[], nivel="rapido",
        capitulos=[
            ResumenCapitulo(Tramo(0, ini2, cap1), "Capítulo 1", 0.41, 0),
            ResumenCapitulo(Tramo(ini2, len(texto), cap2), "Capítulo 2", 0.39, 0),
        ],
    )
    extraido = extraer_texto_pdf(generar_pdf(inf))
    tabla = extraido.split("Capítulos", 1)[1].split("Pruebas", 1)[0]
    assert "41 %" in tabla and "Hallazgos" in tabla
    assert re.search(r"41 %\s*—", tabla) and not re.search(r"41 %\s*0\b", tabla)
