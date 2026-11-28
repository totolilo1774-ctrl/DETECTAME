import random
import time

from detectame.pangram_cliente import VentanaPangram, recolocar


def ventana(inicio, fin):
    return VentanaPangram(inicio=inicio, fin=fin, puntuacion=0.9, etiqueta="AI-Generated", confianza="High")


def test_normalizacion_de_comillas_y_espacios():
    original = "Dijo «basta»  y se fue.\n\nNadie lo vio."
    devuelto = 'Dijo "basta" y se fue.\nNadie lo vio.'
    v = VentanaPangram(inicio=devuelto.index("Nadie"), fin=len(devuelto), puntuacion=0.9, etiqueta="AI-Generated", confianza="High")
    [r] = recolocar(original, devuelto, [v])
    assert original[r.inicio:r.fin] == "Nadie lo vio."


def test_identico_no_cambia():
    v = VentanaPangram(0, 4, 0.1, "Human Written", "High")
    assert recolocar("Hola", "Hola", [v]) == [v]


def test_comillas_angulares_a_rectas():
    original = "Ella dijo «no» y «sí» después."
    devuelto = 'Ella dijo "no" y "sí" después.'
    i = devuelto.index("sí")
    [r] = recolocar(original, devuelto, [ventana(i, i + 2)])
    assert original[r.inicio:r.fin] == "sí"


def test_espacios_multiples_colapsados():
    original = "Uno   dos    tres cuatro."
    devuelto = "Uno dos tres cuatro."
    i = devuelto.index("dos")
    [r] = recolocar(original, devuelto, [ventana(i, i + len("dos tres"))])
    assert original[r.inicio:r.fin] == "dos    tres"


def test_saltos_dobles_a_simple():
    original = "Primera.\n\nSegunda.\n\nTercera."
    devuelto = "Primera.\nSegunda.\nTercera."
    i = devuelto.index("Segunda")
    [r] = recolocar(original, devuelto, [ventana(i, i + len("Segunda."))])
    assert original[r.inicio:r.fin] == "Segunda."


def test_ventana_que_abarca_region_normalizada():
    original = "Antes «una  frase\n\nlarga» después."
    devuelto = 'Antes "una frase\nlarga" después.'
    a = devuelto.index("una")
    b = devuelto.index("larga") + len("larga")
    [r] = recolocar(original, devuelto, [ventana(a, b)])
    assert original[r.inicio:r.fin] == "una  frase\n\nlarga"


def test_comillas_dentro_de_la_ventana_se_incluyen():
    original = "Hola «mundo» fin."
    devuelto = 'Hola "mundo" fin.'
    [r] = recolocar(original, devuelto, [ventana(5, 12)])
    assert original[r.inicio:r.fin] == "«mundo»"


def test_extremo_en_region_no_coincidente_no_toma_vecinos():
    original = "Hola querido amigo fin."
    devuelto = "Hola QQQQQQ amigo fin."
    # el inicio cae en texto cambiado: pasa al siguiente carácter coincidente
    i = devuelto.index("QQ") + 2
    [r] = recolocar(original, devuelto, [ventana(i, devuelto.index("fin"))])
    assert original[r.inicio:r.fin] == "amigo"
    # el final cae en texto cambiado: retrocede al último carácter coincidente
    [r] = recolocar(original, devuelto, [ventana(0, i)])
    assert original[r.inicio:r.fin] == "Hola"


def test_ventana_al_final():
    original = "Texto  largo\n\nfinal."
    devuelto = "Texto largo\nfinal."
    [r] = recolocar(original, devuelto, [ventana(devuelto.index("final"), len(devuelto))])
    assert r.fin == len(original) and original[r.inicio:r.fin] == "final."


def test_lista_vacia():
    assert recolocar("a  b", "a b", []) == []


def test_no_muta_y_conserva_orden_y_campos():
    original = "Uno  dos tres"
    devuelto = "Uno dos tres"
    entrada = [ventana(0, 3), ventana(4, 7)]
    salida = recolocar(original, devuelto, entrada)
    assert (entrada[0].inicio, entrada[1].inicio) == (0, 4)
    assert [original[v.inicio:v.fin] for v in salida] == ["Uno", "dos"]
    assert salida[0].puntuacion == 0.9 and salida[0].etiqueta == "AI-Generated"


def _bloque(semilla):
    azar = random.Random(semilla)
    palabras = ["casa", "«hola»", "perro", "y", "luz", "tiempo", "noche", "lluvia", "sombra"]
    return " ".join(azar.choice(palabras) for _ in range(3500)), azar


def _ventanas(texto):
    return [ventana(i, i + 200) for i in range(0, len(texto) - 200, 2000)]


def test_rendimiento_normalizacion_conocida():
    original, _ = _bloque(1)
    original = original.replace("lluvia", "lluvia\n\n", 60).replace("casa ", "casa    ", 60)
    devuelto = original.replace("«", '"').replace("»", '"').replace("    ", " ").replace("\n\n", "\n")
    assert len(original) > 15000
    t = time.perf_counter()
    salida = recolocar(original, devuelto, _ventanas(devuelto))
    assert time.perf_counter() - t < 1
    assert all(0 <= v.inicio <= v.fin <= len(original) for v in salida)


def test_rendimiento_diferencias_arbitrarias():
    original, azar = _bloque(2)
    devuelto = list(original.replace("«", '"').replace("»", '"'))
    for _ in range(400):  # ~2 % de caracteres alterados
        devuelto[azar.randrange(len(devuelto))] = azar.choice("xyz")
    devuelto = "".join(devuelto)
    vs = _ventanas(devuelto)
    t = time.perf_counter()
    salida = recolocar(original, devuelto, vs)
    assert time.perf_counter() - t < 1
    assert len(salida) == len(vs)
    assert all(0 <= v.inicio <= v.fin <= len(original) for v in salida)
    # el tramo de cada ventana en el original cae donde debe (mismo texto salvo las alteraciones)
    for v, w in zip(vs, salida):
        assert abs(w.inicio - v.inicio) < 100


def _frases(n, salto=" "):
    return [f"Frase {i} que la gente de los pueblos vio en la casa de los otros." for i in range(n)]


def _comprobar(original, devuelto, objetivos):
    vs = []
    for o in objetivos:
        i = devuelto.index(o)
        vs.append(ventana(i, i + len(o)))
    for o, w in zip(objetivos, recolocar(original, devuelto, vs)):
        assert original[w.inicio:w.fin] == o


def test_frases_borradas_en_prosa_repetitiva():
    f = _frases(200)
    original = " ".join(f)
    devuelto = " ".join(f[:50] + f[52:])
    _comprobar(original, devuelto, ["Frase 40 que la gente", "Frase 100 que la gente de los pueblos", f[199]])


def test_frase_insertada():
    f = _frases(200)
    original = " ".join(f[:80] + ["Una frase intrusa totalmente distinta."] + f[80:])
    devuelto = " ".join(f)
    _comprobar(original, devuelto, ["Frase 79 que la gente", "Frase 80 que la gente", "Frase 150 que la gente"])


def test_insercion_de_400_caracteres():
    f = _frases(200)
    original = " ".join(f)
    devuelto = " ".join(f[:60]) + " " + "x" * 400 + " " + " ".join(f[60:])
    _comprobar(original, devuelto, ["Frase 59 que la gente", "Frase 61 que la gente", "Frase 190 que la gente"])


def test_normalizaciones_mixtas_y_palabra_cambiada():
    original = "Ella dijo «vamos»  ya.\n\nÉl contestó «quizá»  tarde.\n\nLuego calló del todo."
    devuelto = 'Ella dijo "vamos" ya.\nÉl contestó "tal vez" tarde.\nLuego calló del todo.'
    _comprobar(original, devuelto, ["Luego calló del todo.", "Ella dijo"])


def test_ventana_tras_divergencia_de_500_caracteres():
    f = _frases(200)
    original = " ".join(f[:40]) + " " + "q" * 500 + " " + " ".join(f[40:])
    devuelto = " ".join(f[:40]) + " " + "z" * 500 + " " + " ".join(f[40:])
    _comprobar(original, devuelto, ["Frase 41 que la gente", "Frase 120 que la gente"])


def test_rendimiento_sustituciones_insercion_y_borrado():
    original, azar = _bloque(3)
    d = list(original.replace("«", '"').replace("»", '"'))
    for _ in range(400):
        d[azar.randrange(len(d))] = azar.choice("xyz")
    d = "".join(d)
    d = d[:9000] + "Un añadido muy largo " * 20 + d[9000:]
    d = d[:15000] + d[15030:]
    vs = _ventanas(d)
    t = time.perf_counter()
    salida = recolocar(original, d, vs)
    assert time.perf_counter() - t < 1
    assert all(0 <= v.inicio <= v.fin <= len(original) for v in salida)
