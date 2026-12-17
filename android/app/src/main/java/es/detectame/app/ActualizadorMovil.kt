package es.detectame.app

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL

data class EstadoActualizacion(
    val hayNueva: Boolean,
    val versionActual: String,
    val versionRemota: String,
    val urlDescarga: String,
    val mensaje: String,
)

object ActualizadorMovil {
    private const val API_RELEASES = "https://api.github.com/repos/totolilo1774-ctrl/DETECTAME/releases/latest"
    private const val URL_RELEASES_SEGURO = "https://github.com/totolilo1774-ctrl/DETECTAME/releases"
    private val HOSTS_PERMITIDOS = setOf(
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    )
    private val NOMBRE_APK_RE = Regex("""^detectame-[0-9.]+\.apk$""", RegexOption.IGNORE_CASE)
    private const val MAX_BYTES_JSON = 256 * 1024

    internal fun esUrlDescargaSegura(url: String): Boolean = runCatching {
        val uri = URI(url)
        uri.scheme.equals("https", ignoreCase = true) &&
            uri.host?.lowercase() in HOSTS_PERMITIDOS
    }.getOrElse { false }

    suspend fun buscarActualizacion(): EstadoActualizacion = withContext(Dispatchers.IO) {
        val conn = (URL(API_RELEASES).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            instanceFollowRedirects = false
            connectTimeout = 10_000
            readTimeout = 12_000
            setRequestProperty("Accept", "application/vnd.github+json")
            setRequestProperty("User-Agent", "Detectame-Android/${MotorDetectame.VERSION_ACTUAL}")
        }
        try {
            val codigo = conn.responseCode
            if (codigo == 404) {
                return@withContext EstadoActualizacion(
                    hayNueva = false,
                    versionActual = MotorDetectame.VERSION_ACTUAL,
                    versionRemota = MotorDetectame.VERSION_ACTUAL,
                    urlDescarga = URL_RELEASES_SEGURO,
                    mensaje = "Tienes la última versión (${MotorDetectame.VERSION_ACTUAL}). Todavía no hay ninguna versión publicada en GitHub Releases.",
                )
            }
            val flujo = if (codigo in 200..299) conn.inputStream else conn.errorStream
            val cuerpo = flujo?.use { ins ->
                val buf = ByteArray(MAX_BYTES_JSON)
                var total = 0
                while (total < buf.size) {
                    val n = ins.read(buf, total, buf.size - total)
                    if (n <= 0) break
                    total += n
                }
                String(buf, 0, total, Charsets.UTF_8)
            }.orEmpty()
            if (codigo !in 200..299) {
                error("No se ha podido comprobar GitHub (código $codigo).")
            }
            val json = JSONObject(cuerpo)
            val tag = json.optString("tag_name", "").trimStart('v', 'V').trim()
            val htmlCandidata = json.optString("html_url", URL_RELEASES_SEGURO)
            var apkUrl = if (esUrlDescargaSegura(htmlCandidata)) htmlCandidata else URL_RELEASES_SEGURO
            val assets = json.optJSONArray("assets")
            if (assets != null) {
                for (i in 0 until assets.length()) {
                    val a = assets.getJSONObject(i)
                    val nombre = a.optString("name", "")
                    val urlAsset = a.optString("browser_download_url", "")
                    if (NOMBRE_APK_RE.matches(nombre) && esUrlDescargaSegura(urlAsset)) {
                        apkUrl = urlAsset
                        break
                    }
                }
            }
            val hayNueva = tag.isNotEmpty() && compararVersiones(tag, MotorDetectame.VERSION_ACTUAL) > 0
            val mensaje = if (hayNueva) {
                "Hay una versión nueva disponible: Detectame $tag (tienes la ${MotorDetectame.VERSION_ACTUAL})."
            } else {
                "Tienes la última versión disponible (${MotorDetectame.VERSION_ACTUAL})."
            }
            EstadoActualizacion(
                hayNueva = hayNueva,
                versionActual = MotorDetectame.VERSION_ACTUAL,
                versionRemota = tag.ifEmpty { MotorDetectame.VERSION_ACTUAL },
                urlDescarga = apkUrl,
                mensaje = mensaje,
            )
        } finally {
            conn.disconnect()
        }
    }

    internal fun compararVersiones(a: String, b: String): Int {
        val pa = a.split(".").map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
        val pb = b.split(".").map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
        val maxLen = maxOf(pa.size, pb.size)
        for (i in 0 until maxLen) {
            val va = pa.getOrElse(i) { 0 }
            val vb = pb.getOrElse(i) { 0 }
            if (va != vb) return va.compareTo(vb)
        }
        return 0
    }
}
