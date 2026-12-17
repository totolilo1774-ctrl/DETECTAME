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


# --- Claves en el Administrador de credenciales (keyring) -----------------------------------------

import keyring
from keyring.backend import KeyringBackend
from keyring.backends import fail

from detectame import config


class AlmacenFalso(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.datos: dict[tuple[str, str], str] = {}

    def set_password(self, servicio, usuario, clave):
        self.datos[(servicio, usuario)] = clave

    def get_password(self, servicio, usuario):
        return self.datos.get((servicio, usuario))

    def delete_password(self, servicio, usuario):
        if (servicio, usuario) not in self.datos:
            raise keyring.errors.PasswordDeleteError("no existe")
        del self.datos[(servicio, usuario)]


@pytest.fixture
def almacen(monkeypatch, tmp_path):
    """Un keyring en memoria y un %APPDATA% de usar y tirar: nada toca el almacén real del equipo."""
    previo = keyring.get_keyring()
    falso = AlmacenFalso()
    keyring.set_keyring(falso)
    monkeypatch.delenv("DETECTAME_DATOS", raising=False)
    monkeypatch.delenv("DETECTAME_CLAVES_EN_ARCHIVO", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "_avisado_sin_almacen", False)
    yield falso
    keyring.set_keyring(previo)


def test_guardar_claves_va_al_almacen_y_no_al_archivo(almacen):
    ruta = config.guardar_claves("sk-a", "pg-b")
    assert almacen.datos == {("Detectame", "ANTHROPIC_API_KEY"): "sk-a", ("Detectame", "PANGRAM_API_KEY"): "pg-b"}
    assert "sk-a" not in ruta.read_text(encoding="utf-8")
    a = cargar_ajustes()
    assert (a.clave_anthropic, a.clave_pangram) == ("sk-a", "pg-b")
    assert leer_env(ruta)["ANTHROPIC_API_KEY"] == "sk-a"


def test_borrar_con_texto_vacio_y_actualizacion_parcial(almacen):
    config.guardar_claves("sk-a", "pg-b")
    config.guardar_claves(None, "  ")
    assert list(almacen.datos) == [("Detectame", "ANTHROPIC_API_KEY")]
    config.guardar_claves("sk-nueva", None)
    assert cargar_ajustes().clave_anthropic == "sk-nueva"
    config.guardar_claves("", None)  # borrar una clave que existe y otra que ya no
    config.guardar_claves("", "")
    assert almacen.datos == {}


def test_migra_las_claves_del_archivo_la_primera_lectura(almacen):
    ruta = config.ruta_config()
    ruta.parent.mkdir(parents=True)
    ruta.write_text('ANTHROPIC_API_KEY="sk-vieja"\nPANGRAM_API_KEY="pg-vieja"\nOTRA="x"\n', encoding="utf-8")
    assert cargar_ajustes().clave_anthropic == "sk-vieja"
    assert almacen.datos[("Detectame", "PANGRAM_API_KEY")] == "pg-vieja"
    texto = ruta.read_text(encoding="utf-8")
    assert "sk-vieja" not in texto and "pg-vieja" not in texto and 'OTRA="x"' in texto
    assert cargar_ajustes().clave_anthropic == "sk-vieja"  # segunda lectura, ya desde el almacén


def test_el_entorno_manda_sobre_el_almacen(almacen, monkeypatch):
    config.guardar_claves("sk-almacen", None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-entorno")
    assert cargar_ajustes().clave_anthropic == "sk-entorno"


def test_sin_almacen_usa_config_env_y_avisa(almacen, caplog):
    keyring.set_keyring(fail.Keyring())
    with caplog.at_level("WARNING", logger="detectame.config"):
        ruta = config.guardar_claves("sk-plano", None)
        assert cargar_ajustes().clave_anthropic == "sk-plano"
    assert "sk-plano" in ruta.read_text(encoding="utf-8")
    assert sum("texto plano" in m for m in caplog.messages) == 1  # un solo aviso


def test_si_el_almacen_falla_al_guardar_cae_al_archivo(almacen, caplog):
    def romper(*_):
        raise RuntimeError("bloqueado")

    almacen.set_password = romper
    ruta = config.guardar_claves("sk-a", None)
    assert 'ANTHROPIC_API_KEY="sk-a"' in ruta.read_text(encoding="utf-8")
    assert any("No pude guardar" in m for m in caplog.messages)


def test_carpeta_de_datos_propia_o_forzado_usan_el_archivo(almacen, monkeypatch, tmp_path):
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path / "portatil"))
    config.guardar_claves("sk-portatil", None)
    assert almacen.datos == {}
    assert cargar_ajustes().clave_anthropic == "sk-portatil"
    monkeypatch.delenv("DETECTAME_DATOS")
    monkeypatch.setenv("DETECTAME_CLAVES_EN_ARCHIVO", "1")
    config.guardar_claves("sk-forzada", None)
    assert almacen.datos == {}


def test_ruta_explicita_ajena_no_toca_el_almacen(almacen, tmp_path):
    config.guardar_claves("sk-x", None, ruta=tmp_path / "otra" / "config.env")
    assert almacen.datos == {}


def test_borrar_claves_quita_almacen_y_archivo_y_conserva_lo_demas(almacen):
    config.guardar_claves("sk-a", "pg-b")
    ruta = config.ruta_config()
    ruta.write_text('PANGRAM_API_KEY="pg-resto"\nOTRA="x"\n', encoding="utf-8")
    assert config.borrar_claves_cli() == 0
    assert almacen.datos == {}
    assert ruta.read_text(encoding="utf-8").strip() == 'OTRA="x"'


def test_si_falla_guardar_la_clave_nueva_gana_a_la_vieja_del_almacen(almacen):
    config.guardar_claves("sk-vieja", None)
    original = almacen.set_password
    almacen.set_password = lambda *a: (_ for _ in ()).throw(RuntimeError("bloqueado"))
    config.guardar_claves("sk-nueva", None)  # falla: va al archivo y se intenta quitar la vieja
    almacen.set_password = original
    assert cargar_ajustes().clave_anthropic == "sk-nueva"
    assert almacen.datos[("Detectame", "ANTHROPIC_API_KEY")] == "sk-nueva"
    assert "sk-nueva" not in config.ruta_config().read_text(encoding="utf-8")


def test_migracion_prefiere_el_archivo_si_no_se_pudo_borrar_la_vieja(almacen):
    almacen.set_password("Detectame", "ANTHROPIC_API_KEY", "sk-vieja")
    ruta = config.ruta_config()
    ruta.parent.mkdir(parents=True)
    ruta.write_text('ANTHROPIC_API_KEY="sk-nueva"\n', encoding="utf-8")
    assert cargar_ajustes().clave_anthropic == "sk-nueva"
    assert almacen.datos[("Detectame", "ANTHROPIC_API_KEY")] == "sk-nueva"


def test_borrar_claves_cli_devuelve_2_sin_almacen(almacen):
    keyring.set_keyring(fail.Keyring())
    assert config.borrar_claves_cli() == 2
