import sqlite3

import pytest

from detectame.metricas import METRICAS, cargar_rasgos
from detectame.referencia import BaseReferencia, LibroRechazado, proponer_metadatos
from tests.conftest import FRASE_UNICA_DEL_LIBRO, epub_con_fecha, texto_de_prueba


def test_rechaza_2022_en_moderna(base, libro_txt):
    with pytest.raises(LibroRechazado, match="anterior a 2022"):
        base.alimentar(libro_txt, "X", "Y", 2022, "moderna")


def test_admite_2023_en_propia(base, libro_txt):
    assert base.alimentar(libro_txt, "Autor", "Mío", 2023, "propia").capa == "propia"


def test_capa_desconocida(base, libro_txt):
    with pytest.raises(LibroRechazado, match="Capa"):
        base.alimentar(libro_txt, "X", "Y", 1900, "otra")


def test_duplicado_no_cuenta_dos_veces(base, libro_txt, tmp_path):
    base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    copia = tmp_path / "copia.txt"
    copia.write_bytes(libro_txt.read_bytes())
    with pytest.raises(LibroRechazado, match="ya está en la base"):
        base.alimentar(copia, "Galdós", "Miau", 1888, "clasicos")


def test_no_guarda_texto(base, libro_txt):
    base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    volcado = "\n".join(sqlite3.connect(base.ruta).iterdump())
    assert FRASE_UNICA_DEL_LIBRO not in volcado


def test_percentil_y_capas(base_con_dos_capas):
    p = base_con_dos_capas.percentil("variacion_frases", 0.0)
    assert 0 <= p <= 5
    assert base_con_dos_capas.percentil("variacion_frases", 0.0, capa="propia") is None


def test_percentil_definicion(base_con_dos_capas):
    assert base_con_dos_capas.percentil("variacion_frases", 1e9) == 100.0
    assert base_con_dos_capas.percentil("longitud_media_frase", 1e9, capa="clasicos") == 100.0


def test_percentil_metrica_desconocida(base_con_dos_capas):
    with pytest.raises(ValueError):
        base_con_dos_capas.percentil("no_existe", 1.0)


def test_control_no_cuenta_como_humano(base, libro_txt):
    base.alimentar(libro_txt, "Claude", "Control", 2026, "ia_control")
    assert base.palabras() == 0 and base.palabras(("ia_control",)) > 0
    assert base.percentil("variacion_frases", 1e9) is None
    assert base.frecuencia("hoy_en_dia") is None


def test_propuesta_desde_nombre():
    p = proponer_metadatos("Benito Pérez Galdós - Miau (1888).txt", b"texto")
    assert (p.autor, p.titulo, p.anio, p.aviso) == ("Benito Pérez Galdós", "Miau", 1888, None)


def test_propuesta_nombre_tolerante_y_parcial():
    p = proponer_metadatos("Galdós-Miau(1888).txt", b"x")
    assert (p.autor, p.titulo, p.anio) == ("Galdós", "Miau", 1888)
    q = proponer_metadatos("Miau.txt", b"x")
    assert (q.autor, q.titulo, q.anio) == (None, "Miau", None)


def test_propuesta_titulo_con_guiones_no_es_autor():
    p = proponer_metadatos("No-quiero-ir-a-trabajar-v1.pdf", b"x")
    assert (p.autor, p.titulo, p.anio) == (None, "No quiero ir a trabajar v1", None)
    q = proponer_metadatos("Ana María Matute - Primera memoria (1959).epub", b"x")
    assert (q.autor, q.titulo, q.anio) == ("Ana María Matute", "Primera memoria", 1959)


def test_sin_anio_se_admite_en_cualquier_capa(base, libro_txt):
    lb = base.alimentar(libro_txt, "Autor desconocido", "Sin fecha", None, "moderna")
    assert lb.anio is None
    assert [x.anio for x in base.libros()] == [None]


def test_propuesta_formato_no_admitido():
    p = proponer_metadatos("cosa.xyz", b"x")
    assert p.aviso == "Formato no admitido: .xyz"


def test_propuesta_epub_con_fecha_de_edicion(epub_con_fecha_2015):
    p = proponer_metadatos("miau.epub", epub_con_fecha_2015)
    assert p.anio == 2015 and "edición digital" not in (p.aviso or "")
    assert (p.autor, p.titulo) == ("Benito Pérez Galdós", "Miau")
    p2 = proponer_metadatos("miau.epub", epub_con_fecha(2023))
    assert "edición digital" in p2.aviso


def test_epub_gana_al_nombre():
    p = proponer_metadatos("Otro - Cosa (1900).epub", epub_con_fecha(1888))
    assert (p.autor, p.titulo, p.anio) == ("Benito Pérez Galdós", "Miau", 1888)


def test_quitar_y_recalcular(base, libro_txt):
    l = base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    libro_txt.unlink()
    avisos = base.recalcular(todo=True)
    assert any("Miau" in a and "No encuentro el archivo" in a for a in avisos)
    assert len(base.libros()) == 1  # intacto
    base.quitar(l.id)
    assert base.libros() == []


def test_quitar_borra_filas_hijas(base, libro_txt):
    l = base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    base.quitar(l.id)
    con = sqlite3.connect(base.ruta)
    assert con.execute("select count(*) from parrafos").fetchone()[0] == 0
    assert con.execute("select count(*) from rasgos").fetchone()[0] == 0


def test_rasgos_con_ceros_y_frecuencia(base, tmp_path):
    ruta = tmp_path / "ia.txt"
    ruta.write_text(
        "Hoy en día todo cambia. " + texto_de_prueba(5, parrafos=6), encoding="utf-8"
    )
    base.alimentar(ruta, "A", "B", 1900, "clasicos")
    con = sqlite3.connect(base.ruta)
    n = con.execute("select count(*) from rasgos").fetchone()[0]
    assert n == len(cargar_rasgos())
    apar, pal = base.frecuencia("hoy_en_dia")
    assert apar >= 1 and pal == base.palabras()
    assert base.frecuencia("hoy_en_dia", capa="propia") is None
    assert base.frecuencia("muletillas_conectores")[0] >= 0


def test_meta_guarda_min_palabras(base):
    con = sqlite3.connect(base.ruta)
    assert con.execute("select valor from meta where clave='min_palabras'").fetchone()[0] == "40"


def test_alimentacion_atomica(base, libro_txt, monkeypatch):
    import detectame.referencia as r

    def falla(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(r, "buscar_rasgos", falla)
    with pytest.raises(RuntimeError):
        base.alimentar(libro_txt, "G", "M", 1888, "clasicos")
    con = sqlite3.connect(base.ruta)
    for t in ("libros", "parrafos", "rasgos"):
        assert con.execute(f"select count(*) from {t}").fetchone()[0] == 0


def test_metricas_columnas(base, libro_txt):
    base.alimentar(libro_txt, "G", "M", 1888, "clasicos")
    con = sqlite3.connect(base.ruta)
    cols = {c[1] for c in con.execute("pragma table_info(parrafos)")}
    assert set(METRICAS) <= cols


def test_percentil_cache_y_refresco(base_con_dos_capas, tmp_path):
    b = base_con_dos_capas
    p1 = b.percentil("longitud_media_frase", 10.0)
    assert b.percentil("longitud_media_frase", 10.0) == p1  # acierto de caché
    con = sqlite3.connect(b.ruta)
    esperado = con.execute(
        "select 100.0*sum(longitud_media_frase<=10.0)/count(*) from parrafos"
    ).fetchone()[0]
    assert p1 == pytest.approx(esperado)
    nuevo = tmp_path / "nuevo.txt"
    nuevo.write_text(texto_de_prueba(9, parrafos=30), encoding="utf-8")
    assert b.percentil("longitud_media_frase", 10.0, capa="propia") is None
    libro = b.alimentar(nuevo, "N", "Nuevo", 2023, "propia")
    assert b.percentil("longitud_media_frase", 10.0, capa="propia") is not None
    b.quitar(libro.id)
    assert b.percentil("longitud_media_frase", 10.0, capa="propia") is None
    assert b.percentil("longitud_media_frase", 10.0) == p1


def contar_en_tabla(base, rasgo_id):
    con = sqlite3.connect(base.ruta)
    return con.execute(
        "select coalesce(sum(apariciones), 0) from parrafos_rasgos where rasgo_id = ?", (rasgo_id,)
    ).fetchone()[0]


def test_rasgos_por_parrafo_suman_lo_del_libro(base, libro_con_rasgos):
    l = base.alimentar(libro_con_rasgos, "X", "Y", 1990, "moderna")
    X, y, libros, capas = base.filas_entrenamiento()
    total_libro = base.frecuencia("no_solo_sino", "moderna")[0]
    assert total_libro > 0
    assert total_libro == contar_en_tabla(base, "no_solo_sino")
    assert set(y) == {0} and set(libros) == {l.id} and set(capas) == {"moderna"}
    assert any(f["rasgo:no_solo_sino"] > 0 for f in X)


def test_filas_comparten_claves(base, libro_con_rasgos):
    base.alimentar(libro_con_rasgos, "X", "Y", 1990, "moderna")
    X, y, libros, capas = base.filas_entrenamiento()
    esperadas = set(METRICAS) | {f"rasgo:{r.id}" for r in cargar_rasgos()}
    assert len(X) == len(y) == len(libros) == len(capas) > 0
    assert all(set(f) == esperadas for f in X)


def test_control_etiqueta_uno_y_fuentes(base, libro_txt, otro_txt):
    base.alimentar(libro_txt, "ChatGPT", "c1", 2025, "ia_control")
    base.alimentar(otro_txt, "Gemini", "c2", 2025, "ia_control")
    assert base.fuentes_control() == {"chatgpt", "gemini"}
    assert set(base.filas_entrenamiento()[1]) == {1}


def test_migracion_de_base_antigua(base_formato_tarea7):
    b = BaseReferencia(base_formato_tarea7)
    assert "Recalcular" in " ".join(b.avisos_apertura)
    assert BaseReferencia(base_formato_tarea7).avisos_apertura == []


def test_base_nueva_sin_avisos(base):
    assert base.avisos_apertura == []


def test_quitar_borra_rasgos_por_parrafo(base, libro_con_rasgos):
    l = base.alimentar(libro_con_rasgos, "X", "Y", 1990, "moderna")
    assert contar_en_tabla(base, "no_solo_sino") > 0
    base.quitar(l.id)
    con = sqlite3.connect(base.ruta)
    assert con.execute("select count(*) from parrafos_rasgos").fetchone()[0] == 0


def test_recalcular_rellena_rasgos_por_parrafo(base, libro_con_rasgos):
    base.alimentar(libro_con_rasgos, "X", "Y", 1990, "moderna")
    antes = contar_en_tabla(base, "no_solo_sino")
    con = sqlite3.connect(base.ruta)
    con.execute("delete from parrafos_rasgos")
    con.commit()
    con.close()
    base.recalcular(todo=True)
    assert contar_en_tabla(base, "no_solo_sino") == antes


def test_alimentacion_atomica_tambien_en_rasgos_por_parrafo(base, libro_con_rasgos, monkeypatch):
    import detectame.referencia as r

    monkeypatch.setattr(r, "buscar_rasgos", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        base.alimentar(libro_con_rasgos, "G", "M", 1888, "clasicos")
    con = sqlite3.connect(base.ruta)
    assert con.execute("select count(*) from parrafos_rasgos").fetchone()[0] == 0


def test_vacuum_no_corrompe_rasgos_por_parrafo(base, libro_con_rasgos, libro_txt, otro_txt):
    base.alimentar(libro_txt, "A", "a", 1900, "clasicos")
    base.alimentar(otro_txt, "B", "b", 1900, "clasicos")
    l3 = base.alimentar(libro_con_rasgos, "C", "c", 1990, "moderna")
    base.quitar(base.libros()[0].id)
    base.quitar(base.libros()[0].id)
    antes = base.filas_entrenamiento()
    assert any(f["rasgo:no_solo_sino"] > 0 for f in antes[0])
    con = sqlite3.connect(base.ruta)
    con.execute("VACUUM")
    con.close()
    assert base.filas_entrenamiento() == antes
    assert set(antes[2]) == {l3.id}


def test_migracion_reconstruye_parrafos_con_id(base_formato_tarea7):
    con = sqlite3.connect(base_formato_tarea7)
    con.execute("INSERT INTO libros VALUES (1,'a','t',1900,'clasicos','/x',100,'h')")
    cols = ", ".join(METRICAS)
    con.execute(f"INSERT INTO parrafos (libro_id, palabras, {cols}) VALUES (1, 50, {', '.join('0.5' for _ in METRICAS)})")
    con.commit()
    con.close()
    b = BaseReferencia(base_formato_tarea7)
    assert b.avisos_apertura
    X, y, libros, capas = b.filas_entrenamiento()
    assert len(X) == 1 and libros == [1]
    from detectame.referencia import AVISO_METRICAS_ANTIGUAS  # solo queda este: se quita al recalcular
    assert BaseReferencia(base_formato_tarea7).avisos_apertura == [AVISO_METRICAS_ANTIGUAS]


def test_mediana_por_capa(base_con_dos_capas):
    m = base_con_dos_capas.mediana("longitud_media_frase")
    assert m is not None and base_con_dos_capas.percentil("longitud_media_frase", m) >= 50
    assert base_con_dos_capas.mediana("longitud_media_frase", capa="propia") is None
    with pytest.raises(ValueError):
        base_con_dos_capas.mediana("no_existe")


def test_traducida_es_capa_humana_con_regla_de_anio(base, libro_txt):
    from detectame.referencia import CAPAS_HUMANAS, CAPAS_ORIGINALES
    assert "traducida" in CAPAS_HUMANAS and "traducida" not in CAPAS_ORIGINALES
    with pytest.raises(LibroRechazado, match='Para la capa "traducida" la traducción tiene que ser anterior a 2022.'):
        base.alimentar(libro_txt, "X", "Y", 2022, "traducida")
    assert base.alimentar(libro_txt, "X", "Y", 1999, "traducida").capa == "traducida"
    assert base.palabras() == 0 and base.palabras(CAPAS_HUMANAS) > 0


@pytest.mark.parametrize("fecha", ["0101", "1399", "2999"])
def test_epub_con_fecha_imposible(fecha):
    p = proponer_metadatos("miau.epub", epub_con_fecha(fecha))
    assert p.anio is None and p.aviso == "Fecha del EPUB no válida; pon el año de la obra."


def test_recalcular_continua_ante_error_raro_y_hace_rollback_del_fallido(base, libro_txt, libro_con_rasgos, monkeypatch):
    import detectame.referencia as ref

    l1 = base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    l2 = base.alimentar(libro_con_rasgos, "X", "Segundo", 1990, "moderna")
    antes_l1 = base._con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id = ?", (l1.id,)).fetchone()[0]
    antes_l2 = contar_en_tabla(base, "no_solo_sino")
    assert antes_l1 > 0 and antes_l2 > 0

    # Vaciar parrafos_rasgos del segundo para comprobar que se recalcula aunque el primero lance error raro
    with base._con:
        base._con.execute("DELETE FROM parrafos_rasgos WHERE libro_id = ?", (l2.id,))

    leer_real = ref.leer_archivo

    def leer_con_fallo(nombre, datos):
        if nombre == libro_txt.name:
            raise PermissionError("acceso denegado al archivo")
        return leer_real(nombre, datos)

    monkeypatch.setattr(ref, "leer_archivo", leer_con_fallo)
    avisos = base.recalcular(todo=True, procesos=1)  # el parche de leer_archivo no llega a otros procesos
    assert any("Miau" in a for a in avisos)
    assert base._con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id = ?", (l1.id,)).fetchone()[0] == antes_l1
    assert contar_en_tabla(base, "no_solo_sino") == antes_l2

    # Si falla a mitad de guardar las cifras del primero, hace rollback solo del primero y recalcula el segundo
    monkeypatch.setattr(ref, "leer_archivo", leer_real)
    with base._con:
        base._con.execute("DELETE FROM parrafos_rasgos WHERE libro_id = ?", (l2.id,))

    guardar_real = base._escribir_medida

    def guardar_con_fallo(libro_id, medida):
        if libro_id == l1.id:
            raise RuntimeError("fallo inesperado en cálculo")
        return guardar_real(libro_id, medida)

    monkeypatch.setattr(base, "_escribir_medida", guardar_con_fallo)
    avisos2 = base.recalcular(todo=True)
    assert any("Miau" in a for a in avisos2)
    assert base._con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id = ?", (l1.id,)).fetchone()[0] == antes_l1
    assert contar_en_tabla(base, "no_solo_sino") == antes_l2


def test_metricas_sin_medir_no_entran_en_la_base(base, tmp_path):
    from detectame.metricas import METRICAS

    dialogo = "\n\n".join(f"—Vale {i}. —dijo Ana con calma y sin prisa ninguna, mirando la ventana del fondo." for i in range(40))
    ruta = tmp_path / "dialogo.txt"
    ruta.write_text(dialogo, encoding="utf-8")
    base.alimentar(ruta, "A", "Solo diálogo", 1990, "moderna")
    sin_medir = {m for (m,) in base._con.execute("SELECT DISTINCT metrica FROM parrafos_sin_medir")}
    assert "inicios_repetidos" in sin_medir and "longitud_media_frase" in sin_medir
    for metrica in sin_medir:
        assert base.percentil(metrica, 0.0) is None  # solo había grupos sin medir: no hay con qué comparar
    assert set(METRICAS) - sin_medir <= {"riqueza_lexica", "variacion_frases"}


def test_base_con_metricas_antiguas_avisa_hasta_recalcular(tmp_path, libro_txt):
    from detectame.referencia import AVISO_METRICAS_ANTIGUAS, BaseReferencia

    ruta = tmp_path / "b.sqlite"
    b = BaseReferencia(ruta)
    assert AVISO_METRICAS_ANTIGUAS not in b.avisos_apertura
    b.alimentar(libro_txt, "A", "T", 1990, "moderna")
    with b._con:
        b._con.execute("UPDATE libros_version SET version = '1/40'")  # medido con una versión anterior
    b._con.close()
    b = BaseReferencia(ruta)
    assert AVISO_METRICAS_ANTIGUAS in b.avisos_apertura
    assert b.recalcular() == []
    b._con.close()
    assert AVISO_METRICAS_ANTIGUAS not in BaseReferencia(ruta).avisos_apertura


def test_propuesta_slug_en_minusculas_es_titulo():
    p = proponer_metadatos("la-regenta.epub", b"x")
    assert (p.autor, p.titulo) == (None, "la regenta")


def test_recalcular_avisa_del_progreso(base, libro_txt, libro_con_rasgos):
    base.alimentar(libro_txt, "A", "Uno", 1990, "moderna")
    base.alimentar(libro_con_rasgos, "B", "Dos", 1990, "moderna")
    pasos = []
    assert base.recalcular(lambda n, total, titulo: pasos.append((n, total, titulo)), todo=True, procesos=1) == []
    assert pasos == [(0, 2, ""), (1, 2, "Uno"), (2, 2, "Dos")]


def test_fuentes_control_ignora_autor_desconocido_y_mayusculas(base, tmp_path):
    from detectame.referencia import AUTOR_DESCONOCIDO

    for i, autor in enumerate([AUTOR_DESCONOCIDO, AUTOR_DESCONOCIDO, "ChatGPT", "chatgpt ", "Gemini"]):
        ruta = tmp_path / f"ia{i}.txt"
        ruta.write_text(f"Texto de prueba número {i}. " * 60, encoding="utf-8")
        base.alimentar(ruta, autor, f"T{i}", 2025, "ia_control")
    assert base.fuentes_control() == {"chatgpt", "gemini"}


def test_cambiar_ficha(base, libro_txt):
    lb = base.alimentar(libro_txt, "Autor desconocido", "x", None, "moderna")
    nuevo = base.cambiar_ficha(lb.id, "Galdós", "Miau", 1888)
    assert (nuevo.autor, nuevo.titulo, nuevo.anio, nuevo.palabras) == ("Galdós", "Miau", 1888, lb.palabras)
    with pytest.raises(LibroRechazado, match="anterior a 2022"):
        base.cambiar_ficha(lb.id, "Galdós", "Miau", 2023)
    with pytest.raises(LibroRechazado, match="ya no está"):
        base.cambiar_ficha(999, "a", "b", None)


def test_fuentes_control_por_familia(base, tmp_path):
    for i, autor in enumerate(["Claude Opus 5.5", "Claude Haiku 5.5", "claude sonnet", "ChatGPT-4o", "ChatGPT 5", "Gemini"]):
        ruta = tmp_path / f"fam{i}.txt"
        ruta.write_text(f"Texto de familia número {i}. " * 60, encoding="utf-8")
        base.alimentar(ruta, autor, f"F{i}", 2025, "ia_control")
    assert base.fuentes_control() == {"claude", "chatgpt", "gemini"}
    assert base.nombres_control() == ["ChatGPT", "Claude", "Gemini"]


# --- Caché compartida entre análisis y consultas repetidas --------------------------------


def _consultas(base):
    """Cuenta las consultas SQL que hace esta conexión."""
    vistas = []
    base._con.set_trace_callback(vistas.append)
    return vistas


def _de_valores(sql):
    return [s for s in sql if "ORDER BY 1" in s]


def test_valores_ordenados_se_comparten_entre_conexiones(base_con_dos_capas):
    from detectame.referencia import BaseReferencia

    p = base_con_dos_capas.percentil("longitud_media_frase", 10.0)
    otra = BaseReferencia(base_con_dos_capas.ruta)
    vistas = _consultas(otra)
    assert otra.percentil("longitud_media_frase", 10.0) == p
    assert otra.mediana("longitud_media_frase") == base_con_dos_capas.mediana("longitud_media_frase")
    assert _de_valores(vistas) == []  # ya estaban leídos y ordenados por la primera
    otra.cerrar()


@pytest.mark.parametrize("cambio", ["alimentar", "quitar", "recalcular", "cambiar_ficha", "otra_conexion"])
def test_la_cache_compartida_se_invalida_al_cambiar_la_base(base_con_dos_capas, tmp_path, cambio):
    from detectame.referencia import BaseReferencia

    b = base_con_dos_capas
    antes = b.percentil("longitud_media_frase", 10.0, capa="propia")
    assert antes is None
    nuevo = tmp_path / "nuevo.txt"
    nuevo.write_text(texto_de_prueba(9, parrafos=30), encoding="utf-8")
    escritora = BaseReferencia(b.ruta)
    libro = escritora.alimentar(nuevo, "N", "Nuevo", 2023, "propia")
    if cambio == "quitar":
        escritora.percentil("longitud_media_frase", 10.0, capa="propia")  # lo deja en la caché
        escritora.quitar(libro.id)
    elif cambio == "recalcular":
        escritora.percentil("longitud_media_frase", 10.0)
        escritora.recalcular(todo=True, procesos=1)
    elif cambio == "cambiar_ficha":
        escritora.fuentes_control()
        escritora.cambiar_ficha(libro.id, "Otro", "Nuevo", 2023)
    elif cambio == "otra_conexion":
        escritora.percentil("longitud_media_frase", 10.0, capa="propia")
        con = sqlite3.connect(b.ruta)  # fuera de BaseReferencia: también se nota
        with con:
            con.execute("DELETE FROM libros WHERE id = ?", (libro.id,))
        con.close()
    escritora.cerrar()
    lectora = BaseReferencia(b.ruta)
    queda = cambio not in ("quitar", "otra_conexion")
    assert (lectora.percentil("longitud_media_frase", 10.0, capa="propia") is not None) == queda
    lectora.cerrar()


def test_palabras_y_fuentes_se_consultan_una_vez(base, libro_txt, otro_txt):
    from detectame.referencia import CAPA_CONTROL

    base.alimentar(libro_txt, "ChatGPT", "A", 2024, CAPA_CONTROL)
    vistas = _consultas(base)
    for _ in range(50):
        base.palabras((CAPA_CONTROL,))
        base.palabras()
        base.fuentes_control()
        base.frecuencia("cabe_destacar")
    assert len(vistas) <= 6
    assert base.fuentes_control() == {"chatgpt"}
    base.alimentar(otro_txt, "Gemini", "B", 2024, CAPA_CONTROL)  # cambia la base: se vuelve a consultar
    assert base.fuentes_control() == {"chatgpt", "gemini"}

def test_duplicado_a_la_vez_se_rechaza_como_duplicado(base, libro_txt, tmp_path):
    """Dos subidas simultáneas: las dos pasan la comprobación de la huella y la segunda choca con UNIQUE."""
    base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    real = base._con

    class SinVerDuplicados:
        def __getattr__(self, nombre):
            return getattr(real, nombre)

        def __enter__(self):
            return real.__enter__()

        def __exit__(self, *a):
            return real.__exit__(*a)

        def execute(self, sql, *a):
            if sql.startswith("SELECT 1 FROM libros WHERE huella"):
                return real.execute("SELECT 1 WHERE 0")
            return real.execute(sql, *a)

    base._con = SinVerDuplicados()
    copia = tmp_path / "copia.txt"
    copia.write_bytes(libro_txt.read_bytes())
    try:
        with pytest.raises(LibroRechazado, match="^Ese libro ya está en la base.$"):
            base.alimentar(copia, "Galdós", "Miau", 1888, "clasicos")
    finally:
        base._con = real
    assert len(base.libros()) == 1
