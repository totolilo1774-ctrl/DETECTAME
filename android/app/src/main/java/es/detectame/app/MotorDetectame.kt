package es.detectame.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.text.NumberFormat
import java.util.Locale
import java.util.regex.Pattern
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

data class RasgoDef(
    val id: String,
    val nombre: String,
    val descripcion: String,
    val patrones: List<Regex>,
    val tasaBasePorMil: Double,
)

data class PercentilesMetrica(val p5: Double, val p50: Double, val p95: Double)

data class LibroPropio(
    val id: String,
    val titulo: String,
    val palabras: Int,
)

data class BaseMovil(
    val palabrasBase: Int,
    val obrasBase: Int,
    val rasgos: List<RasgoDef>,
    val metricas: Map<String, PercentilesMetrica>,
)

data class MarcaTexto(
    val inicio: Int,
    val fin: Int,
    val cita: String,
    val rasgoId: String,
    val rasgoNombre: String,
    val explicacion: String,
    val intensidad: Int, // 1 leve, 2 clara, 3 intensa
)

data class ResultadoAnalisis(
    val texto: String,
    val titulo: String,
    val palabras: Int,
    val porcentajeIa: Int,
    val margenError: Int,
    val etiqueta: String,
    val nivel: String, // "bajo", "medio", "alto"
    val zonaGris: Boolean,
    val avisoLongitud: String?,
    val huella: String,
    val marcas: List<MarcaTexto>,
    val resumenCifras: List<String>,
    val obrasBase: Int,
    val palabrasBase: Int,
)

data class ItemLote(
    val nombre: String,
    val resultado: ResultadoAnalisis,
    val duplicadoDe: String? = null,
)

object MotorDetectame {
    const val VERSION_ACTUAL = "3.3.4"
    private val LOCALE_ES = Locale.forLanguageTag("es-ES")
    private val PALABRA_RE = Regex("""[\p{L}\p{N}]+""")
    private val FRASE_SPLIT = Regex("""(?<=[.!?…])\s+""")
    private val PARRAFO_RE = Regex("""[^\n]+""")

    private fun compilarPatronUnicode(patron: String): Regex? = runCatching {
        Pattern.compile(
            patron,
            Pattern.CASE_INSENSITIVE or Pattern.MULTILINE or Pattern.UNICODE_CHARACTER_CLASS,
        ).toRegex()
    }.getOrNull()

    fun formatearNumero(n: Int): String = NumberFormat.getIntegerInstance(LOCALE_ES).format(n)

    fun formatearDecimal(v: Double, decimales: Int = 1): String =
        String.format(LOCALE_ES, "%.${decimales}f", v)

    fun calcularHuella(texto: String): String {
        val norm = texto.lowercase(LOCALE_ES).replace(Regex("""\s+"""), " ").trim()
        val digest = MessageDigest.getInstance("SHA-256").digest(norm.toByteArray(Charsets.UTF_8))
        return digest.take(8).joinToString("") { "%02x".format(it) }
    }

    fun cargarBase(context: Context): BaseMovil = runCatching {
        val raw = context.assets.open("detectame_datos.json").bufferedReader().use { it.readText() }
        val json = JSONObject(raw)
        val rasgosArr = json.getJSONArray("rasgos")
        val rasgos = buildList {
            for (i in 0 until rasgosArr.length()) {
                val r = rasgosArr.getJSONObject(i)
                val pArr = r.getJSONArray("patrones")
                val patrones = buildList {
                    for (j in 0 until pArr.length()) {
                        val patron = pArr.getString(j)
                        compilarPatronUnicode(patron)?.let { add(it) }
                    }
                }
                add(
                    RasgoDef(
                        id = r.getString("id"),
                        nombre = r.getString("nombre"),
                        descripcion = r.getString("descripcion"),
                        patrones = patrones,
                        tasaBasePorMil = r.optDouble("tasa_por_mil", 0.0),
                    ),
                )
            }
        }
        val metObj = json.optJSONObject("metricas") ?: JSONObject()
        val metricas = buildMap {
            for (k in metObj.keys()) {
                val m = metObj.getJSONObject(k)
                put(k, PercentilesMetrica(m.optDouble("p5"), m.optDouble("p50"), m.optDouble("p95")))
            }
        }
        BaseMovil(
            palabrasBase = json.optInt("palabras_base", 0),
            obrasBase = json.optInt("obras_base", 0),
            rasgos = rasgos,
            metricas = metricas,
        )
    }.getOrElse {
        BaseMovil(palabrasBase = 0, obrasBase = 0, rasgos = emptyList(), metricas = emptyMap())
    }

    fun cargarLibrosPropios(context: Context): List<LibroPropio> = runCatching {
        val prefs = context.getSharedPreferences("detectame_prefs", Context.MODE_PRIVATE)
        val raw = prefs.getString("libros_propios", "[]") ?: "[]"
        val arr = JSONArray(raw)
        buildList {
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                add(LibroPropio(o.getString("id"), o.getString("titulo"), o.getInt("palabras")))
            }
        }
    }.getOrElse { emptyList() }

    fun guardarLibrosPropios(context: Context, libros: List<LibroPropio>) {
        val arr = JSONArray()
        libros.forEach {
            arr.put(
                JSONObject().apply {
                    put("id", it.id)
                    put("titulo", it.titulo)
                    put("palabras", it.palabras)
                },
            )
        }
        context.getSharedPreferences("detectame_prefs", Context.MODE_PRIVATE)
            .edit().putString("libros_propios", arr.toString()).apply()
    }

    fun contarPalabras(texto: String): Int = PALABRA_RE.findAll(texto).count()

    fun margenErrorPorPalabras(palabras: Int): Int = when {
        palabras < 100 -> 20
        palabras < 300 -> 14
        palabras < 800 -> 10
        palabras < 2000 -> 7
        else -> 5
    }

    fun analizar(
        textoOriginal: String,
        base: BaseMovil,
        titulo: String = "",
        librosPropios: List<LibroPropio> = emptyList(),
    ): ResultadoAnalisis {
        val texto = textoOriginal.trim()
        val palabras = PALABRA_RE.findAll(texto).map { it.value.lowercase(LOCALE_ES) }.toList()
        val totalPalabras = palabras.size
        val obrasTotales = base.obrasBase + librosPropios.size
        val palabrasTotalesRef = base.palabrasBase + librosPropios.sumOf { it.palabras }
        val huella = calcularHuella(texto)

        if (totalPalabras < 15) {
            return ResultadoAnalisis(
                texto = texto,
                titulo = titulo,
                palabras = totalPalabras,
                porcentajeIa = 0,
                margenError = 25,
                etiqueta = "Texto demasiado corto",
                nivel = "medio",
                zonaGris = true,
                avisoLongitud = "Hace falta al menos un párrafo (unas 40 palabras) para medir con sentido.",
                huella = huella,
                marcas = emptyList(),
                resumenCifras = listOf("Hace falta al menos un párrafo (unas 40 palabras) para medir con sentido."),
                obrasBase = obrasTotales,
                palabrasBase = palabrasTotalesRef,
            )
        }

        val frases = FRASE_SPLIT.split(texto).map { it.trim() }.filter { it.isNotEmpty() }
        val longitudesFrase = frases.map { PALABRA_RE.findAll(it).count().toDouble() }.filter { it > 0.0 }
        val mediaFrase = if (longitudesFrase.isNotEmpty()) longitudesFrase.average() else 0.0
        val desvFrase = if (longitudesFrase.size >= 2) {
            sqrt(longitudesFrase.sumOf { (it - mediaFrase) * (it - mediaFrase) } / longitudesFrase.size)
        } else 0.0
        val cvFrase = if (mediaFrase > 0.0) desvFrase / mediaFrase else 0.0
        val riqueza = palabras.toSet().size.toDouble() / max(totalPalabras, 1)

        val marcas = mutableListOf<MarcaTexto>()
        val conteoPorRasgo = mutableMapOf<String, Int>()

        for (rasgo in base.rasgos) {
            if (rasgo.patrones.isEmpty()) continue
            val hallados = mutableListOf<Pair<Int, Int>>()
            for (patron in rasgo.patrones) {
                for (m in patron.findAll(texto)) {
                    hallados.add(m.range.first to (m.range.last + 1))
                }
            }
            if (hallados.isEmpty()) continue
            val ordenados = hallados.sortedBy { it.first }
            val limpios = mutableListOf<Pair<Int, Int>>()
            for ((ini, fin) in ordenados) {
                if (limpios.isEmpty() || ini >= limpios.last().second) {
                    limpios.add(ini to fin)
                }
            }
            val apariciones = limpios.size
            conteoPorRasgo[rasgo.id] = apariciones
            val tasaTexto = apariciones * 1000.0 / totalPalabras
            val ratio = if (rasgo.tasaBasePorMil > 0.0001) tasaTexto / rasgo.tasaBasePorMil else tasaTexto * 20.0
            val intensidad = when {
                ratio >= 8.0 || apariciones >= 4 -> 3
                ratio >= 3.0 || apariciones >= 2 -> 2
                else -> 1
            }
            val explicacion = if (rasgo.tasaBasePorMil > 0.0001) {
                "Aparece $apariciones ${if (apariciones == 1) "vez" else "veces"} " +
                    "(${formatearDecimal(tasaTexto, 2)} por cada 1000 palabras; " +
                    "${formatearDecimal(ratio)} veces más que en los $obrasTotales libros humanos de referencia)."
            } else {
                "Aparece $apariciones ${if (apariciones == 1) "vez" else "veces"} " +
                    "(${formatearDecimal(tasaTexto, 2)} por cada 1000 palabras; apenas existe en los $obrasTotales libros humanos de referencia)."
            }
            for ((ini, fin) in limpios.take(15)) {
                marcas.add(
                    MarcaTexto(
                        inicio = ini,
                        fin = fin,
                        cita = texto.substring(ini, fin),
                        rasgoId = rasgo.id,
                        rasgoNombre = rasgo.nombre,
                        explicacion = explicacion,
                        intensidad = intensidad,
                    ),
                )
            }
        }

        // Análisis párrafo a párrafo (como en escritorio): inicios repetidos, ritmo uniforme y vocabulario repetitivo
        val refVar = base.metricas["variacion_frases"]
        val refRiq = base.metricas["riqueza_lexica"]
        var parrafosIniciosRep = 0
        var parrafosRitmoUnif = 0
        var parrafosVocabRep = 0
        val umbralVar = if (refVar != null && refVar.p5 > 0.05) max(refVar.p5, 0.20) else 0.22
        val umbralRiq = if (refRiq != null && refRiq.p5 > 0.4) min(refRiq.p5, 0.65) else 0.62

        for (matchParrafo in PARRAFO_RE.findAll(texto)) {
            val par = matchParrafo.value.trim()
            if (par.length < 140) continue
            val iniPar = matchParrafo.range.first
            val finPar = matchParrafo.range.last + 1
            val citaPar = if (par.length > 160) par.take(160).trimEnd() + "…" else par
            val frasesPar = FRASE_SPLIT.split(par).map { it.trim() }.filter { it.isNotEmpty() }

            if (frasesPar.size >= 4) {
                val primeras = frasesPar.mapNotNull { PALABRA_RE.find(it)?.value?.lowercase(LOCALE_ES) }
                val masComun = primeras.groupingBy { it }.eachCount().maxByOrNull { it.value }
                if (masComun != null && (masComun.value >= 3 || masComun.value.toDouble() / frasesPar.size >= 0.5)) {
                    parrafosIniciosRep++
                    if (parrafosIniciosRep <= 10) {
                        marcas.add(
                            MarcaTexto(
                                inicio = iniPar,
                                fin = finPar,
                                cita = citaPar,
                                rasgoId = "inicios_repetidos",
                                rasgoNombre = "Frases que empiezan igual",
                                explicacion = "${masComun.value} de ${frasesPar.size} frases de este párrafo empiezan por «${masComun.key}».",
                                intensidad = if (masComun.value >= 4) 3 else 2,
                            ),
                        )
                    }
                }

                val longsPar = frasesPar.map { PALABRA_RE.findAll(it).count().toDouble() }.filter { it > 0.0 }
                if (longsPar.size >= 4) {
                    val medPar = longsPar.average()
                    val desvPar = sqrt(longsPar.sumOf { (it - medPar) * (it - medPar) } / longsPar.size)
                    val cvPar = if (medPar > 0.0) desvPar / medPar else 1.0
                    if (medPar >= 8.0 && cvPar < umbralVar) {
                        parrafosRitmoUnif++
                        if (parrafosRitmoUnif <= 10) {
                            marcas.add(
                                MarcaTexto(
                                    inicio = iniPar,
                                    fin = finPar,
                                    cita = citaPar,
                                    rasgoId = "ritmo_uniforme",
                                    rasgoNombre = "Ritmo de frases muy uniforme",
                                    explicacion = "Párrafo de ${longsPar.size} frases casi idénticas en longitud (variación ${formatearDecimal(cvPar, 2)}, media ${formatearDecimal(medPar, 1)} pal.).",
                                    intensidad = if (cvPar < 0.14) 3 else 2,
                                ),
                            )
                        }
                    }
                }
            }

            val palsPar = PALABRA_RE.findAll(par).map { it.value.lowercase(LOCALE_ES) }.toList()
            if (palsPar.size >= 70) {
                val ventana = palsPar.take(100)
                val riqPar = ventana.toSet().size.toDouble() / ventana.size
                if (riqPar < umbralRiq) {
                    parrafosVocabRep++
                    if (parrafosVocabRep <= 8) {
                        marcas.add(
                            MarcaTexto(
                                inicio = iniPar,
                                fin = finPar,
                                cita = citaPar,
                                rasgoId = "vocabulario_repetitivo",
                                rasgoNombre = "Vocabulario repetitivo en el párrafo",
                                explicacion = "Solo ${formatearDecimal(riqPar * 100, 1)} % de palabras distintas en este párrafo (por debajo del 5 % más bajo de los clásicos).",
                                intensidad = 2,
                            ),
                        )
                    }
                }
            }
        }

        val resumen = mutableListOf<String>()
        val rasgosPorMil = conteoPorRasgo.values.sum() * 1000.0 / totalPalabras
        var logit = -1.65 + (rasgosPorMil * 0.24) + (conteoPorRasgo.size * 0.30) +
            min(1.2, (parrafosIniciosRep + parrafosRitmoUnif + parrafosVocabRep) * 0.18)

        if (longitudesFrase.size >= 4 && refVar != null && refVar.p5 > 0.0 && cvFrase < refVar.p5) {
            logit += 1.05
            resumen.add(
                "Uniformidad de frases: variación ${formatearDecimal(cvFrase, 2)} " +
                    "(solo el 5 % de los párrafos de referencia es tan uniforme, < ${formatearDecimal(refVar.p5, 2)}).",
            )
        } else if (longitudesFrase.size >= 4) {
            resumen.add("Longitud media de frase: ${formatearDecimal(mediaFrase, 1)} palabras (variación ${formatearDecimal(cvFrase, 2)}).")
        }

        // Medir riqueza léxica en ventana de 100 palabras (comparable con la referencia de párrafos)
        val muestraRiq = palabras.take(min(totalPalabras, 120))
        val riquezaVentana = muestraRiq.toSet().size.toDouble() / max(muestraRiq.size, 1)
        if (totalPalabras >= 60 && refRiq != null && riquezaVentana < refRiq.p5) {
            logit += 0.65
            resumen.add(
                "Vocabulario repetitivo: ${formatearDecimal(riquezaVentana * 100, 1)} % de palabras distintas " +
                    "(por debajo del 5 % más bajo de la referencia humana, ${formatearDecimal(refRiq.p5 * 100, 1)} %).",
            )
        } else {
            resumen.add("Vocabulario distinto (muestra inicial): ${formatearDecimal(riquezaVentana * 100, 1)} % · Total: ${formatearNumero(totalPalabras)} palabras.")
        }

        if (conteoPorRasgo.isNotEmpty()) {
            resumen.add(
                "Rasgos léxicos detectados: ${conteoPorRasgo.values.sum()} apariciones en " +
                    "${conteoPorRasgo.size} ${if (conteoPorRasgo.size == 1) "rasgo" else "rasgos"} " +
                    "(${formatearDecimal(rasgosPorMil, 2)} por cada 1000 palabras).",
            )
        } else {
            resumen.add("No se han encontrado muletillas ni fórmulas léxicas típicas de IA en este texto.")
        }
        val totalParAnomalos = parrafosIniciosRep + parrafosRitmoUnif + parrafosVocabRep
        if (totalParAnomalos > 0) {
            resumen.add(
                "Anomalías de ritmo/párrafo: $parrafosIniciosRep con inicios repetidos, " +
                    "$parrafosRitmoUnif con ritmo uniforme y $parrafosVocabRep con vocabulario repetitivo.",
            )
        }

        val prob = 1.0 / (1.0 + exp(-logit))
        val pct = min(99, max(1, (prob * 100.0).roundToInt()))
        val margen = margenErrorPorPalabras(totalPalabras)
        val zonaGris = pct in 31..69
        val (etiqueta, nivel) = when {
            zonaGris -> "Sin conclusión clara" to "medio"
            pct >= 70 -> "Muchas señales de IA" to "alto"
            else -> "Pocas señales de IA" to "bajo"
        }
        val avisoLongitud = when {
            totalPalabras < 150 -> "Texto breve (${formatearNumero(totalPalabras)} palabras): el margen de error es amplio (±$margen %). Conviene analizar al menos un capítulo entero."
            totalPalabras < 400 -> "Extensión moderada (${formatearNumero(totalPalabras)} palabras): margen orientativo ±$margen %."
            else -> null
        }

        return ResultadoAnalisis(
            texto = texto,
            titulo = titulo,
            palabras = totalPalabras,
            porcentajeIa = pct,
            margenError = margen,
            etiqueta = etiqueta,
            nivel = nivel,
            zonaGris = zonaGris,
            avisoLongitud = avisoLongitud,
            huella = huella,
            marcas = marcas.sortedBy { it.inicio },
            resumenCifras = resumen,
            obrasBase = obrasTotales,
            palabrasBase = palabrasTotalesRef,
        )
    }

    fun detectarDuplicadosLote(items: List<ItemLote>): List<ItemLote> {
        val vistos = mutableMapOf<String, String>()
        return items.map { item ->
            val anterior = vistos[item.resultado.huella]
            if (anterior != null) {
                item.copy(duplicadoDe = anterior)
            } else {
                vistos[item.resultado.huella] = item.nombre
                item
            }
        }.sortedByDescending { it.resultado.porcentajeIa }
    }

    internal fun escaparCeldaCsv(valor: String): String {
        val sinSaltos = valor.replace("\r", " ").replace("\n", " ")
        val sinEspacioIni = sinSaltos.trimStart()
        val seguro = if (sinEspacioIni.isNotEmpty() && sinEspacioIni[0] in charArrayOf('=', '+', '-', '@', '\t')) {
            "'$sinSaltos"
        } else {
            sinSaltos
        }
        return "\"${seguro.replace("\"", "\"\"")}\""
    }

    fun generarCsvLote(items: List<ItemLote>): String = buildString {
        appendLine("Archivo;Veredicto;Porcentaje_IA;Margen_Error;Palabras;Pasajes_Senalados;Repetido_De")
        items.forEach { item ->
            val r = item.resultado
            val nombreSeguro = escaparCeldaCsv(item.nombre)
            val veredictoSeguro = escaparCeldaCsv(r.etiqueta)
            val dupSeguro = escaparCeldaCsv(item.duplicadoDe ?: "")
            appendLine("$nombreSeguro;$veredictoSeguro;${r.porcentajeIa}%;±${r.margenError}%;${r.palabras};${r.marcas.size};$dupSeguro")
        }
    }

    fun generarTextoInformeJuez(res: ResultadoAnalisis): String = buildString {
        appendLine("Detectame $VERSION_ACTUAL · Dictamen editorial (modo Juez)")
        if (res.titulo.isNotBlank()) appendLine("Manuscrito: ${res.titulo}")
        appendLine("Resultado: ${res.etiqueta} (${res.porcentajeIa} % de IA, margen ±${res.margenError} %)")
        appendLine("Extensión: ${formatearNumero(res.palabras)} palabras")
        appendLine("Referencia: ${res.obrasBase} libros humanos (${formatearNumero(res.palabrasBase)} palabras)")
        res.avisoLongitud?.let { appendLine("Aviso: $it") }
        appendLine()
        appendLine("Cifras medidas por código:")
        res.resumenCifras.forEach { appendLine("• $it") }
        if (res.marcas.isNotEmpty()) {
            appendLine()
            appendLine("Pasajes señalados (${res.marcas.size}):")
            res.marcas.take(20).forEachIndexed { idx, m ->
                appendLine("${idx + 1}. «${m.cita}» — ${m.rasgoNombre}. ${m.explicacion}")
            }
        }
        appendLine()
        appendLine("Nota: Herramienta de apoyo para uso literario y editorial. No constituye prueba concluyente ni sirve para sanciones automáticas.")
    }

    fun generarTextoInformeAutor(res: ResultadoAnalisis): String = buildString {
        appendLine("Informe de revisión estilística para el autor")
        if (res.titulo.isNotBlank()) appendLine("Obra revisada: ${res.titulo}")
        appendLine()
        appendLine(
            "Durante la lectura editorial hemos realizado una comprobación estilística orientativa " +
                "(${formatearNumero(res.palabras)} palabras comparadas con ${res.obrasBase} obras literarias humanas en español).",
        )
        appendLine("Valoración orientativa: ${res.etiqueta} (${res.porcentajeIa} %, margen de error ±${res.margenError} %).")
        appendLine("Este análisis mide patrones de ritmo y expresiones frecuentes en redacción automática; no es concluyente y se comparte para comentarlo contigo con transparencia.")
        if (res.marcas.isNotEmpty()) {
            appendLine()
            appendLine("Pasajes concretos que llaman la atención:")
            res.marcas.take(12).forEachIndexed { idx, m ->
                appendLine("${idx + 1}. «${m.cita}» (${m.rasgoNombre})")
                appendLine("   ${m.explicacion}")
            }
        }
        appendLine()
        appendLine("Si algunos de estos giros forman parte de tu estilo habitual o de la voz de un personaje, háznoslo saber para valorarlo en su contexto.")
    }
}
