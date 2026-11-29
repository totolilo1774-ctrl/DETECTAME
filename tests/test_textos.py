import re

import pytest

from detectame.textos import (
    Tramo,
    contar_palabras,
    dividir_en_frases,
    dividir_en_parrafos,
    leer_archivo,
    trocear,
)


def test_frases_respetan_abreviaturas_y_dialogo():
    t = "Llegó el Sr. Gómez. —¿Y ahora qué? —dijo. Nadie contestó..."
    assert [f.texto for f in dividir_en_frases(t)] == [
        "Llegó el Sr. Gómez.",
        "—¿Y ahora qué? —dijo.",
        "Nadie contestó...",
    ]


def test_tramos_apuntan_al_original():
    t = "Uno dos.\n\nTres cuatro."
    for tr in dividir_en_frases(t) + dividir_en_parrafos(t):
        assert t[tr.inicio:tr.fin] == tr.texto


def test_tramos_sin_espacios_en_los_bordes_y_con_saltos_sueltos():
    t = "  Uno dos.  \n\n\n  Tres\ncuatro. Cinco.  \n"
    tramos = dividir_en_frases(t) + dividir_en_parrafos(t)
    assert [p.texto for p in dividir_en_parrafos(t)] == ["Uno dos.", "Tres\ncuatro. Cinco."]
    assert [f.texto for f in dividir_en_frases(t)] == ["Uno dos.", "Tres\ncuatro.", "Cinco."]
    for tr in tramos:
        assert t[tr.inicio:tr.fin] == tr.texto == tr.texto.strip()


def test_texto_vacio():
    assert dividir_en_frases("  \n ") == []
    assert dividir_en_parrafos("") == []
    assert trocear("", 100) == []


def test_trocear_corta_en_parrafo_y_no_supera_maximo():
    t = "\n\n".join(["palabra " * 40] * 10)
    bloques = trocear(t, max_palabras=100)
    assert len(bloques) == 5
    assert all(contar_palabras(b.texto) <= 100 for b in bloques)
    assert all(b.texto.endswith("palabra") for b in bloques)
    assert re.sub(r"\s", "", "".join(t[b.inicio:b.fin] for b in bloques)) == re.sub(r"\s", "", t)
    assert all(b.texto == t[b.inicio:b.fin] for b in bloques)


def test_parrafo_gigante_se_corta_por_frases():
    t = "Frase corta aquí. " * 300
    bloques = trocear(t, 100)
    assert len(bloques) > 1
    assert all(contar_palabras(b.texto) <= 100 for b in bloques)
    assert all(b.texto.endswith(".") and b.texto == t[b.inicio:b.fin] for b in bloques)


def test_frase_mas_larga_que_el_maximo_es_su_propio_bloque():
    larga = " ".join(["largo"] * 30) + "."
    t = "Corta una.\n\n" + larga + " Corta dos."
    bloques = trocear(t, 10)
    assert larga in [b.texto for b in bloques]
    assert [contar_palabras(b.texto) for b in bloques if b.texto != larga] == [2, 2]


def test_pdf_maquetado_sin_numeros_ni_guiones(pdf_maquetado):
    texto = leer_archivo("libro.pdf", pdf_maquetado)
    assert "pala- bra" not in texto and "palabra" in texto
    assert "pala-" not in texto
    # el cuerpo del fixture no tiene cifras: ningún número de página sobrevive, ni suelto ni pegado
    assert not re.search(r"\d", texto)
    assert texto.count("NO QUIERO IR A TRABAJAR") == 0  # cabecera repetida eliminada


def test_pdf_reconstruye_parrafos(pdf_maquetado):
    parrafos = [p.texto for p in dividir_en_parrafos(leer_archivo("libro.pdf", pdf_maquetado))]
    assert parrafos[0].startswith("Era una mañana") and parrafos[0].endswith("Caminó despacio.")
    assert "\n" not in parrafos[0]
    assert "«No quiero ir», dijo en voz baja." in parrafos
    assert any(p.startswith("El autobús") and p.endswith("otra manera.") for p in parrafos)


def test_docx_se_lee_por_parrafos(docx_sencillo):
    texto = leer_archivo("a.docx", docx_sencillo)
    assert [p.texto for p in dividir_en_parrafos(texto)] == [
        "Primer párrafo del documento.",
        "Segundo párrafo, con otra frase.",
    ]


def test_txt_y_md():
    assert leer_archivo("a.txt", "Hola\r\nmundo".encode("utf-8")) == "Hola\nmundo"
    assert leer_archivo("A.MD", "# Título".encode("utf-8")) == "# Título"
    assert leer_archivo("a.txt", "año".encode("latin-1")) == "año"


def test_formato_no_admitido():
    with pytest.raises(ValueError, match="Formato no admitido"):
        leer_archivo("x.odt", b"")


def test_tramo_es_inmutable():
    with pytest.raises(Exception):
        Tramo(0, 1, "a").inicio = 3  # type: ignore[misc]


def test_epub_respeta_orden_y_parrafos(epub_minimo):  # spine: cap2 antes que cap1
    t = leer_archivo("libro.epub", epub_minimo)
    assert t.index("Segundo capítulo") < t.index("Primer capítulo")
    assert "\n\n" in t and "<p>" not in t
    assert "con espacios raros y & entidades." in t
    assert "«así»" in t


def test_epub_sin_notas_ni_indice(epub_minimo):
    t = leer_archivo("libro.epub", epub_minimo)
    assert "Nota del editor" not in t and "Índice" not in t
    assert "Otro párrafo del primero." in t


def test_epub_corrupto():
    with pytest.raises(ValueError, match="No he podido leer el EPUB"):
        leer_archivo("roto.epub", b"no es un zip")


def test_epub_noteref_en_linea_no_parte_el_parrafo():
    import io
    import zipfile

    cuerpo = '<html xmlns:epub="http://www.idpf.org/2007/ops"><body><p>x<a epub:type="noteref" href="#n">1</a> y</p></body></html>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="c.opf"/></rootfiles></container>')
        z.writestr("c.opf", '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/></spine></package>')
        z.writestr("a.xhtml", cuerpo)
    assert leer_archivo("l.epub", buf.getvalue()) == "x y"


def test_epub_ediciones_poco_habituales():
    import io
    import zipfile

    # 1. Rutas con ./ y barras invertidas, href URL-encoded, media-type text/html y capítulo ausente junto a uno válido
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="./OEBPS\\mi libro.opf"/></rootfiles></container>',
        )
        z.writestr(
            "OEBPS/mi libro.opf",
            '<package xmlns="http://www.idpf.org/2007/opf">'
            '<manifest>'
            '<item id="c1" href="textos/cap%201.html" media-type="text/html"/>'
            '<item id="faltante" href="textos/no_esta.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="c2" href="textos\\cap2.xhtml" media-type="application/xhtml+xml"/>'
            '</manifest>'
            '<spine><itemref idref="c1"/><itemref idref="faltante"/><itemref idref="c2"/></spine>'
            '</package>',
        )
        z.writestr("OEBPS/textos/cap 1.html", "<html><body><p>Capítulo uno.</p></body></html>")
        z.writestr("OEBPS/textos/cap2.xhtml", "<html><body><p>Capítulo dos.</p></body></html>")
    texto = leer_archivo("raro.epub", buf.getvalue())
    assert texto == "Capítulo uno.\n\nCapítulo dos."

    # 2. EPUB sin spine explícito: lee los HTML del manifest
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf"/></rootfiles></container>',
        )
        z.writestr(
            "content.opf",
            '<package xmlns="http://www.idpf.org/2007/opf">'
            '<manifest><item id="a" href="solo.html" media-type="text/html"/></manifest>'
            '</package>',
        )
        z.writestr("solo.html", "<html><body><p>Sin espina dorsal.</p></body></html>")
    assert leer_archivo("sin_spine.epub", buf2.getvalue()) == "Sin espina dorsal."

    # 3. Si faltan TODOS los capítulos del spine, sigue lanzando ValueError
    buf3 = io.BytesIO()
    with zipfile.ZipFile(buf3, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf"/></rootfiles></container>',
        )
        z.writestr(
            "content.opf",
            '<package xmlns="http://www.idpf.org/2007/opf">'
            '<manifest><item id="a" href="perdido.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="a"/></spine>'
            '</package>',
        )
    with pytest.raises(ValueError, match="No he podido leer el EPUB"):
        leer_archivo("vacio.epub", buf3.getvalue())


# --- Capítulos ---------------------------------------------------------------

from detectame.textos import detectar_capitulos  # noqa: E402


def _cuerpo(n):
    return f"Este es el cuerpo del capítulo número {n}, con varias frases. Sigue la historia."


def test_capitulos_con_numeros_romanos():
    t = "\n\n".join(f"Capítulo {r}\n\n{_cuerpo(i)}" for i, r in enumerate(["I", "II", "III"]))
    caps = detectar_capitulos(t)
    assert [c.texto.splitlines()[0] for c in caps] == ["Capítulo I", "Capítulo II", "Capítulo III"]
    for c in caps:
        assert t[c.inicio:c.fin] == c.texto
    assert caps[0].inicio == 0 and caps[-1].fin == len(t)


def test_sin_capitulos_un_solo_tramo():
    t = "Una frase cualquiera.\n\nOtra frase más."
    assert detectar_capitulos(t) == [Tramo(0, len(t), t)]


def test_otros_encabezados_y_prologo():
    t = "Prólogo sin título.\n\nIV\n\nTexto.\n\n2.\n\nMás texto.\n\nEL REGRESO\n\nFin.\n\nCAPÍTULO 7: La huida\nY se fue."
    caps = detectar_capitulos(t)
    assert [c.texto.splitlines()[0] for c in caps] == ["Prólogo sin título.", "IV", "2.", "EL REGRESO", "CAPÍTULO 7: La huida"]


def test_no_son_encabezados():
    t = "Hola.\n\nCapítulo aparte, dijo ella.\n\nNO LO SÉ, GRITÓ ÉL MIENTRAS SE MARCHABA CORRIENDO POR LA CALLE MAYOR DEL PUEBLO.\n\nCapitulo"
    assert len(detectar_capitulos(t)) == 1


@pytest.mark.parametrize("linea", ["¡SOCORRO!", "—¡NO, NO Y NO!", "MI", "1984.", "«BASTA»", "¿QUIÉN ANDA AHÍ?", "LI", "201."])
def test_no_son_capitulos(linea):
    t = f"Primera frase del texto.\n\n{linea}\n\nY la historia sigue."
    assert len(detectar_capitulos(t)) == 1


@pytest.mark.parametrize("linea", ["Capítulo XII", "XII", "XII.", "L", "12.", "200.", "LA PARTIDA", "CAPÍTULO CCC"])
def test_siguen_siendo_capitulos(linea):
    t = f"Primera frase del texto.\n\n{linea}\n\nY la historia sigue."
    caps = detectar_capitulos(t)
    assert len(caps) == 2 and caps[1].texto.splitlines()[0] == linea
