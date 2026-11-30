import os

import pytest

from detectame.config import SinClaveAnthropic, cargar_ajustes, guardar_claves, leer_env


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
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path / "datos"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "previa")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.chdir(tmp_path)
    assert cargar_ajustes().clave_anthropic == "desde-env"
    assert "ANTHROPIC_API_KEY" not in os.environ


def test_config_env_de_la_carpeta_de_datos(monkeypatch, tmp_path):
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    guardar_claves("a-clave", None)
    assert cargar_ajustes().clave_anthropic == "a-clave"


def test_prioridad_entorno_sobre_env_sobre_config_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path / "datos"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    guardar_claves("desde-config", "pg-config")
    assert cargar_ajustes().clave_anthropic == "desde-config"
    assert cargar_ajustes().clave_pangram == "pg-config"

    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=desde-dot-env\n", encoding="utf-8")
    a = cargar_ajustes()
    assert a.clave_anthropic == "desde-dot-env"
    assert a.clave_pangram == "pg-config"

    monkeypatch.setenv("ANTHROPIC_API_KEY", "desde-os-environ")
    assert cargar_ajustes().clave_anthropic == "desde-os-environ"


def test_guardar_claves_actualizacion_parcial_borrado_y_saneamiento(tmp_path):
    ruta = tmp_path / "sub" / "config.env"
    guardar_claves("sk-primera\nINYECCION=1\r", "pg-uno", ruta=ruta)
    contenido = ruta.read_text(encoding="utf-8")
    assert "INYECCION=1\n" not in contenido
    assert "\r" not in contenido

    # Actualización parcial: tocar solo pangram conserva anthropic y respeta escapes ida y vuelta
    guardar_claves(None, 'pg-"dos"\\x', ruta=ruta)
    assert leer_env(ruta)["PANGRAM_API_KEY"] == 'pg-"dos"\\x'
    guardar_claves("sk-limpia", None, ruta=ruta)
    assert leer_env(ruta) == {"ANTHROPIC_API_KEY": "sk-limpia", "PANGRAM_API_KEY": 'pg-"dos"\\x'}

    # Borrado con cadena vacía o espacios
    guardar_claves("   ", None, ruta=ruta)
    texto = ruta.read_text(encoding="utf-8")
    assert "ANTHROPIC_API_KEY" not in texto
    assert "PANGRAM_API_KEY" in texto

    guardar_claves(None, "", ruta=ruta)
    assert ruta.read_text(encoding="utf-8") == ""


def test_programa_instalado_no_lee_el_env_de_la_carpeta_actual(tmp_path, monkeypatch):
    """En el .exe, un .env en la carpeta desde la que se lanza podría redirigir la carpeta de datos o las claves."""
    import sys

    from detectame import web

    (tmp_path / ".env").write_text(
        "ANTHROPIC_API_KEY=del-atacante\nDETECTAME_DATOS=./x\n", encoding="utf-8"
    )
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path / "datos"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    with pytest.raises(SinClaveAnthropic):
        cargar_ajustes()
    assert web._claves_externas(None) == {}
    monkeypatch.setattr(sys, "frozen", False)
    assert cargar_ajustes().clave_anthropic == "del-atacante"  # en desarrollo sí se lee
