package es.detectame.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MotorDetectameTest {
    private val basePrueba = BaseMovil(
        palabrasBase = 2_700_000,
        obrasBase = 28,
        rasgos = listOf(
            RasgoDef(
                id = "muletillas",
                nombre = "Muletillas de IA",
                descripcion = "Expresiones típicas de redacción automática.",
                patrones = listOf(Regex("""en un mundo donde""", RegexOption.IGNORE_CASE)),
                tasaBasePorMil = 0.02,
            ),
        ),
        metricas = emptyMap(),
    )

    @Test
    fun comparaVersionesCorrectamente() {
        assertTrue(ActualizadorMovil.compararVersiones("3.4.0", "3.3.1") > 0)
        assertEquals(0, ActualizadorMovil.compararVersiones("3.3.1", "3.3.1"))
        assertTrue(ActualizadorMovil.compararVersiones("3.3.0", "3.3.1") < 0)
    }

    @Test
    fun detectaDuplicadosYGeneraCsv() {
        val texto = "En un mundo donde nadie escuchaba, el reloj siguió marcando las horas " +
            "con la misma terquedad de siempre mientras llovía sobre el patio antiguo de la casa."
        val r1 = MotorDetectame.analizar(texto, basePrueba, "obra_a.docx")
        val r2 = MotorDetectame.analizar(texto, basePrueba, "obra_b.docx")
        val lote = MotorDetectame.detectarDuplicadosLote(
            listOf(ItemLote("obra_a.docx", r1), ItemLote("obra_b.docx", r2)),
        )
        assertEquals(2, lote.size)
        assertNull(lote.first { it.nombre == "obra_a.docx" }.duplicadoDe)
        assertEquals("obra_a.docx", lote.first { it.nombre == "obra_b.docx" }.duplicadoDe)
        val csv = MotorDetectame.generarCsvLote(lote)
        assertTrue(csv.contains("obra_b.docx"))
        assertTrue(csv.contains("obra_a.docx"))
        assertNotNull(r1.avisoLongitud)
    }

    @Test
    fun detectaAcentosYParrafosRepetidos() {
        val baseAcentos = BaseMovil(
            palabrasBase = 2_680_874,
            obrasBase = 28,
            rasgos = listOf(
                RasgoDef(
                    id = "hoy_en_dia",
                    nombre = "Muletilla «hoy en día»",
                    descripcion = "Marcador temporal vacío.",
                    patrones = listOf(
                        java.util.regex.Pattern.compile(
                            """\bhoy\s+en\s+día\b""",
                            java.util.regex.Pattern.CASE_INSENSITIVE or java.util.regex.Pattern.UNICODE_CHARACTER_CLASS,
                        ).toRegex(),
                    ),
                    tasaBasePorMil = 0.00149,
                ),
            ),
            metricas = mapOf("variacion_frases" to PercentilesMetrica(0.1538, 0.5623, 1.0342)),
        )
        val texto = "Hoy en día nadie escribe así en una novela literaria seria.\n\n" +
            "El viento soplaba fuerte por la avenida desierta. El viento arrastraba hojas secas hacia el portal. " +
            "El viento golpeaba los cristales del balcón sin descanso. El viento apagó la última farola del callejón."
        val res = MotorDetectame.analizar(texto, baseAcentos, "prueba.docx")
        assertTrue(res.marcas.any { it.rasgoId == "hoy_en_dia" })
        assertTrue(res.marcas.any { it.rasgoId == "inicios_repetidos" })
    }

    @Test
    fun protegeCsvYValidaUrlActualizacion() {
        assertEquals("\"'=cmd|' /C calc'!A0\"", MotorDetectame.escaparCeldaCsv("=cmd|' /C calc'!A0"))
        assertEquals("\"' +1+1\"", MotorDetectame.escaparCeldaCsv(" +1+1"))
        assertTrue(ActualizadorMovil.esUrlDescargaSegura("https://github.com/totolilo1774-ctrl/DETECTAME/releases/download/v3.3.4/Detectame-3.3.4.apk"))
        assertTrue(!ActualizadorMovil.esUrlDescargaSegura("http://github.com/algo.apk"))
        assertTrue(!ActualizadorMovil.esUrlDescargaSegura("https://evil.example/Detectame.apk"))
        assertTrue(!ActualizadorMovil.esUrlDescargaSegura("intent://abrir"))
    }

    @Test
    fun calculaPruebaDeSieteDiasYDetectaCaducidadYReloj() {
        val inicio = 1_700_000_000_000L
        val dia = 86_400_000L
        val dia1 = AlmacenSeguro.calcularEstadoPrueba(inicio, inicio, inicio + 3_600_000L, 7)
        assertTrue(dia1.esPrueba && !dia1.caducada && dia1.diasRestantes == 7)
        val dia6 = AlmacenSeguro.calcularEstadoPrueba(inicio, inicio + 5 * dia, inicio + 6 * dia, 7)
        assertTrue(dia6.esPrueba && !dia6.caducada && dia6.diasRestantes == 1)
        val caducada = AlmacenSeguro.calcularEstadoPrueba(inicio, inicio + 7 * dia, inicio + 7 * dia + 1000L, 7)
        assertTrue(caducada.esPrueba && caducada.caducada && caducada.diasRestantes == 0)
        // Si retrasan el reloj tras 7 días, sigue caducada
        val relojAtras = AlmacenSeguro.calcularEstadoPrueba(inicio, inicio + 7 * dia + 1000L, inicio + 1 * dia, 7)
        assertTrue(relojAtras.caducada && relojAtras.relojAlterado)
    }

    @Test
    fun detectaEstiloAutorLocalSinFalsosPositivos() {
        val texto = "De repente miró la ventana. De repente dijo sonriendo que realmente caminaba lentamente. " +
            "Su mente clemente no aumente la duda, de repente cerró la ventana y miró la ventana."
        val inf = EstiloAutorMovil.analizar(texto)
        assertTrue(inf.expresionesRepetidas.any { it.texto == "de repente" && it.veces == 3 })
        assertTrue(inf.palabrasRepetidas.any { it.texto == "ventana" && it.veces == 3 })
        val advs = inf.adverbiosMente.top.map { it.texto }.toSet()
        assertTrue("lentamente" in advs && "realmente" in advs)
        assertTrue("mente" !in advs && "clemente" !in advs && "aumente" !in advs)
        assertTrue(inf.etiquetasDialogo.top.any { it.texto == "dijo sonriendo" })
    }
}
