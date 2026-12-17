from unittest.mock import Mock

import pytest
import requests
from pangram import PangramRequestError

from detectame.pangram_cliente import PangramNoDisponible, analizar_con_pangram, evaluar_umbral
from scripts import prueba_espanol
from scripts.prueba_espanol import elegir_bloques, formatear_tabla

RESPUESTA_EJEMPLO = {
    "stage": "done", "text": "Hola mundo. Esto es una prueba.", "version": "3", "headline": "AI",
    "prediction": "Esto parece IA", "prediction_short": "AI",
    "fraction_ai": 0.8, "fraction_ai_assisted": 0.1, "fraction_human": 0.1,
    "num_ai_segments": 1, "num_ai_assisted_segments": 0, "num_human_segments": 1,
    "windows": [
        {"text": "Hola mundo.", "label": "AI", "ai_assistance_score": 0.9, "confidence": "High",
         "start_index": 0, "end_index": 11, "word_count": 2, "token_length": 3},
        {"text": "Esto es una prueba.", "label": "Human", "ai_assistance_score": 0.1, "confidence": "Medium",
         "start_index": 12, "end_index": 31, "word_count": 4, "token_length": 5},
    ],
}


def test_umbral_pasa():
    ok, _ = evaluar_umbral(humanos=[0.05, 0.30], ia=[0.9, 0.8, 0.75, 0.71, 0.2])
    assert ok


def test_umbral_falla_por_falso_positivo():
    ok, motivo = evaluar_umbral(humanos=[0.05, 0.31], ia=[0.9] * 5)
    assert not ok and "0,31" in motivo


def test_umbral_falla_por_baja_deteccion():
    ok, motivo = evaluar_umbral(humanos=[0.05], ia=[0.9, 0.8, 0.2, 0.1, 0.1])
    assert not ok and "40 %" in motivo


def test_umbral_listas_vacias():
    assert evaluar_umbral([], [0.9])[0] is False
    assert evaluar_umbral([0.1], [])[0] is False


@pytest.mark.parametrize("error", [PangramRequestError("sin saldo"), ValueError("sin saldo"),
                                   TimeoutError("sin saldo"), requests.ConnectionError("sin saldo")])
def test_error_del_sdk_se_convierte(error):
    cliente = Mock(predict=Mock(side_effect=error))
    with pytest.raises(PangramNoDisponible, match="^Pangram no está disponible") as e:
        analizar_con_pangram("hola " * 100, cliente)
    assert "sin saldo" not in str(e.value)  # el texto en bruto del SDK va al registro, no a la página


@pytest.mark.parametrize("error, esperado", [
    (ValueError("Error returned by API: [402] {}"), "no tiene saldo"),
    (PangramRequestError("x", status_code=429), "límite de uso"),
    (requests.ConnectionError("x"), "no hay conexión"),
    (ValueError("Error returned by API: [500] boom"), "error 500"),
])
def test_motivos_de_pangram_en_espanol(error, esperado):
    cliente = Mock(predict=Mock(side_effect=error))
    with pytest.raises(PangramNoDisponible, match=esperado):
        analizar_con_pangram("hola " * 100, cliente)


def test_respuesta_se_mapea():
    cliente = Mock(predict=Mock(return_value=RESPUESTA_EJEMPLO))
    r = analizar_con_pangram(RESPUESTA_EJEMPLO["text"], cliente)
    cliente.predict.assert_called_once_with(RESPUESTA_EJEMPLO["text"], model="default")
    assert r.fraccion_ia == 0.8 and r.fraccion_humana == 0.1 and r.prediccion == "AI"
    assert r.texto_devuelto == RESPUESTA_EJEMPLO["text"]
    assert len(r.ventanas) == 2
    v = r.ventanas[0]
    assert (v.inicio, v.fin, v.puntuacion, v.etiqueta, v.confianza) == (0, 11, 0.9, "AI", "High")


def test_elegir_bloques_repartidos():
    bloques = list(range(100))
    elegidos = elegir_bloques(bloques, 10)
    assert len(elegidos) == 10 and elegidos[0] < 10 and elegidos[-1] >= 90
    assert elegidos == sorted(set(elegidos))


def test_elegir_bloques_pocos():
    assert elegir_bloques([1, 2, 3], 10) == [1, 2, 3]
    assert elegir_bloques([], 10) == []


def test_formatear_tabla():
    tabla = formatear_tabla([("humano_01", 800, 0.05), ("claude_01", 1234, 0.9)])
    assert "humano_01" in tabla and "0,05" in tabla and "0,90" in tabla and "1234" in tabla


def _texto(n_palabras, semilla):
    return "\n\n".join(" ".join(f"palabra{semilla}x{i}" for i in range(j, j + 50)) + "." for j in range(0, n_palabras, 50))


def test_main_simular_extremo_a_extremo(tmp_path, monkeypatch, capsys):
    libro = tmp_path / "libro.txt"
    libro.write_text(_texto(4000, "a"), encoding="utf-8")
    corpus = tmp_path / "ia"
    corpus.mkdir()
    for nombre in ("claude_01", "chatgpt_01"):
        (corpus / f"{nombre}.txt").write_text(_texto(800, nombre), encoding="utf-8")
    codigo = prueba_espanol.main(["--simular", "--pdf", str(libro), "--bloques", "3", "--corpus-ia", str(corpus)])
    salida = capsys.readouterr().out
    assert codigo == 0 and "PASA" in salida and "claude_01" in salida


def test_main_simular_sin_textos_ia_falla(tmp_path, capsys):
    libro = tmp_path / "libro.txt"
    libro.write_text(_texto(2000, "a"), encoding="utf-8")
    vacio = tmp_path / "ia"
    vacio.mkdir()
    codigo = prueba_espanol.main(["--simular", "--pdf", str(libro), "--bloques", "2", "--corpus-ia", str(vacio)])
    assert codigo == 1 and "NO PASA" in capsys.readouterr().out


def test_generar_textos_ia_con_cliente_falso(tmp_path, monkeypatch, capsys):
    from scripts import generar_textos_ia

    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    bloque = Mock(type="text", text="Un relato.")
    cliente = Mock()
    cliente.beta.messages.create.side_effect = [
        Mock(stop_reason="end_turn", content=[bloque]), Mock(stop_reason="refusal", content=[])]
    generar_textos_ia.main(["--cantidad", "2", "--destino", str(tmp_path)], client=cliente)
    assert (tmp_path / "claude_01.txt").read_text() == "Un relato."
    assert not (tmp_path / "claude_02.txt").exists()
    kw = cliente.beta.messages.create.call_args.kwargs
    assert kw["fallbacks"] == "default" and "thinking" not in kw
    assert "3 fuentes" in capsys.readouterr().out


def test_analizar_recoloca_ventanas_sobre_el_original():
    original = "Dijo «basta»  y se fue."
    devuelto = 'Dijo "basta" y se fue.'
    respuesta = dict(RESPUESTA_EJEMPLO, text=devuelto, windows=[
        {"text": "y se fue.", "label": "AI", "ai_assistance_score": 0.9, "confidence": "High",
         "start_index": devuelto.index("y se"), "end_index": len(devuelto), "word_count": 3, "token_length": 3}])
    r = analizar_con_pangram(original, Mock(predict=Mock(return_value=respuesta)))
    v = r.ventanas[0]
    assert original[v.inicio:v.fin] == "y se fue."
