"""Prueba las claves de APIs gratuitas guardadas en Windows. No imprime las claves."""
import json
import os
import sys
import urllib.error
import urllib.request

try:
    import winreg
except ImportError:
    winreg = None

PROVEEDORES = [
    {
        "nombre": "Google Gemini",
        "var": "GEMINI_API_KEY",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "preferidos": ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.0-flash"],
        "filtro": lambda m: "flash" in m and "image" not in m and "tts" not in m,
    },
    {
        "nombre": "OpenRouter",
        "var": "OPENROUTER_API_KEY",
        "base": "https://openrouter.ai/api/v1",
        "preferidos": ["google/gemma-4-26b-a4b-it:free", "nvidia/nemotron-3.5-lightning:free"],
        "filtro": lambda m: m.endswith(":free"),
    },
    {
        "nombre": "Hugging Face",
        "var": "HF_TOKEN",
        "base": "https://router.huggingface.co/v1",
        "preferidos": ["openai/gpt-oss-20b", "meta-llama/Llama-3.1-8B-Instruct"],
        "filtro": lambda m: True,
    },
]


def leer_clave(var):
    v = os.environ.get(var)
    if v:
        return v.strip()
    if winreg:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return str(winreg.QueryValueEx(k, var)[0]).strip()
        except OSError:
            pass
    return None


def peticion(url, clave, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, method="POST" if datos else "GET")
    req.add_header("Authorization", f"Bearer {clave}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "probar-claves/1.0")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        texto = e.read().decode(errors="replace")[:300]
        return e.code, texto
    except Exception as e:  # red, timeout...
        return None, str(e)[:300]


def probar(p):
    clave = leer_clave(p["var"])
    if not clave:
        return "SIN CLAVE", f"{p['var']} no está definida"
    estado, datos = peticion(p["base"] + "/models", clave)
    if estado != 200:
        return "FALLA", f"/models -> {estado}: {datos}"
    ids = [m.get("id", "").removeprefix("models/") for m in datos.get("data", [])]
    candidatos = [m for m in p["preferidos"] if m in ids] + [m for m in ids if p["filtro"](m)][:3]
    if not candidatos:
        candidatos = p["preferidos"]
    ultimo = ""
    for modelo in dict.fromkeys(candidatos):
        estado, r = peticion(p["base"] + "/chat/completions", clave, {
            "model": modelo,
            "messages": [{"role": "user", "content": "Saluda en una frase corta en español."}],
            "max_tokens": 60,
        })
        if estado == 200:
            texto = (r["choices"][0]["message"].get("content") or "").strip()
            return "OK", f"{len(ids)} modelos visibles; {modelo} respondió: {texto!r}"
        ultimo = f"{modelo} -> {estado}: {r}"
    return "FALLA", f"la clave vale ({len(ids)} modelos) pero el chat falló: {ultimo}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for p in PROVEEDORES:
        estado, detalle = probar(p)
        print(f"[{estado}] {p['nombre']}: {detalle}")
