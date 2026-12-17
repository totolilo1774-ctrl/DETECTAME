package es.detectame.app

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory
import java.io.FilterInputStream
import java.io.InputStream
import java.util.zip.ZipInputStream

object LectorArchivos {
    private const val MAX_BYTES_TEXTO = 20L * 1024 * 1024      // 20 MB para .txt/.md
    private const val MAX_BYTES_DOCX_ZIP = 40L * 1024 * 1024   // 40 MB archivo comprimido
    private const val MAX_BYTES_XML_DESCOMPRIMIDO = 40L * 1024 * 1024
    private const val MAX_ENTRADAS_ZIP = 1_500

    private class InputStreamAcotado(
        entrada: InputStream,
        private val limiteBytes: Long,
        private val mensajeError: String,
    ) : FilterInputStream(entrada) {
        private var leidos: Long = 0

        override fun read(): Int {
            val b = super.read()
            if (b != -1) contar(1)
            return b
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            val n = super.read(b, off, len)
            if (n > 0) contar(n.toLong())
            return n
        }

        private fun contar(n: Long) {
            leidos += n
            if (leidos > limiteBytes) throw IllegalArgumentException(mensajeError)
        }
    }

    fun nombreArchivo(context: Context, uri: Uri): String {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) return c.getString(0) ?: "archivo"
        }
        return uri.lastPathSegment?.substringAfterLast('/') ?: "archivo"
    }

    private fun tamanoDeclarado(context: Context, uri: Uri): Long? {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (c.moveToFirst() && !c.isNull(0)) return c.getLong(0)
        }
        return null
    }

    fun leerTexto(context: Context, uri: Uri): String {
        val nombre = nombreArchivo(context, uri).lowercase()
        val limite = if (nombre.endsWith(".docx")) MAX_BYTES_DOCX_ZIP else MAX_BYTES_TEXTO
        val tam = tamanoDeclarado(context, uri)
        if (tam != null && tam > limite) {
            throw IllegalArgumentException("El archivo supera el tamaño máximo permitido (${limite / (1024 * 1024)} MB).")
        }
        val stream = context.contentResolver.openInputStream(uri)
            ?: throw IllegalArgumentException("No se ha podido abrir el archivo.")
        return stream.use { input ->
            when {
                nombre.endsWith(".docx") -> leerDocx(input)
                nombre.endsWith(".txt") || nombre.endsWith(".md") -> {
                    val acotado = InputStreamAcotado(
                        input,
                        MAX_BYTES_TEXTO,
                        "El archivo de texto supera el límite de 20 MB.",
                    )
                    acotado.bufferedReader(Charsets.UTF_8).readText()
                }
                else -> throw IllegalArgumentException("En el móvil se admiten archivos .docx, .txt y .md.")
            }
        }
    }

    private fun leerDocx(input: InputStream): String {
        val acotadoZip = InputStreamAcotado(
            input,
            MAX_BYTES_DOCX_ZIP,
            "El archivo .docx supera el límite de 40 MB.",
        )
        ZipInputStream(acotadoZip).use { zip ->
            var entradas = 0
            var entry = zip.nextEntry
            while (entry != null) {
                entradas++
                if (entradas > MAX_ENTRADAS_ZIP) {
                    throw IllegalArgumentException("El archivo .docx contiene demasiadas entradas internas.")
                }
                if (entry.name == "word/document.xml") {
                    val xmlAcotado = InputStreamAcotado(
                        zip,
                        MAX_BYTES_XML_DESCOMPRIMIDO,
                        "El contenido descomprimido del .docx supera el límite de seguridad (40 MB).",
                    )
                    return extraerTextoXml(xmlAcotado)
                }
                entry = zip.nextEntry
            }
        }
        throw IllegalArgumentException("El archivo .docx no contiene texto legible.")
    }

    private fun extraerTextoXml(input: InputStream): String {
        val factory = XmlPullParserFactory.newInstance()
        factory.isNamespaceAware = true
        runCatching { factory.setFeature(XmlPullParser.FEATURE_PROCESS_DOCDECL, false) }
        val parser = factory.newPullParser()
        parser.setInput(input, "UTF-8")
        val parrafos = mutableListOf<String>()
        val actual = StringBuilder()
        var dentroT = false
        var event = parser.eventType
        while (event != XmlPullParser.END_DOCUMENT) {
            when (event) {
                XmlPullParser.START_TAG -> when (parser.name) {
                    "t" -> dentroT = true
                    "tab" -> actual.append('\t')
                    "br" -> actual.append('\n')
                }
                XmlPullParser.TEXT -> if (dentroT) actual.append(parser.text)
                XmlPullParser.END_TAG -> when (parser.name) {
                    "t" -> dentroT = false
                    "p" -> {
                        val linea = actual.toString().trim()
                        if (linea.isNotEmpty()) parrafos.add(linea)
                        actual.clear()
                    }
                }
            }
            event = parser.next()
        }
        return parrafos.joinToString("\n\n")
    }
}
