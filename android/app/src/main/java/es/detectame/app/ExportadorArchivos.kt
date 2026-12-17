package es.detectame.app

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import androidx.core.content.FileProvider
import java.io.File

object ExportadorArchivos {
    private fun carpetaSalida(context: Context): File =
        File(context.cacheDir, "exportaciones").apply {
            mkdirs()
            val ahora = System.currentTimeMillis()
            listFiles()?.forEach { f ->
                if (ahora - f.lastModified() > 10 * 60 * 1000L) f.delete()
            }
        }

    fun compartirPdfInforme(context: Context, res: ResultadoAnalisis, paraAutor: Boolean) {
        val texto = if (paraAutor) {
            MotorDetectame.generarTextoInformeAutor(res)
        } else {
            MotorDetectame.generarTextoInformeJuez(res)
        }
        val tituloCabecera = if (paraAutor) {
            "Detectame · Informe para el autor"
        } else {
            "Detectame · Dictamen editorial (Modo Juez)"
        }
        val nombreArchivo = if (paraAutor) "detectame-informe-autor.pdf" else "detectame-dictamen-juez.pdf"
        val archivo = File(carpetaSalida(context), nombreArchivo)
        escribirPdf(archivo, tituloCabecera, texto)
        compartirArchivo(context, archivo, "application/pdf", tituloCabecera)
    }

    fun compartirCsvLote(context: Context, items: List<ItemLote>) {
        val archivo = File(carpetaSalida(context), "detectame-cribado-lote.csv")
        archivo.writeText("\uFEFF" + MotorDetectame.generarCsvLote(items), Charsets.UTF_8)
        compartirArchivo(context, archivo, "text/csv", "Acta CSV de Detectame")
    }

    private fun escribirPdf(archivo: File, titulo: String, cuerpo: String) {
        val doc = PdfDocument()
        val ancho = 595 // A4 en puntos
        val alto = 842
        val margenX = 48f
        val anchoUtil = ancho - margenX * 2

        val paintTitulo = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.rgb(23, 24, 28)
            textSize = 17f
            typeface = Typeface.create(Typeface.SERIF, Typeface.BOLD)
        }
        val paintTexto = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.rgb(42, 44, 50)
            textSize = 11f
            typeface = Typeface.create(Typeface.SERIF, Typeface.NORMAL)
        }
        val paintLinea = Paint().apply {
            color = Color.rgb(207, 169, 104)
            strokeWidth = 1.5f
        }

        val lineasEnvueltas = mutableListOf<String>()
        cuerpo.lines().forEach { parrafo ->
            if (parrafo.isBlank()) {
                lineasEnvueltas.add("")
            } else {
                var actual = ""
                for (palabra in parrafo.split(" ")) {
                    val prueba = if (actual.isEmpty()) palabra else "$actual $palabra"
                    if (paintTexto.measureText(prueba) <= anchoUtil) {
                        actual = prueba
                    } else {
                        if (actual.isNotEmpty()) lineasEnvueltas.add(actual)
                        actual = palabra
                    }
                }
                if (actual.isNotEmpty()) lineasEnvueltas.add(actual)
            }
        }

        var numPagina = 1
        var pagina = doc.startPage(PdfDocument.PageInfo.Builder(ancho, alto, numPagina).create())
        var canvas = pagina.canvas
        var y = 60f

        canvas.drawText(titulo, margenX, y, paintTitulo)
        y += 12f
        canvas.drawLine(margenX, y, ancho - margenX, y, paintLinea)
        y += 26f

        for (linea in lineasEnvueltas) {
            if (y > alto - 54f) {
                doc.finishPage(pagina)
                numPagina++
                pagina = doc.startPage(PdfDocument.PageInfo.Builder(ancho, alto, numPagina).create())
                canvas = pagina.canvas
                y = 56f
            }
            if (linea.isNotEmpty()) {
                canvas.drawText(linea, margenX, y, paintTexto)
            }
            y += 16f
        }
        doc.finishPage(pagina)
        archivo.outputStream().use { doc.writeTo(it) }
        doc.close()
    }

    private fun compartirArchivo(context: Context, archivo: File, mime: String, titulo: String) {
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", archivo)
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = mime
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_SUBJECT, titulo)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(intent, titulo))
    }
}
