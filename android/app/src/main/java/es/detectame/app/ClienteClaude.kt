package es.detectame.app

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

object ClienteClaude {
    private const val ENDPOINT = "https://api.anthropic.com/v1/messages"
    private const val MODELO = "claude-sonnet-4-20250514"

    suspend fun proponerReescrituras(
        claveApi: String,
        fragmento: String,
        motivo: String,
        variedadDescripcion: String,
    ): List<String> = withContext(Dispatchers.IO) {
        val system = "Eres un editor literario en $variedadDescripcion. " +
            "Te pasan un pasaje breve señalado por sonar a redacción automática y el motivo. " +
            "Propón exactamente 3 alternativas breves y naturales que respeten el sentido y la voz del autor, " +
            "sin clichés ni muletillas. Devuelve solo las 3 alternativas numeradas 1., 2. y 3., sin introducciones."
        val user = "Pasaje: «$fragmento»\nMotivo: $motivo"

        val cuerpo = JSONObject().apply {
            put("model", MODELO)
            put("max_tokens", 500)
            put("system", system)
            put(
                "messages",
                JSONArray().put(
                    JSONObject().apply {
                        put("role", "user")
                        put("content", user)
                    },
                ),
            )
        }

        val conn = (URL(ENDPOINT).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            instanceFollowRedirects = false
            connectTimeout = 20_000
            readTimeout = 40_000
            doOutput = true
            setRequestProperty("Content-Type", "application/json")
            setRequestProperty("x-api-key", claveApi.trim())
            setRequestProperty("anthropic-version", "2023-06-01")
        }
        try {
            conn.outputStream.use { it.write(cuerpo.toString().toByteArray(Charsets.UTF_8)) }

            val codigo = conn.responseCode
            val flujo = if (codigo in 200..299) conn.inputStream else conn.errorStream
            val respuesta = flujo?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (codigo !in 200..299) {
                if (codigo == 401 || codigo == 403) error("La clave de Anthropic no es válida.")
                error("Claude no ha podido responder (error $codigo).")
            }
            val json = JSONObject(respuesta)
            val bloques = json.optJSONArray("content") ?: JSONArray()
            val texto = buildString {
                for (i in 0 until bloques.length()) {
                    val b = bloques.getJSONObject(i)
                    if (b.optString("type") == "text") append(b.optString("text"))
                }
            }
            texto.lines()
                .map { it.trim().replace(Regex("""^\d+[.)]\s*"""), "").trim('«', '»', '"') }
                .filter { it.isNotEmpty() }
                .take(3)
        } finally {
            conn.disconnect()
        }
    }
}
