package es.detectame.app

import java.util.Locale
import java.util.regex.Pattern

data class ElementoEstilo(
    val texto: String,
    val veces: Int,
    val porMil: Double,
)

data class BloqueLinea(
    val total: Int,
    val porMil: Double,
    val top: List<ElementoEstilo>,
)

data class InformeEstiloAutor(
    val palabras: Int,
    val expresionesRepetidas: List<ElementoEstilo>,
    val palabrasRepetidas: List<ElementoEstilo>,
    val adverbiosMente: BloqueLinea,
    val relleno: BloqueLinea,
    val etiquetasDialogo: BloqueLinea,
)

/**
 * Informe local de estilo del autor (100 % en el dispositivo).
 * Separado de la detección de IA: nunca altera el veredicto ni el porcentaje.
 */
object EstiloAutorMovil {
    private val LOCALE_ES = Locale.forLanguageTag("es-ES")

    private val RE_PALABRA = Pattern.compile("\\b[a-záéíóúüñA-ZÁÉÍÓÚÜÑ]{2,}\\b", Pattern.UNICODE_CHARACTER_CLASS)
    private val RE_ADVERBIO_MENTE = Pattern.compile("\\b[a-záéíóúüñA-ZÁÉÍÓÚÜÑ]{3,}mente\\b", Pattern.UNICODE_CHARACTER_CLASS)

    private val STOPWORDS = setOf(
        "a", "acá", "ahí", "al", "algo", "algún", "alguna", "algunas", "alguno", "algunos", "allá", "allí",
        "ante", "antes", "aquel", "aquella", "aquellas", "aquello", "aquellos", "aquí", "así", "aun", "aún",
        "aunque", "bajo", "bien", "cada", "casi", "como", "cómo", "con", "contra", "cual", "cuál", "cuales",
        "cuando", "cuándo", "cuanto", "cuánto", "de", "del", "desde", "donde", "dónde", "dos", "el", "él",
        "ella", "ellas", "ello", "ellos", "en", "entre", "era", "erais", "éramos", "eran", "eras", "eres",
        "es", "esa", "esas", "ese", "eso", "esos", "esta", "está", "estaba", "estaban", "estabas", "estado",
        "estamos", "están", "estar", "estas", "estás", "este", "esto", "estos", "estoy", "estuvo", "fue",
        "fueron", "fui", "ha", "había", "habían", "haber", "habrá", "hace", "hacen", "hacer", "hacía",
        "hacia", "han", "has", "hasta", "hay", "haya", "he", "hecho", "hemos", "hubo", "la", "las", "le",
        "les", "lo", "los", "más", "me", "mi", "mí", "mía", "mías", "mientras", "mío", "míos", "mis",
        "mismo", "misma", "mismos", "mismas", "mucho", "mucha", "muchos", "muchas", "muy", "nada", "nadie",
        "ni", "ningún", "ninguna", "ninguno", "no", "nos", "nosotras", "nosotros", "nuestra", "nuestras",
        "nuestro", "nuestros", "nunca", "o", "os", "otra", "otras", "otro", "otros", "para", "pero", "poco",
        "poca", "pocos", "pocas", "poder", "por", "porque", "puede", "pueden", "puedo", "pues", "que", "qué",
        "quien", "quién", "quienes", "sea", "sean", "se", "según", "ser", "será", "sería", "si", "sí",
        "sido", "siempre", "siendo", "sin", "sino", "sobre", "sois", "solo", "sólo", "somos", "son", "soy",
        "su", "sus", "suya", "suyas", "suyo", "suyos", "tal", "también", "tampoco", "tan", "tanto", "te",
        "tenía", "tenían", "tener", "tengo", "ti", "tiene", "tienen", "toda", "todas", "todo", "todos",
        "tras", "tu", "tú", "tus", "tuvo", "un", "una", "unas", "uno", "unos", "usted", "ustedes", "va",
        "vamos", "van", "vas", "voy", "y", "ya", "yo",
    )

    private val NO_ADVERBIOS = setOf(
        "mente", "demente", "clemente", "inclemente", "vehemente", "semente", "simiente",
        "comente", "fomente", "aumente", "lamente", "cimente", "fermente", "pavimente",
        "alimente", "experimente", "implemente", "documente", "argumente", "fragmente",
        "segmente", "complemente", "suplemente", "reglamente", "fundamente", "instrumente",
        "ornamente", "atormente", "amedrente", "sedimente", "condimente", "pigmente",
    )

    private val RE_RELLENO = Pattern.compile(
        "\\b(?:en realidad|de hecho|en cierto modo|por así decirlo|de alguna manera|en el fondo|" +
            "la verdad es que|lo cierto es que|un poco|algo así|realmente|básicamente|literalmente|" +
            "sinceramente|honestamente|prácticamente|simplemente|únicamente|solamente|obviamente|" +
            "evidentemente|definitivamente|absolutamente|totalmente|completamente|exactamente|" +
            "ciertamente|verdaderamente)\\b",
        Pattern.CASE_INSENSITIVE or Pattern.UNICODE_CASE or Pattern.UNICODE_CHARACTER_CLASS,
    )

    private val RE_ETIQUETA_DIALOGO = Pattern.compile(
        "\\b(?:dijo|respondió|contestó|preguntó|murmuró|susurró|gritó|exclamó|añadió|replicó|" +
            "afirmó|aseguró|confesó|explicó|comentó|advirtió|insistió|admitió|observó|declaró|" +
            "repuso|inquirió|balbuceó|espetó|decía|respondía|contestaba|preguntaba|murmuraba|susurraba)" +
            "\\s+(?:(?:[a-záéíóúüñ]{2,14}\\s+){0,2}?)" +
            "(?:[a-záéíóúüñ]{3,}mente|[a-záéíóúüñ]{3,}(?:ando|iendo|yendo))\\b",
        Pattern.CASE_INSENSITIVE or Pattern.UNICODE_CASE or Pattern.UNICODE_CHARACTER_CLASS,
    )

    private data class Tok(val low: String, val start: Int, val end: Int)

    private fun redondear1(v: Double): Double = Math.round(v * 10.0) / 10.0

    private fun contarPatron(texto: String, patron: Pattern, palabras: Int, excluir: Set<String> = emptySet()): BloqueLinea {
        val m = patron.matcher(texto)
        val conteo = LinkedHashMap<String, Int>()
        var total = 0
        while (m.find()) {
            val forma = m.group().trim().replace(Regex("\\s+"), " ").lowercase(LOCALE_ES)
            if (forma in excluir) continue
            conteo[forma] = (conteo[forma] ?: 0) + 1
            total++
        }
        val top = conteo.entries
            .sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .take(12)
            .map { (k, v) ->
                ElementoEstilo(k, v, if (palabras > 0) redondear1(v * 1000.0 / palabras) else 0.0)
            }
        return BloqueLinea(
            total = total,
            porMil = if (palabras > 0) redondear1(total * 1000.0 / palabras) else 0.0,
            top = top,
        )
    }

    fun analizar(texto: String): InformeEstiloAutor {
        val tokens = ArrayList<Tok>()
        val m = RE_PALABRA.matcher(texto)
        while (m.find()) {
            tokens.add(Tok(m.group().lowercase(LOCALE_ES), m.start(), m.end()))
        }
        val totalPalabras = tokens.size

        // Palabras repetidas
        val conteoPal = HashMap<String, Int>()
        for (t in tokens) {
            if (t.low.length >= 4 && t.low !in STOPWORDS) {
                conteoPal[t.low] = (conteoPal[t.low] ?: 0) + 1
            }
        }
        val minPal = if (totalPalabras < 600) 3 else 5
        val palabrasRep = conteoPal.entries
            .mapNotNull { (pal, n) ->
                val pm = if (totalPalabras > 0) n * 1000.0 / totalPalabras else 0.0
                if (n >= minPal && (totalPalabras < 600 || pm >= 2.5)) {
                    ElementoEstilo(pal, n, redondear1(pm))
                } else null
            }
            .sortedWith(compareByDescending<ElementoEstilo> { it.veces }.thenBy { it.texto })
            .take(12)

        // Expresiones repetidas (2 y 3 palabras sin puntuación fuerte en medio)
        val conteoExpr = HashMap<String, Int>()
        val seps = charArrayOf('\n', '.', '!', '?', ';', ':', '—', '«', '»', '"')
        for (tam in intArrayOf(2, 3)) {
            for (i in 0..(tokens.size - tam)) {
                val primero = tokens[i]
                val ultimo = tokens[i + tam - 1]
                val hueco = texto.substring(primero.start, ultimo.end)
                if (hueco.indexOfAny(seps) >= 0) continue
                val pals = (0 until tam).map { tokens[i + it].low }
                if (pals.all { it in STOPWORDS }) continue
                if (tam == 2 && pals[0] in STOPWORDS && pals[1].length < 4) continue
                val clave = pals.joinToString(" ")
                conteoExpr[clave] = (conteoExpr[clave] ?: 0) + 1
            }
        }
        val minExpr = if (totalPalabras < 400) 2 else 3
        val ordenadas = conteoExpr.entries
            .filter { it.value >= minExpr }
            .sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenByDescending { it.key.length }.thenBy { it.key })
        val expresionesRep = ArrayList<ElementoEstilo>()
        for ((expr, n) in ordenadas) {
            if (expresionesRep.any { expr in it.texto && it.veces >= n }) continue
            val pm = if (totalPalabras > 0) redondear1(n * 1000.0 / totalPalabras) else 0.0
            expresionesRep.add(ElementoEstilo(expr, n, pm))
            if (expresionesRep.size >= 12) break
        }

        return InformeEstiloAutor(
            palabras = totalPalabras,
            expresionesRepetidas = expresionesRep,
            palabrasRepetidas = palabrasRep,
            adverbiosMente = contarPatron(texto, RE_ADVERBIO_MENTE, totalPalabras, NO_ADVERBIOS),
            relleno = contarPatron(texto, RE_RELLENO, totalPalabras),
            etiquetasDialogo = contarPatron(texto, RE_ETIQUETA_DIALOGO, totalPalabras),
        )
    }
}
