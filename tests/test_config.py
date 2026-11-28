import pytest

from detectame.config import SinClaveAnthropic, cargar_ajustes


def test_sin_clave_anthropic_lanza_error():
    with pytest.raises(SinClaveAnthropic, match="Falta la clave de Anthropic"):
        cargar_ajustes({"PANGRAM_API_KEY": "p"})


def test_sin_pangram_es_respaldo():
    a = cargar_ajustes({"ANTHROPIC_API_KEY": "a"})
    assert a.clave_pangram is None and a.modelo == "claude-opus-5-5" and a.palabras_bloque == 3000


def test_valores_personalizados():
    a = cargar_ajustes({"ANTHROPIC_API_KEY": "a", "PANGRAM_API_KEY": "p",
                        "DETECTAME_MODELO": "claude-sonnet-5-5", "DETECTAME_PALABRAS_BLOQUE": "1500"})
    assert (a.clave_pangram, a.modelo, a.palabras_bloque) == ("p", "claude-sonnet-5-5", 1500)


def test_clave_vacia_cuenta_como_ausente():
    assert cargar_ajustes({"ANTHROPIC_API_KEY": "a", "PANGRAM_API_KEY": "  "}).clave_pangram is None


def test_sin_argumento_lee_env_del_directorio_actual(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=desde-env\n", encoding="utf-8")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "previa")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.chdir(tmp_path)
    assert cargar_ajustes().clave_anthropic == "desde-env"
