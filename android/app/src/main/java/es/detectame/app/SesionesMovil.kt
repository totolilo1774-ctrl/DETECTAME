package es.detectame.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

data class SesionMovil(
    val id: String,
    val titulo: String,
    val modo: String,
    val fecha: String,
    val palabras: Int,
    val porcentajeTexto: String,
    val marcasN: Int,
    val texto: String,
)

/**
 * Historial local de sesiones recientes en Android (`filesDir/sesiones_detectame.json`).
 * Guarda hasta 12 sesiones con su texto para poder retomar un manuscrito sin perder el trabajo.
 */
object SesionesMovil {
    private const val ARCHIVO = "sesiones_detectame.json"
    private const val MAX_SESIONES = 12
    private const val MAX_TEXTO = 250_000 // ~40 000 palabras por sesión guardada

    private fun fichero(context: Context): File = File(context.filesDir, ARCHIVO)

    fun listar(context: Context, modo: String? = null): List<SesionMovil> {
        val f = fichero(context)
        if (!f.isFile) return emptyList()
        return runCatching {
            val arr = JSONArray(f.readText(Charsets.UTF_8))
            buildList {
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val m = o.optString("modo", "corrector")
                    if (modo != null && m != modo) continue
                    add(
                        SesionMovil(
                            id = o.optString("id"),
                            titulo = o.optString("titulo", "Manuscrito"),
                            modo = m,
                            fecha = o.optString("fecha", ""),
                            palabras = o.optInt("palabras", 0),
                            porcentajeTexto = o.optString("porcentajeTexto", "—"),
                            marcasN = o.optInt("marcasN", 0),
                            texto = o.optString("texto", ""),
                        ),
                    )
                }
            }
        }.getOrDefault(emptyList())
    }

    fun guardar(context: Context, modo: String, titulo: String, res: ResultadoAnalisis): List<SesionMovil> {
        val actuales = listar(context).toMutableList()
        val tituloLimpio = titulo.trim().ifEmpty {
            res.texto.trim().replace(Regex("\\s+"), " ").take(48).ifEmpty { "Manuscrito" }
        }
        val fecha = SimpleDateFormat("dd/MM HH:mm", Locale.forLanguageTag("es-ES")).format(Date())
        val nueva = SesionMovil(
            id = UUID.randomUUID().toString().replace("-", "").take(12),
            titulo = tituloLimpio,
            modo = modo,
            fecha = fecha,
            palabras = res.palabras,
            porcentajeTexto = "${res.porcentajeIa} %",
            marcasN = res.marcas.size,
            texto = res.texto.take(MAX_TEXTO),
        )
        // Evitar duplicados exactos consecutivos del mismo título y modo
        actuales.removeAll { it.modo == modo && it.titulo == tituloLimpio && it.palabras == res.palabras }
        actuales.add(0, nueva)
        val recortadas = actuales.take(MAX_SESIONES)
        escribir(context, recortadas)
        return recortadas.filter { it.modo == modo }
    }

    fun borrar(context: Context, id: String, modo: String): List<SesionMovil> {
        val restantes = listar(context).filterNot { it.id == id }
        escribir(context, restantes)
        return restantes.filter { it.modo == modo }
    }

    private fun escribir(context: Context, lista: List<SesionMovil>) {
        runCatching {
            val arr = JSONArray()
            for (s in lista) {
                arr.put(
                    JSONObject().apply {
                        put("id", s.id)
                        put("titulo", s.titulo)
                        put("modo", s.modo)
                        put("fecha", s.fecha)
                        put("palabras", s.palabras)
                        put("porcentajeTexto", s.porcentajeTexto)
                        put("marcasN", s.marcasN)
                        put("texto", s.texto)
                    },
                )
            }
            val tmp = File(context.filesDir, "$ARCHIVO.tmp")
            tmp.writeText(arr.toString(), Charsets.UTF_8)
            tmp.renameTo(fichero(context))
        }
    }
}
