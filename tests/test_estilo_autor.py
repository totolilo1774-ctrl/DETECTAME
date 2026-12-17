"""Pruebas del informe local de estilo del autor (muletillas e informe de línea)."""

from detectame.estilo_autor import analizar_estilo_autor


def test_detecta_muletillas_palabras_y_expresiones():
    texto = (
        "De repente miró la ventana. En la ventana había sombra. "
        "De repente oyó pasos junto a la ventana y pensó en la sombra. "
        "De repente abrió la ventana otra vez."
    )
    res = analizar_estilo_autor(texto)
    palabras = {p["texto"]: p["veces"] for p in res["muletillas"]["palabras"]}
    expresiones = {e["texto"]: e["veces"] for e in res["muletillas"]["expresiones"]}
    assert palabras.get("ventana") == 4
    assert expresiones.get("de repente") == 3
    assert res["muletillas"]["palabras"][0]["posiciones"]


def test_detecta_adverbios_relleno_y_etiquetas_sin_falsos_positivos():
    texto = (
        "En realidad caminó lentamente hacia la puerta. "
        "—No quiero volver —dijo sonriendo.\n"
        "—Tampoco yo —respondió fríamente.\n"
        "Su mente clemente no aumente la duda, simplemente calló."
    )
    res = analizar_estilo_autor(texto)
    advs = {a["texto"] for a in res["linea"]["adverbios_mente"]["top"]}
    assert "lentamente" in advs
    assert "fríamente" in advs
    assert "simplemente" in advs
    # Falsos positivos excluidos
    assert "mente" not in advs
    assert "clemente" not in advs
    assert "aumente" not in advs

    rell = {r["texto"] for r in res["linea"]["relleno"]["top"]}
    assert "en realidad" in rell
    assert "simplemente" in rell

    etiq = {e["texto"] for e in res["linea"]["etiquetas_dialogo"]["top"]}
    assert "dijo sonriendo" in etiq
    assert "respondió fríamente" in etiq
