package es.detectame.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Almacena la clave opcional de Anthropic cifrada con AES-256-GCM usando una clave
 * protegida por Android Keystore (no exportable) y migra automáticamente cualquier clave
 * anterior guardada en texto plano en `detectame_prefs`.
 */
object AlmacenSeguro {
    private const val ALIAS = "detectame_clave_api_v1"
    private const val PREFS_SEGURAS = "detectame_secretos"
    private const val PREFS_ANTIGUAS = "detectame_prefs"
    private const val CAMPO_CIFRADO = "clave_claude_gcm"
    private const val CAMPO_ANTIGUO = "clave_claude"
    private const val CAMPO_PRUEBA = "evaluacion_gcm"
    private const val IV_BYTES = 12
    private const val MS_POR_DIA = 86_400_000L

    data class EstadoPrueba(
        val esPrueba: Boolean,
        val caducada: Boolean,
        val diasRestantes: Int,
        val relojAlterado: Boolean = false,
    )

    internal fun calcularEstadoPrueba(
        inicioMs: Long,
        ultimoVistoMs: Long,
        ahoraMs: Long,
        diasPrueba: Int,
    ): EstadoPrueba {
        if (diasPrueba <= 0) return EstadoPrueba(esPrueba = false, caducada = false, diasRestantes = 0)
        val relojAlterado = ahoraMs + 60_000L < ultimoVistoMs
        val relojEfectivo = maxOf(ahoraMs, ultimoVistoMs)
        val transcurrido = (relojEfectivo - inicioMs).coerceAtLeast(0L)
        val limiteMs = diasPrueba * MS_POR_DIA
        val restanteMs = limiteMs - transcurrido
        if (restanteMs <= 0L) {
            return EstadoPrueba(esPrueba = true, caducada = true, diasRestantes = 0, relojAlterado = relojAlterado)
        }
        val dias = ((restanteMs + MS_POR_DIA - 1L) / MS_POR_DIA).toInt().coerceIn(1, diasPrueba)
        return EstadoPrueba(esPrueba = true, caducada = false, diasRestantes = dias, relojAlterado = relojAlterado)
    }

    fun evaluarPrueba(context: Context, diasPrueba: Int): EstadoPrueba {
        if (diasPrueba <= 0) return EstadoPrueba(esPrueba = false, caducada = false, diasRestantes = 0)
        val seguras = context.getSharedPreferences(PREFS_SEGURAS, Context.MODE_PRIVATE)
        val ahora = System.currentTimeMillis()
        val existente = seguras.getString(CAMPO_PRUEBA, null)?.let { descifrar(it) }
        val partes = existente?.split("|")
        val inicio = partes?.getOrNull(0)?.toLongOrNull() ?: ahora
        val ultimoVisto = partes?.getOrNull(1)?.toLongOrNull() ?: ahora
        val nuevoUltimo = maxOf(ahora, ultimoVisto)
        runCatching {
            seguras.edit().putString(CAMPO_PRUEBA, cifrar("$inicio|$nuevoUltimo")).apply()
        }
        return calcularEstadoPrueba(inicio, ultimoVisto, ahora, diasPrueba)
    }

    private fun cifrar(texto: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, obtenerOCrearClave())
        val iv = cipher.iv
        val cifrado = cipher.doFinal(texto.toByteArray(Charsets.UTF_8))
        val combinado = ByteArray(iv.size + cifrado.size)
        System.arraycopy(iv, 0, combinado, 0, iv.size)
        System.arraycopy(cifrado, 0, combinado, iv.size, cifrado.size)
        return Base64.encodeToString(combinado, Base64.NO_WRAP)
    }

    private fun descifrar(codificado: String): String? = runCatching {
        val bytes = Base64.decode(codificado, Base64.NO_WRAP)
        if (bytes.size <= IV_BYTES) return null
        val iv = bytes.copyOfRange(0, IV_BYTES)
        val cifrado = bytes.copyOfRange(IV_BYTES, bytes.size)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, obtenerOCrearClave(), GCMParameterSpec(128, iv))
        String(cipher.doFinal(cifrado), Charsets.UTF_8)
    }.getOrNull()

    private fun obtenerOCrearClave(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        val spec = KeyGenParameterSpec.Builder(
            ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
        gen.init(spec)
        return gen.generateKey()
    }

    fun leerClave(context: Context): String {
        val antiguas = context.getSharedPreferences(PREFS_ANTIGUAS, Context.MODE_PRIVATE)
        val textoPlano = antiguas.getString(CAMPO_ANTIGUO, null)
        if (!textoPlano.isNullOrBlank()) {
            guardarClave(context, textoPlano)
            antiguas.edit().remove(CAMPO_ANTIGUO).apply()
            return textoPlano
        }
        val seguras = context.getSharedPreferences(PREFS_SEGURAS, Context.MODE_PRIVATE)
        val codificado = seguras.getString(CAMPO_CIFRADO, null) ?: return ""
        return runCatching {
            val bytes = Base64.decode(codificado, Base64.NO_WRAP)
            if (bytes.size <= IV_BYTES) return ""
            val iv = bytes.copyOfRange(0, IV_BYTES)
            val cifrado = bytes.copyOfRange(IV_BYTES, bytes.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, obtenerOCrearClave(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(cifrado), Charsets.UTF_8)
        }.getOrElse { "" }
    }

    fun guardarClave(context: Context, clave: String) {
        val seguras = context.getSharedPreferences(PREFS_SEGURAS, Context.MODE_PRIVATE)
        val antiguas = context.getSharedPreferences(PREFS_ANTIGUAS, Context.MODE_PRIVATE)
        antiguas.edit().remove(CAMPO_ANTIGUO).apply()
        val limpia = clave.trim()
        if (limpia.isEmpty()) {
            seguras.edit().remove(CAMPO_CIFRADO).apply()
            return
        }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, obtenerOCrearClave())
        val iv = cipher.iv
        val cifrado = cipher.doFinal(limpia.toByteArray(Charsets.UTF_8))
        val combinado = ByteArray(iv.size + cifrado.size)
        System.arraycopy(iv, 0, combinado, 0, iv.size)
        System.arraycopy(cifrado, 0, combinado, iv.size, cifrado.size)
        val b64 = Base64.encodeToString(combinado, Base64.NO_WRAP)
        seguras.edit().putString(CAMPO_CIFRADO, b64).apply()
    }
}
