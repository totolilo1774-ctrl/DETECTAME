package es.detectame.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.UUID

// Paleta «Estudio Braun / Industrial» (misma que Detectame 3.4.0 en Windows)
private val FondoMesa = Color(0xFFEAECED)
private val BarraOscura = Color(0xFFEAECED)
private val PliegoFondo = Color(0xFFFFFFFF)
private val PliegoAlto = Color(0xFFF4F5F6)
private val BordeSutil = Color(0xFFD0D4D8)
private val OroViejo = Color(0xFFE85D04)
private val OroSuave = Color(0xFFFFF3EB)
private val Marfil = Color(0xFF111315)
private val TextoTenue = Color(0xFF555B62)
private val LacreRojo = Color(0xFFE85D04)
private val LacreFondo = Color(0xFFFFE4D6)
private val Esmeralda = Color(0xFF0F766E)
private val EsmeraldaFondo = Color(0xFFEEFAF8)
private val Ambar = Color(0xFF9A5B00)
private val AmbarFondo = Color(0xFFFEF6E7)

private val VARIEDADES = listOf(
    "es" to ("España" to "español de España"),
    "mx" to ("México" to "español de México"),
    "rioplatense" to ("Argentina y Río de la Plata" to "español rioplatense (Argentina y Uruguay)"),
    "co" to ("Colombia" to "español de Colombia"),
    "cl" to ("Chile" to "español de Chile"),
    "caribe" to ("Caribe" to "español del Caribe"),
    "neutro" to ("Otra o neutra" to "español general"),
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val estadoPrueba = AlmacenSeguro.evaluarPrueba(this, BuildConfig.DIAS_PRUEBA)
        val base = MotorDetectame.cargarBase(this)
        setContent {
            if (estadoPrueba.caducada) {
                PantallaPruebaCaducada(onCerrar = { finish() })
            } else {
                DetectameApp(base, estadoPrueba)
            }
        }
    }
}

@Composable
private fun PantallaPruebaCaducada(onCerrar: () -> Unit) {
    val esquema = lightColorScheme(
        primary = Marfil,
        onPrimary = FondoMesa,
        secondary = OroViejo,
        background = FondoMesa,
        surface = PliegoFondo,
        onBackground = Marfil,
        onSurface = Marfil,
    )
    MaterialTheme(colorScheme = esquema) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(FondoMesa)
                .padding(24.dp),
            contentAlignment = Alignment.Center,
        ) {
            Surface(
                color = PliegoFondo,
                shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, OroViejo),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(
                    modifier = Modifier.padding(24.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Text(
                        "BUENA LETRA · DETECTAME",
                        color = OroViejo,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        "Tu semana de prueba ha terminado",
                        fontFamily = FontFamily.Serif,
                        fontSize = 26.sp,
                        color = Marfil,
                    )
                    Text(
                        "Gracias por probar Detectame durante estos 7 días. Tu opinión nos ayuda a pulir cada detalle antes del lanzamiento. Escribe al autor para contarnos qué te ha parecido o solicitar la versión completa.",
                        color = TextoTenue,
                        fontSize = 14.sp,
                        lineHeight = 22.sp,
                    )
                    Button(
                        onClick = onCerrar,
                        colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                        shape = RoundedCornerShape(8.dp),
                    ) {
                        Text("Cerrar", fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }
    }
}

@Composable
private fun DetectameApp(
    base: BaseMovil,
    estadoPrueba: AlmacenSeguro.EstadoPrueba = AlmacenSeguro.EstadoPrueba(false, false, 0),
) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("detectame_prefs", Context.MODE_PRIVATE) }
    var sinConexion by remember { mutableStateOf(prefs.getBoolean("sin_conexion", false)) }
    var variedad by remember { mutableStateOf(prefs.getString("variedad", "es") ?: "es") }
    var claveClaude by remember { mutableStateOf(AlmacenSeguro.leerClave(context)) }
    var miEstilo by remember {
        mutableStateOf(prefs.getStringSet("mi_estilo", emptySet())?.toSet() ?: emptySet())
    }
    var librosPropios by remember { mutableStateOf(MotorDetectame.cargarLibrosPropios(context)) }
    var pestana by remember { mutableIntStateOf(0) }
    var mostrarPortada by remember { mutableStateOf(true) }

    fun cambiarSinConexion(nuevo: Boolean) {
        sinConexion = nuevo
        prefs.edit().putBoolean("sin_conexion", nuevo).apply()
    }

    fun alternarMiEstilo(rasgoId: String) {
        val nuevo = if (rasgoId in miEstilo) miEstilo - rasgoId else miEstilo + rasgoId
        miEstilo = nuevo
        prefs.edit().putStringSet("mi_estilo", nuevo).apply()
    }

    val esquema = lightColorScheme(
        primary = Marfil,
        onPrimary = FondoMesa,
        secondary = OroViejo,
        background = FondoMesa,
        surface = PliegoFondo,
        onBackground = Marfil,
        onSurface = Marfil,
    )

    MaterialTheme(colorScheme = esquema) {
        if (mostrarPortada) {
            PantallaPortada(
                estadoPrueba = estadoPrueba,
                sinConexion = sinConexion,
                onAlternarConexion = { cambiarSinConexion(!sinConexion) },
                onElegirPestana = { idx ->
                    pestana = idx
                    mostrarPortada = false
                },
            )
            return@MaterialTheme
        }
        Scaffold(
            containerColor = FondoMesa,
            bottomBar = {
                NavigationBar(containerColor = BarraOscura, tonalElevation = 0.dp) {
                    val items = listOf("Corrector", "Juez", "Rasgos", "Ajustes")
                    items.forEachIndexed { idx, titulo ->
                        NavigationBarItem(
                            selected = pestana == idx,
                            onClick = { pestana = idx },
                            icon = {
                                Box(
                                    modifier = Modifier
                                        .size(8.dp)
                                        .clip(CircleShape)
                                        .background(if (pestana == idx) OroViejo else BordeSutil),
                                )
                            },
                            label = {
                                Text(
                                    titulo,
                                    fontSize = 12.sp,
                                    fontWeight = if (pestana == idx) FontWeight.SemiBold else FontWeight.Normal,
                                )
                            },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = OroViejo,
                                selectedTextColor = Marfil,
                                unselectedIconColor = TextoTenue,
                                unselectedTextColor = TextoTenue,
                                indicatorColor = OroSuave,
                            ),
                        )
                    }
                }
            },
        ) { padding ->
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .background(FondoMesa)
                    .padding(padding),
            ) {
                if (estadoPrueba.esPrueba) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(OroSuave)
                            .padding(horizontal = 16.dp, vertical = 7.dp),
                    ) {
                        val txtDias = if (estadoPrueba.diasRestantes == 1) "Último día de prueba" else "Quedan ${estadoPrueba.diasRestantes} días de prueba"
                        Text(
                            "Edición de prueba (100 % funcional) · $txtDias",
                            color = OroViejo,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Medium,
                        )
                    }
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(BarraOscura)
                        .padding(horizontal = 14.dp, vertical = 6.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    TextButton(
                        onClick = { mostrarPortada = true },
                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 2.dp),
                    ) {
                        Text("← Inicio", color = TextoTenue, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                    }
                    Surface(
                        color = if (sinConexion) AmbarFondo else PliegoFondo,
                        shape = RoundedCornerShape(20.dp),
                        border = BorderStroke(1.dp, if (sinConexion) Ambar else BordeSutil),
                        modifier = Modifier.clickable { cambiarSinConexion(!sinConexion) },
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(7.dp)
                                    .clip(CircleShape)
                                    .background(if (sinConexion) Ambar else Esmeralda),
                            )
                            Text(
                                if (sinConexion) "Sin conexión" else "En línea",
                                color = if (sinConexion) Ambar else Marfil,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Medium,
                            )
                        }
                    }
                }
                HorizontalDivider(color = BordeSutil)
                if (sinConexion) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(AmbarFondo)
                            .padding(horizontal = 16.dp, vertical = 8.dp),
                    ) {
                        Text(
                            "Trabajas sin conexión: ningún texto sale de tu teléfono.",
                            color = Ambar,
                            fontSize = 13.sp,
                        )
                    }
                }
                when (pestana) {
                    0 -> PantallaAnalisis(
                        modo = "corrector",
                        base = base,
                        librosPropios = librosPropios,
                        miEstilo = miEstilo,
                        onMarcarMiEstilo = { alternarMiEstilo(it) },
                        sinConexion = sinConexion,
                        claveClaude = claveClaude,
                        variedadDescripcion = VARIEDADES.firstOrNull { it.first == variedad }?.second?.second
                            ?: "español de España",
                    )
                    1 -> PantallaJuez(
                        base = base,
                        librosPropios = librosPropios,
                        sinConexion = sinConexion,
                    )
                    2 -> PantallaRasgos(
                        base = base,
                        miEstilo = miEstilo,
                        onAlternarEstilo = { alternarMiEstilo(it) },
                    )
                    else -> PantallaAjustes(
                        base = base,
                        sinConexion = sinConexion,
                        onSinConexion = {
                            sinConexion = it
                            prefs.edit().putBoolean("sin_conexion", it).apply()
                        },
                        variedad = variedad,
                        onVariedad = {
                            variedad = it
                            prefs.edit().putString("variedad", it).apply()
                        },
                        miEstilo = miEstilo,
                        onQuitarEstilo = { alternarMiEstilo(it) },
                        onLimpiarEstilo = {
                            miEstilo = emptySet()
                            prefs.edit().remove("mi_estilo").apply()
                        },
                        librosPropios = librosPropios,
                        onAnadirLibro = { nuevo ->
                            val actualizados = librosPropios + nuevo
                            librosPropios = actualizados
                            MotorDetectame.guardarLibrosPropios(context, actualizados)
                        },
                        onBorrarLibro = { id ->
                            val actualizados = librosPropios.filterNot { it.id == id }
                            librosPropios = actualizados
                            MotorDetectame.guardarLibrosPropios(context, actualizados)
                        },
                        claveClaude = claveClaude,
                        onGuardarClave = {
                            claveClaude = it
                            AlmacenSeguro.guardarClave(context, it)
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun PantallaPortada(
    estadoPrueba: AlmacenSeguro.EstadoPrueba,
    sinConexion: Boolean,
    onAlternarConexion: () -> Unit,
    onElegirPestana: (Int) -> Unit,
) {
    Scaffold(containerColor = FondoMesa) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(FondoMesa)
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 18.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Image(
                        painter = painterResource(id = R.drawable.ic_launcher_brand),
                        contentDescription = "Detectame",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier
                            .size(36.dp)
                            .clip(RoundedCornerShape(10.dp)),
                    )
                    Column {
                        Text("Detectame", color = Marfil, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                        Text("v${BuildConfig.VERSION_NAME}", color = TextoTenue, fontSize = 11.sp)
                    }
                }
                Surface(
                    color = if (sinConexion) AmbarFondo else PliegoFondo,
                    shape = RoundedCornerShape(20.dp),
                    border = BorderStroke(1.dp, if (sinConexion) Ambar else BordeSutil),
                    modifier = Modifier.clickable { onAlternarConexion() },
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(7.dp)
                                .clip(CircleShape)
                                .background(if (sinConexion) Ambar else Esmeralda),
                        )
                        Text(
                            if (sinConexion) "Sin conexión" else "En línea",
                            color = if (sinConexion) Ambar else Marfil,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Medium,
                        )
                    }
                }
            }

            if (estadoPrueba.esPrueba) {
                Surface(
                    color = OroSuave,
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, OroViejo),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    val txtDias = if (estadoPrueba.diasRestantes == 1) "Último día de prueba" else "Quedan ${estadoPrueba.diasRestantes} días de prueba"
                    Text(
                        "Edición de prueba (100 % funcional) · $txtDias",
                        color = OroViejo,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                    )
                }
            }

            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(
                    "¿Qué quieres hacer hoy?",
                    fontFamily = FontFamily.Serif,
                    fontSize = 26.sp,
                    color = Marfil,
                )
                Text(
                    "Elige tu mesa de trabajo. Todo el análisis funciona en local y sin conexión.",
                    color = TextoTenue,
                    fontSize = 14.sp,
                    lineHeight = 20.sp,
                )
            }

            Surface(
                color = PliegoFondo,
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, BordeSutil),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onElegirPestana(0) },
            ) {
                Column(modifier = Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Box(modifier = Modifier.size(8.dp).clip(CircleShape).background(OroViejo))
                        Text("Para tu propio texto", color = OroViejo, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    }
                    Text("Corrector", fontFamily = FontFamily.Serif, fontSize = 22.sp, color = Marfil)
                    Text(
                        "Revisa tu manuscrito, localiza pasajes que suenan mecánicos, detecta tus muletillas y copia consultas listas para tu IA sin claves API.",
                        color = TextoTenue,
                        fontSize = 13.sp,
                        lineHeight = 19.sp,
                    )
                    Button(
                        onClick = { onElegirPestana(0) },
                        colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier.padding(top = 4.dp),
                    ) {
                        Text("Entrar en Corrector", fontWeight = FontWeight.SemiBold)
                    }
                }
            }

            Surface(
                color = PliegoFondo,
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, BordeSutil),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onElegirPestana(1) },
            ) {
                Column(modifier = Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Box(modifier = Modifier.size(8.dp).clip(CircleShape).background(Marfil))
                        Text("Para textos ajenos o concursos", color = TextoTenue, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    }
                    Text("Juez", fontFamily = FontFamily.Serif, fontSize = 22.sp, color = Marfil)
                    Text(
                        "Emite un dictamen de autoría con margen de error, analiza lotes de varios archivos a la vez y exporta actas en PDF o CSV.",
                        color = TextoTenue,
                        fontSize = 13.sp,
                        lineHeight = 19.sp,
                    )
                    OutlinedButton(
                        onClick = { onElegirPestana(1) },
                        border = BorderStroke(1.dp, Marfil),
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier.padding(top = 4.dp),
                    ) {
                        Text("Entrar en Juez", color = Marfil, fontWeight = FontWeight.SemiBold)
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                TextButton(onClick = { onElegirPestana(2) }) {
                    Text("Ver rasgos", color = TextoTenue, fontSize = 13.sp)
                }
                TextButton(onClick = { onElegirPestana(3) }) {
                    Text("Ajustes y actualizaciones", color = TextoTenue, fontSize = 13.sp)
                }
            }
        }
    }
}

@Composable
private fun CabeceraGabinete(titulo: String, subtitulo: String) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 4.dp, bottom = 6.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Box(
                modifier = Modifier
                    .size(8.dp)
                    .clip(CircleShape)
                    .background(OroViejo),
            )
            Text(
                titulo.uppercase(),
                fontSize = 20.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 1.2.sp,
                color = Marfil,
            )
        }
        Spacer(Modifier.height(4.dp))
        Text(
            subtitulo,
            fontSize = 13.sp,
            color = TextoTenue,
            maxLines = 2,
        )
        Spacer(Modifier.height(10.dp))
        HorizontalDivider(color = BordeSutil)
    }
}

@Composable
private fun PantallaJuez(
    base: BaseMovil,
    librosPropios: List<LibroPropio>,
    sinConexion: Boolean,
) {
    var submodo by remember { mutableIntStateOf(0) } // 0 = Un texto, 1 = Varios archivos (lote)
    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            listOf("Un texto", "Varios archivos (lote)").forEachIndexed { idx, label ->
                val activo = submodo == idx
                Surface(
                    color = if (activo) OroSuave else PliegoFondo,
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, if (activo) OroViejo else BordeSutil),
                    modifier = Modifier.weight(1f).clickable { submodo = idx },
                ) {
                    Text(
                        label,
                        color = if (activo) Marfil else TextoTenue,
                        fontSize = 13.sp,
                        fontWeight = if (activo) FontWeight.SemiBold else FontWeight.Normal,
                        modifier = Modifier.padding(vertical = 10.dp, horizontal = 12.dp),
                    )
                }
            }
        }
        if (submodo == 0) {
            PantallaAnalisis(
                modo = "juez",
                base = base,
                librosPropios = librosPropios,
                miEstilo = emptySet(),
                onMarcarMiEstilo = {},
                sinConexion = sinConexion,
                claveClaude = "",
                variedadDescripcion = "",
            )
        } else {
            PantallaJuezLote(base = base, librosPropios = librosPropios)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PantallaJuezLote(base: BaseMovil, librosPropios: List<LibroPropio>) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var procesando by remember { mutableStateOf(false) }
    var progresoTexto by remember { mutableStateOf("") }
    var errorLote by remember { mutableStateOf<String?>(null) }
    var itemsLote by remember { mutableStateOf<List<ItemLote>>(emptyList()) }
    var seleccionado by remember { mutableStateOf<ItemLote?>(null) }
    var detallesAbiertos by remember { mutableStateOf(false) }

    val selectorMultiple = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments(),
    ) { uris ->
        if (uris.isNotEmpty()) {
            procesando = true
            errorLote = null
            seleccionado = null
            scope.launch {
                val resultados = mutableListOf<ItemLote>()
                val fallos = mutableListOf<String>()
                withContext(Dispatchers.IO) {
                    uris.forEachIndexed { idx, uri ->
                        val nombre = runCatching { LectorArchivos.nombreArchivo(context, uri) }.getOrElse { "archivo_${idx + 1}" }
                        withContext(Dispatchers.Main) {
                            progresoTexto = "Analizando ${idx + 1} de ${uris.size}: $nombre…"
                        }
                        runCatching {
                            val contenido = LectorArchivos.leerTexto(context, uri)
                            val res = MotorDetectame.analizar(contenido, base, nombre, librosPropios)
                            resultados.add(ItemLote(nombre = nombre, resultado = res))
                        }.onFailure {
                            fallos.add("$nombre (${it.message ?: "error de lectura"})")
                        }
                    }
                }
                itemsLote = MotorDetectame.detectarDuplicadosLote(resultados)
                if (fallos.isNotEmpty()) {
                    errorLote = "No se pudieron leer: ${fallos.joinToString(", ")}"
                }
                procesando = false
                progresoTexto = ""
            }
        }
    }

    if (seleccionado != null) {
        val item = seleccionado!!
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    OutlinedButton(
                        onClick = { seleccionado = null; detallesAbiertos = false },
                        border = BorderStroke(1.dp, BordeSutil),
                    ) {
                        Text("← Volver al lote", color = Marfil, fontSize = 13.sp)
                    }
                    Button(
                        onClick = {
                            runCatching { ExportadorArchivos.compartirPdfInforme(context, item.resultado, paraAutor = true) }
                                .onFailure { Toast.makeText(context, it.message, Toast.LENGTH_SHORT).show() }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                        shape = RoundedCornerShape(8.dp),
                    ) {
                        Text("PDF autor", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                    }
                }
            }
            item {
                Text(item.nombre, fontFamily = FontFamily.Serif, fontSize = 21.sp, color = Marfil)
                if (item.duplicadoDe != null) {
                    Text(
                        "Aviso: mismo texto que «${item.duplicadoDe}».",
                        color = LacreRojo,
                        fontSize = 13.sp,
                        modifier = Modifier.padding(top = 4.dp),
                    )
                }
            }
            item {
                TarjetaVeredicto(
                    res = item.resultado,
                    abierto = detallesAbiertos,
                    onToggleDetalles = { detallesAbiertos = !detallesAbiertos },
                )
            }
            items(item.resultado.marcas) { m ->
                Surface(
                    color = PliegoFondo,
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, BordeSutil),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text("«${m.cita}»", fontFamily = FontFamily.Serif, fontSize = 15.sp, color = Marfil)
                        Text(m.rasgoNombre, color = if (m.intensidad >= 3) LacreRojo else OroViejo, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                        Text(m.explicacion, color = TextoTenue, fontSize = 13.sp)
                    }
                }
            }
        }
        return
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            CabeceraGabinete(
                titulo = "Cribado por lotes",
                subtitulo = "Elige varios manuscritos a la vez, detecta repetidos y exporta el acta en CSV.",
            )
        }
        item {
            Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "Selecciona varios archivos .docx, .txt o .md en tu teléfono. Se analizan en local y se ordenan de mayor a menor señal de IA.",
                        color = TextoTenue,
                        fontSize = 13.sp,
                    )
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Button(
                            onClick = { selectorMultiple.launch(arrayOf("*/*")) },
                            enabled = !procesando,
                            colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                            shape = RoundedCornerShape(8.dp),
                        ) {
                            Text("Elegir archivos", fontWeight = FontWeight.SemiBold)
                        }
                        if (itemsLote.isNotEmpty()) {
                            OutlinedButton(
                                onClick = {
                                    runCatching { ExportadorArchivos.compartirCsvLote(context, itemsLote) }
                                        .onFailure { Toast.makeText(context, it.message, Toast.LENGTH_SHORT).show() }
                                },
                                border = BorderStroke(1.dp, OroViejo),
                            ) {
                                Text("Exportar CSV", color = Marfil, fontSize = 13.sp)
                            }
                        }
                    }
                    if (procesando) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = OroViejo)
                            Text(progresoTexto, color = Marfil, fontSize = 13.sp)
                        }
                    }
                    if (errorLote != null) {
                        Text(errorLote!!, color = LacreRojo, fontSize = 12.sp)
                    }
                }
            }
        }
        if (itemsLote.isNotEmpty()) {
            item {
                val repetidos = itemsLote.count { it.duplicadoDe != null }
                Text(
                    "Resultados (${itemsLote.size} archivos${if (repetidos > 0) " · $repetidos repetidos" else ""})",
                    fontFamily = FontFamily.Serif,
                    fontSize = 20.sp,
                    color = Marfil,
                )
            }
            items(itemsLote) { item ->
                val r = item.resultado
                val colorNivel = when (r.nivel) {
                    "alto" -> LacreRojo
                    "bajo" -> Esmeralda
                    else -> Ambar
                }
                Surface(
                    color = PliegoFondo,
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, if (item.duplicadoDe != null) LacreRojo else BordeSutil),
                    modifier = Modifier.fillMaxWidth().clickable { seleccionado = item },
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            Text(item.nombre, color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text("${r.etiqueta} · ${MotorDetectame.formatearNumero(r.palabras)} pal. · ±${r.margenError} %", color = TextoTenue, fontSize = 12.sp)
                            if (item.duplicadoDe != null) {
                                Text("Repetido de: ${item.duplicadoDe}", color = LacreRojo, fontSize = 12.sp)
                            }
                        }
                        Spacer(Modifier.width(10.dp))
                        Text("${r.porcentajeIa} %", fontFamily = FontFamily.Serif, fontSize = 24.sp, color = colorNivel)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PantallaAnalisis(
    modo: String,
    base: BaseMovil,
    librosPropios: List<LibroPropio>,
    miEstilo: Set<String>,
    onMarcarMiEstilo: (String) -> Unit,
    sinConexion: Boolean,
    claveClaude: String,
    variedadDescripcion: String,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var texto by remember(modo) { mutableStateOf("") }
    var nombreArchivo by remember(modo) { mutableStateOf("") }
    var palabrasCargadas by remember(modo) { mutableIntStateOf(0) }
    var errorArchivo by remember(modo) { mutableStateOf<String?>(null) }
    var estadoCarga by remember(modo) { mutableStateOf<String?>(null) }
    val cargando = estadoCarga != null
    var resultado by remember(modo) { mutableStateOf<ResultadoAnalisis?>(null) }
    var marcaElegida by remember(modo) { mutableStateOf<MarcaTexto?>(null) }
    var marcaFocada by remember(modo) { mutableStateOf<MarcaTexto?>(null) }
    var detallesAbiertos by remember(modo) { mutableStateOf(false) }
    var pestanaResultado by remember(modo) { mutableIntStateOf(0) } // 0 = Pasajes, 1 = Manuscrito, 2 = Estilo (solo corrector)
    var paginaManuscrito by remember(modo) { mutableIntStateOf(0) }
    var sesiones by remember(modo) { mutableStateOf(SesionesMovil.listar(context, modo)) }
    var informeEstilo by remember(modo) { mutableStateOf<InformeEstiloAutor?>(null) }
    var propuestas by remember(modo) { mutableStateOf<List<String>>(emptyList()) }
    var cargandoPropuestas by remember(modo) { mutableStateOf(false) }
    var errorPropuestas by remember(modo) { mutableStateOf<String?>(null) }
    val listState = rememberLazyListState()

    val selectorArchivo = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            estadoCarga = "Leyendo archivo… Espera unos segundos."
            errorArchivo = null
            scope.launch {
                val carga = withContext(Dispatchers.IO) {
                    runCatching {
                        val nombre = LectorArchivos.nombreArchivo(context, uri)
                        val contenido = LectorArchivos.leerTexto(context, uri)
                        val pals = MotorDetectame.contarPalabras(contenido)
                        Triple(nombre, contenido, pals)
                    }
                }
                carga.onSuccess { (nombre, contenido, pals) ->
                    nombreArchivo = nombre
                    texto = contenido
                    palabrasCargadas = pals
                    resultado = null
                }.onFailure { e ->
                    errorArchivo = e.message ?: "No se ha podido leer el archivo."
                }
                estadoCarga = null
            }
        }
    }

    if (resultado == null) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            CabeceraGabinete(
                titulo = if (modo == "corrector") "Corrector" else "Juez",
                subtitulo = if (modo == "corrector") {
                    "Marca lo que suena a máquina y explica por qué con cifras."
                } else {
                    "Dictamen para textos ajenos, listo para exportar en PDF."
                },
            )
            if (modo == "juez") {
                Surface(
                    color = AmbarFondo,
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, BordeSutil),
                ) {
                    Text(
                        "Para uso literario y editorial. No es una prueba concluyente ni sirve para sanciones académicas.",
                        color = Marfil,
                        fontSize = 13.sp,
                        modifier = Modifier.padding(12.dp),
                    )
                }
            }

            Surface(
                color = PliegoFondo,
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, BordeSutil),
            ) {
                Column {
                    Box(modifier = Modifier.fillMaxWidth().height(2.dp).background(OroViejo))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(PliegoAlto)
                            .padding(horizontal = 14.dp, vertical = 10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            if (nombreArchivo.isNotEmpty()) nombreArchivo else "Manuscrito",
                            color = if (nombreArchivo.isNotEmpty()) Marfil else TextoTenue,
                            fontSize = 13.sp,
                            fontWeight = if (nombreArchivo.isNotEmpty()) FontWeight.Medium else FontWeight.Normal,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        Spacer(Modifier.width(8.dp))
                        OutlinedButton(
                            onClick = { selectorArchivo.launch(arrayOf("*/*")) },
                            enabled = !cargando,
                            border = BorderStroke(1.dp, BordeSutil),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                        ) {
                            if (cargando && estadoCarga?.startsWith("Leyendo") == true) {
                                CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = OroViejo)
                                Spacer(Modifier.width(6.dp))
                                Text("Leyendo…", color = OroViejo, fontSize = 13.sp)
                            } else {
                                Text(
                                    if (nombreArchivo.isNotEmpty()) "Cambiar" else "Subir archivo",
                                    color = Marfil,
                                    fontSize = 13.sp,
                                )
                            }
                        }
                    }

                    if (estadoCarga != null) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(OroSuave)
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = OroViejo)
                            Text(estadoCarga!!, color = Marfil, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                        }
                        HorizontalDivider(color = BordeSutil)
                    }

                    if (nombreArchivo.isNotEmpty()) {
                        // Ficha limpia para libros cargados: sin volcar 200.000 caracteres en un campo editable
                        Column(
                            modifier = Modifier.fillMaxWidth().padding(16.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text(
                                "Archivo cargado y listo para analizar",
                                color = Esmeralda,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.Medium,
                            )
                            Text(
                                "${MotorDetectame.formatearNumero(palabrasCargadas)} palabras · ${nombreArchivo}",
                                color = Marfil,
                                fontFamily = FontFamily.Serif,
                                fontSize = 16.sp,
                            )
                            Text(
                                "«${texto.trim().take(180).replace("\n", " ")}…»",
                                color = TextoTenue,
                                fontFamily = FontFamily.Serif,
                                fontSize = 13.sp,
                                maxLines = 3,
                                overflow = TextOverflow.Ellipsis,
                            )
                            TextButton(
                                onClick = { nombreArchivo = ""; texto = ""; palabrasCargadas = 0 },
                                contentPadding = PaddingValues(0.dp),
                            ) {
                                Text("Quitar archivo y pegar texto a mano", color = TextoTenue, fontSize = 12.sp)
                            }
                        }
                    } else {
                        OutlinedTextField(
                            value = texto,
                            onValueChange = { texto = it; errorArchivo = null },
                            placeholder = {
                                Text(
                                    "Pega aquí tu texto o sube un .docx, .txt o .md…",
                                    fontFamily = FontFamily.Serif,
                                    color = TextoTenue,
                                )
                            },
                            textStyle = MaterialTheme.typography.bodyLarge.copy(
                                fontFamily = FontFamily.Serif,
                                fontSize = 16.sp,
                                lineHeight = 26.sp,
                                color = Marfil,
                            ),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = Color.Transparent,
                                unfocusedBorderColor = Color.Transparent,
                                focusedContainerColor = PliegoFondo,
                                unfocusedContainerColor = PliegoFondo,
                                cursorColor = OroViejo,
                            ),
                            minLines = 7,
                            maxLines = 11,
                            modifier = Modifier.fillMaxWidth().padding(4.dp),
                        )
                    }

                    HorizontalDivider(color = BordeSutil)
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(PliegoAlto)
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val totalLibros = base.obrasBase + librosPropios.size
                        Text(
                            "Local y gratis · $totalLibros libros",
                            color = TextoTenue,
                            fontSize = 12.sp,
                            modifier = Modifier.weight(1f),
                        )
                        Spacer(Modifier.width(8.dp))
                        Button(
                            onClick = {
                                if (texto.isBlank()) {
                                    errorArchivo = "Pega un texto o sube un archivo primero."
                                } else {
                                    estadoCarga = "Analizando manuscrito en local…"
                                    errorArchivo = null
                                    val copiaTexto = texto
                                    val copiaNombre = nombreArchivo
                                    scope.launch {
                                        val r = withContext(Dispatchers.Default) {
                                            MotorDetectame.analizar(copiaTexto, base, copiaNombre, librosPropios)
                                        }
                                        val est = if (modo == "corrector") {
                                            withContext(Dispatchers.Default) { EstiloAutorMovil.analizar(copiaTexto) }
                                        } else null
                                        sesiones = withContext(Dispatchers.IO) {
                                            SesionesMovil.guardar(context, modo, copiaNombre, r)
                                        }
                                        resultado = r
                                        informeEstilo = est
                                        marcaElegida = r.marcas.firstOrNull { modo != "corrector" || it.rasgoId !in miEstilo }
                                        propuestas = emptyList()
                                        errorPropuestas = null
                                        pestanaResultado = 0
                                        paginaManuscrito = 0
                                        estadoCarga = null
                                    }
                                }
                            },
                            enabled = !cargando,
                            colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                            shape = RoundedCornerShape(8.dp),
                        ) {
                            if (cargando) {
                                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = FondoMesa)
                                Spacer(Modifier.width(8.dp))
                            }
                            Text(
                                when {
                                    cargando -> "Analizando…"
                                    modo == "juez" -> "Emitir dictamen"
                                    else -> "Revisar mi texto"
                                },
                                fontWeight = FontWeight.SemiBold,
                            )
                        }
                    }
                }
            }
            if (errorArchivo != null) {
                Text(errorArchivo!!, color = LacreRojo, fontSize = 13.sp)
            }
            if (sesiones.isNotEmpty()) {
                Surface(
                    color = PliegoFondo,
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, BordeSutil),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text("Sesiones recientes", color = Marfil, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                        sesiones.take(6).forEach { s ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                                    Text(s.titulo, color = Marfil, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text("${s.fecha} · ${s.palabras} pal. · ${s.porcentajeTexto}", color = TextoTenue, fontSize = 12.sp)
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    OutlinedButton(
                                        onClick = {
                                            if (!cargando && s.texto.isNotBlank()) {
                                                texto = s.texto
                                                nombreArchivo = s.titulo
                                                palabrasCargadas = s.palabras
                                                estadoCarga = "Abriendo sesión guardada…"
                                                scope.launch {
                                                    val r = withContext(Dispatchers.Default) {
                                                        MotorDetectame.analizar(s.texto, base, s.titulo, librosPropios)
                                                    }
                                                    val est = if (modo == "corrector") {
                                                        withContext(Dispatchers.Default) { EstiloAutorMovil.analizar(s.texto) }
                                                    } else null
                                                    resultado = r
                                                    informeEstilo = est
                                                    marcaElegida = r.marcas.firstOrNull { modo != "corrector" || it.rasgoId !in miEstilo }
                                                    pestanaResultado = 0
                                                    paginaManuscrito = 0
                                                    estadoCarga = null
                                                }
                                            }
                                        },
                                        shape = RoundedCornerShape(8.dp),
                                        border = BorderStroke(1.dp, BordeSutil),
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                                    ) { Text("Abrir", color = Marfil, fontSize = 12.sp) }
                                    TextButton(
                                        onClick = {
                                            scope.launch {
                                                sesiones = withContext(Dispatchers.IO) { SesionesMovil.borrar(context, s.id, modo) }
                                            }
                                        },
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 4.dp),
                                    ) { Text("×", color = TextoTenue, fontSize = 14.sp) }
                                }
                            }
                        }
                    }
                }
            }
        }
        return
    }

    val res = resultado!!
    val marcasVisibles = if (modo == "corrector") {
        res.marcas.filterNot { it.rasgoId in miEstilo }
    } else {
        res.marcas
    }
    val ocultasEstilo = res.marcas.size - marcasVisibles.size
    val tamPagina = 3_500
    val totalPaginas = ((res.texto.length - 1) / tamPagina + 1).coerceAtLeast(1)
    val pagSegura = paginaManuscrito.coerceIn(0, totalPaginas - 1)
    val iniPag = pagSegura * tamPagina
    val finPag = (iniPag + tamPagina).coerceAtMost(res.texto.length)
    val parrafosPagina = remember(res.texto, iniPag, finPag) {
        val fragmento = res.texto.substring(iniPag, finPag)
        buildList {
            var pos = 0
            for (linea in fragmento.split("\n")) {
                val inicioAbs = iniPag + pos
                val finAbs = inicioAbs + linea.length
                if (linea.isNotBlank()) {
                    add(Triple(inicioAbs, finAbs, linea))
                }
                pos += linea.length + 1
            }
        }
    }

    LaunchedEffect(pestanaResultado, pagSegura, marcaFocada) {
        if (pestanaResultado == 1 && marcaFocada != null) {
            val target = marcaFocada!!
            val idxPar = parrafosPagina.indexOfFirst { (ini, fin, _) ->
                target.inicio < fin && target.fin > ini
            }
            if (idxPar >= 0) {
                // 0: botones, 1: veredicto, 2: pestañas, 3: controles página (si >1), luego párrafos
                val offset = if (totalPaginas > 1) 4 else 3
                listState.animateScrollToItem(offset + idxPar)
            } else {
                listState.animateScrollToItem(3)
            }
        }
    }

    LazyColumn(
        state = listState,
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedButton(
                    onClick = { resultado = null; marcaElegida = null },
                    border = BorderStroke(1.dp, BordeSutil),
                ) {
                    Text("Texto nuevo", color = Marfil, fontSize = 13.sp)
                }
                if (modo == "juez") {
                    OutlinedButton(
                        onClick = {
                            runCatching { ExportadorArchivos.compartirPdfInforme(context, res, paraAutor = true) }
                                .onFailure { Toast.makeText(context, it.message, Toast.LENGTH_SHORT).show() }
                        },
                        border = BorderStroke(1.dp, OroViejo),
                    ) {
                        Text("PDF autor", color = Marfil, fontSize = 13.sp)
                    }
                    Button(
                        onClick = {
                            runCatching { ExportadorArchivos.compartirPdfInforme(context, res, paraAutor = false) }
                                .onFailure { Toast.makeText(context, it.message, Toast.LENGTH_SHORT).show() }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                        shape = RoundedCornerShape(8.dp),
                    ) {
                        Text("Dictamen PDF", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                    }
                } else {
                    OutlinedButton(
                        onClick = {
                            runCatching { ExportadorArchivos.compartirPdfInforme(context, res, paraAutor = true) }
                                .onFailure { Toast.makeText(context, it.message, Toast.LENGTH_SHORT).show() }
                        },
                        border = BorderStroke(1.dp, OroViejo),
                    ) {
                        Text("Exportar PDF", color = Marfil, fontSize = 13.sp)
                    }
                }
            }
        }

        item {
            if (modo == "corrector") {
                val est = informeEstilo
                val numMul = (est?.expresionesRepetidas?.size ?: 0) + (est?.palabrasRepetidas?.size ?: 0)
                val numLin = (est?.adverbiosMente?.total ?: 0) + (est?.relleno?.total ?: 0) + (est?.etiquetasDialogo?.total ?: 0)
                Surface(
                    color = PliegoFondo,
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, BordeSutil),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Column {
                            Text(MotorDetectame.formatearNumero(res.palabras), color = Marfil, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                            Text("Palabras", color = TextoTenue, fontSize = 12.sp)
                        }
                        Column {
                            Text("${marcasVisibles.size}", color = Marfil, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                            Text("Pasajes", color = TextoTenue, fontSize = 12.sp)
                        }
                        Column {
                            Text("$numMul", color = OroViejo, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                            Text("Muletillas", color = TextoTenue, fontSize = 12.sp)
                        }
                        Column {
                            Text("$numLin", color = Marfil, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
                            Text("Línea", color = TextoTenue, fontSize = 12.sp)
                        }
                    }
                }
            } else {
                TarjetaVeredicto(
                    res = res,
                    abierto = detallesAbiertos,
                    onToggleDetalles = { detallesAbiertos = !detallesAbiertos },
                )
            }
        }

        // Selector de vista: Pasajes primero (sin scroll infinito) o Manuscrito paginado con barra rápida
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                val pestanas = if (modo == "corrector") {
                    listOf("Pasajes (${marcasVisibles.size})", "Manuscrito ($totalPaginas pág.)", "Estilo")
                } else {
                    listOf("Pasajes (${marcasVisibles.size})", "Manuscrito ($totalPaginas pág.)")
                }
                pestanas.forEachIndexed { idx, label ->
                    val activo = pestanaResultado == idx
                    Surface(
                        color = if (activo) OroSuave else PliegoFondo,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, if (activo) OroViejo else BordeSutil),
                        modifier = Modifier.weight(1f).clickable { pestanaResultado = idx },
                    ) {
                        Text(
                            label,
                            color = if (activo) Marfil else TextoTenue,
                            fontSize = 13.sp,
                            fontWeight = if (activo) FontWeight.SemiBold else FontWeight.Normal,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(vertical = 10.dp, horizontal = 12.dp),
                        )
                    }
                }
            }
        }

        if (pestanaResultado == 2 && modo == "corrector") {
            val est = informeEstilo
            item {
                Text(
                    "Solo estilo literario (100 % local). No altera el porcentaje de IA ni el veredicto.",
                    color = TextoTenue,
                    fontSize = 12.sp,
                )
            }
            if (est != null) {
                item {
                    BloqueEstiloMovil(
                        titulo = "Tus muletillas (expresiones)",
                        resumen = "${est.expresionesRepetidas.size} repetidas",
                        elementos = est.expresionesRepetidas,
                        vacio = "No destacan expresiones repetidas.",
                    )
                }
                item {
                    BloqueEstiloMovil(
                        titulo = "Palabras más repetidas",
                        resumen = "${est.palabrasRepetidas.size} repetidas",
                        elementos = est.palabrasRepetidas,
                        vacio = "No destacan palabras repetidas por encima de lo habitual.",
                    )
                }
                item {
                    BloqueEstiloMovil(
                        titulo = "Adverbios en «-mente»",
                        resumen = "${est.adverbiosMente.total} (${est.adverbiosMente.porMil}/1000)",
                        elementos = est.adverbiosMente.top,
                        vacio = "Sin adverbios en «-mente».",
                    )
                }
                item {
                    BloqueEstiloMovil(
                        titulo = "Palabras y giros de relleno",
                        resumen = "${est.relleno.total} (${est.relleno.porMil}/1000)",
                        elementos = est.relleno.top,
                        vacio = "Sin giros de relleno frecuentes.",
                    )
                }
                item {
                    BloqueEstiloMovil(
                        titulo = "Etiquetas de diálogo cargadas",
                        resumen = "${est.etiquetasDialogo.total}",
                        elementos = est.etiquetasDialogo.top,
                        vacio = "Sin etiquetas tipo «dijo sonriendo».",
                    )
                }
            }
        } else if (pestanaResultado == 1) {
            if (totalPaginas > 1) {
                item {
                    Surface(
                        color = PliegoAlto,
                        shape = RoundedCornerShape(14.dp),
                        border = BorderStroke(1.dp, BordeSutil),
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp, vertical = 10.dp),
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    "Página ${pagSegura + 1} de $totalPaginas",
                                    color = Marfil,
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.Medium,
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    OutlinedButton(
                                        onClick = { if (pagSegura > 0) { paginaManuscrito = pagSegura - 1; marcaFocada = null } },
                                        enabled = pagSegura > 0,
                                        border = BorderStroke(1.dp, BordeSutil),
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                                    ) {
                                        Text("← Ant.", color = Marfil, fontSize = 12.sp)
                                    }
                                    OutlinedButton(
                                        onClick = { if (pagSegura < totalPaginas - 1) { paginaManuscrito = pagSegura + 1; marcaFocada = null } },
                                        enabled = pagSegura < totalPaginas - 1,
                                        border = BorderStroke(1.dp, BordeSutil),
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                                    ) {
                                        Text("Sig. →", color = Marfil, fontSize = 12.sp)
                                    }
                                }
                            }
                            Slider(
                                value = pagSegura.toFloat(),
                                onValueChange = { paginaManuscrito = it.toInt().coerceIn(0, totalPaginas - 1); marcaFocada = null },
                                valueRange = 0f..(totalPaginas - 1).toFloat(),
                                colors = SliderDefaults.colors(
                                    thumbColor = OroViejo,
                                    activeTrackColor = OroViejo,
                                    inactiveTrackColor = BordeSutil,
                                ),
                            )
                        }
                    }
                }
            }

            items(parrafosPagina) { (iniPar, finPar, textoPar) ->
                val esFocado = marcaFocada != null && marcaFocada!!.inicio < finPar && marcaFocada!!.fin > iniPar
                Surface(
                    color = if (esFocado) OroSuave else PliegoFondo,
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(if (esFocado) 1.5.dp else 1.dp, if (esFocado) OroViejo else BordeSutil),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (esFocado) {
                            Text(
                                "Pasaje seleccionado · ${marcaFocada!!.rasgoNombre}",
                                color = OroViejo,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                            )
                        }
                        val anotado = remember(textoPar, iniPar, marcasVisibles) {
                            buildAnnotatedString {
                                append(textoPar)
                                for (m in marcasVisibles) {
                                    if (m.fin <= iniPar || m.inicio >= finPar) continue
                                    val s = (m.inicio - iniPar).coerceIn(0, textoPar.length)
                                    val e = (m.fin - iniPar).coerceIn(0, textoPar.length)
                                    if (e <= s) continue
                                    val fondo = when (m.intensidad) {
                                        3 -> LacreFondo
                                        2 -> AmbarFondo
                                        else -> OroSuave
                                    }
                                    addStyle(
                                        SpanStyle(background = fondo, textDecoration = TextDecoration.Underline),
                                        start = s,
                                        end = e,
                                    )
                                }
                            }
                        }
                        Text(
                            text = anotado,
                            fontFamily = FontFamily.Serif,
                            fontSize = 16.sp,
                            lineHeight = 27.sp,
                            color = Marfil,
                        )
                    }
                }
            }
        } else {
            if (ocultasEstilo > 0) {
                item {
                    Text(
                        "Se han ocultado $ocultasEstilo señales marcadas como «Mi estilo» (sin alterar las cifras). Puedes cambiarlo en Ajustes.",
                        color = TextoTenue,
                        fontSize = 12.sp,
                    )
                }
            }

            if (marcasVisibles.isEmpty()) {
                item {
                    Surface(
                        color = PliegoFondo,
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, BordeSutil),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(
                            "No se han encontrado pasajes concretos que señalar en este manuscrito.",
                            color = TextoTenue,
                            fontSize = 14.sp,
                            modifier = Modifier.padding(16.dp),
                        )
                    }
                }
            } else {
                items(marcasVisibles) { m ->
                    val elegida = marcaElegida == m
                    Surface(
                        color = if (elegida) PliegoAlto else PliegoFondo,
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, if (elegida) OroViejo else BordeSutil),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable {
                                marcaElegida = m
                                propuestas = emptyList()
                                errorPropuestas = null
                            },
                    ) {
                        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text("«${m.cita}»", fontFamily = FontFamily.Serif, fontSize = 15.sp, color = Marfil)
                            Text(
                                m.rasgoNombre,
                                color = if (m.intensidad >= 3) LacreRojo else OroViejo,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.Medium,
                            )
                            Text(m.explicacion, color = TextoTenue, fontSize = 13.sp)

                            if (elegida) {
                                Spacer(Modifier.height(4.dp))
                                FlowRow(
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    verticalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    OutlinedButton(
                                        onClick = {
                                            marcaFocada = m
                                            paginaManuscrito = (m.inicio / tamPagina).coerceIn(0, totalPaginas - 1)
                                            pestanaResultado = 1
                                        },
                                        border = BorderStroke(1.dp, BordeSutil),
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                                    ) {
                                        Text("Ver en el texto", color = Marfil, fontSize = 12.sp)
                                    }
                                    if (modo == "corrector") {
                                        OutlinedButton(
                                            onClick = { onMarcarMiEstilo(m.rasgoId) },
                                            border = BorderStroke(1.dp, BordeSutil),
                                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                                        ) {
                                            Text("Esto es mi estilo", color = TextoTenue, fontSize = 12.sp)
                                        }
                                        Button(
                                            onClick = {
                                                val consulta = buildString {
                                                    appendLine("Eres editor literario de $variedadDescripcion. Reescribe este pasaje para que suene más natural y humano, manteniendo mi voz y sentido original.")
                                                    appendLine()
                                                    appendLine("Motivo señalado: ${m.rasgoNombre}. ${m.explicacion}")
                                                    appendLine()
                                                    appendLine("Pasaje:")
                                                    appendLine("«${m.cita}»")
                                                    appendLine()
                                                    append("Dame 3 propuestas breves y distintas, sin clichés ni florituras.")
                                                }
                                                val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                                cm.setPrimaryClip(ClipData.newPlainText("Consulta Detectame", consulta))
                                                Toast.makeText(context, "Consulta copiada. Pégala en Claude, ChatGPT o Gemini.", Toast.LENGTH_LONG).show()
                                            },
                                            colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                                            shape = RoundedCornerShape(8.dp),
                                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                                        ) {
                                            Text("Copiar consulta para tu IA (sin API)", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                                        }
                                        if (!sinConexion && claveClaude.isNotBlank()) {
                                            OutlinedButton(
                                                onClick = {
                                                    cargandoPropuestas = true
                                                    errorPropuestas = null
                                                    scope.launch {
                                                        runCatching {
                                                            ClienteClaude.proponerReescrituras(
                                                                claveClaude, m.cita, "${m.rasgoNombre}. ${m.explicacion}", variedadDescripcion,
                                                            )
                                                        }.onSuccess { propuestas = it }
                                                            .onFailure { errorPropuestas = it.message }
                                                        cargandoPropuestas = false
                                                    }
                                                },
                                                enabled = !cargandoPropuestas,
                                                border = BorderStroke(1.dp, OroViejo),
                                                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                                            ) {
                                                if (cargandoPropuestas) {
                                                    CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = OroViejo)
                                                    Spacer(Modifier.width(6.dp))
                                                }
                                                Text("Propuestas aquí (API)", color = Marfil, fontSize = 12.sp)
                                            }
                                        }
                                    }
                                }
                                if (modo == "corrector") {
                                    if (!sinConexion) {
                                        FlowRow(
                                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                                            verticalArrangement = Arrangement.spacedBy(4.dp),
                                        ) {
                                            listOf(
                                                "Abrir Claude ↗" to "https://claude.ai/new",
                                                "Abrir ChatGPT ↗" to "https://chatgpt.com/",
                                                "Abrir Gemini ↗" to "https://gemini.google.com/app",
                                            ).forEach { (etiqueta, url) ->
                                                TextButton(
                                                    onClick = {
                                                        runCatching {
                                                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                                                        }
                                                    },
                                                    contentPadding = PaddingValues(horizontal = 6.dp, vertical = 2.dp),
                                                ) {
                                                    Text(etiqueta, color = OroViejo, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                                                }
                                            }
                                        }
                                    } else {
                                        Text("Sin conexión: puedes copiar la consulta y pegarla cuando te conectes.", color = TextoTenue, fontSize = 12.sp)
                                    }
                                    if (errorPropuestas != null) {
                                        Text(errorPropuestas!!, color = LacreRojo, fontSize = 12.sp)
                                    }
                                    propuestas.forEachIndexed { i, alt ->
                                        Surface(
                                            color = FondoMesa,
                                            shape = RoundedCornerShape(8.dp),
                                            border = BorderStroke(1.dp, BordeSutil),
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .padding(top = 4.dp)
                                                .clickable {
                                                    val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                                    cm.setPrimaryClip(ClipData.newPlainText("Propuesta Detectame", alt))
                                                    Toast.makeText(context, "Propuesta copiada", Toast.LENGTH_SHORT).show()
                                                },
                                        ) {
                                            Column(modifier = Modifier.padding(10.dp)) {
                                                Text("${i + 1}. $alt", fontFamily = FontFamily.Serif, fontSize = 14.sp, color = Marfil)
                                                Text("Toca para copiar", color = OroViejo, fontSize = 11.sp, modifier = Modifier.padding(top = 4.dp))
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TarjetaVeredicto(res: ResultadoAnalisis, abierto: Boolean, onToggleDetalles: () -> Unit) {
    val (colorEtiqueta, fondoEtiqueta) = when (res.nivel) {
        "alto" -> LacreRojo to LacreFondo
        "bajo" -> Esmeralda to EsmeraldaFondo
        else -> Ambar to AmbarFondo
    }
    Surface(
        color = PliegoFondo,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, BordeSutil),
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Surface(color = fondoEtiqueta, shape = RoundedCornerShape(999.dp)) {
                Text(
                    res.etiqueta,
                    color = colorEtiqueta,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                )
            }
            Row(verticalAlignment = Alignment.Bottom) {
                Text(
                    "${res.porcentajeIa} %",
                    fontFamily = FontFamily.Serif,
                    fontSize = 42.sp,
                    fontWeight = FontWeight.Medium,
                    color = if (res.nivel == "alto") LacreRojo else Marfil,
                )
                Spacer(Modifier.width(6.dp))
                Text(
                    "de IA · ±${res.margenError} %",
                    color = TextoTenue,
                    fontSize = 14.sp,
                    modifier = Modifier.padding(bottom = 8.dp),
                )
            }

            if (res.avisoLongitud != null) {
                Text(res.avisoLongitud, color = Ambar, fontSize = 12.sp)
            }

            Column {
                Box(modifier = Modifier.fillMaxWidth().height(16.dp), contentAlignment = Alignment.CenterStart) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(8.dp)
                            .clip(RoundedCornerShape(999.dp))
                            .border(1.dp, BordeSutil, RoundedCornerShape(999.dp)),
                        horizontalArrangement = Arrangement.spacedBy(2.dp),
                    ) {
                        Box(Modifier.weight(30f).fillMaxSize().background(Esmeralda.copy(alpha = 0.65f)))
                        Box(Modifier.weight(40f).fillMaxSize().background(OroViejo.copy(alpha = 0.55f)))
                        Box(Modifier.weight(30f).fillMaxSize().background(LacreRojo.copy(alpha = 0.85f)))
                    }
                    val fraccion = (res.porcentajeIa / 100f).coerceIn(0.02f, 0.98f)
                    Row(modifier = Modifier.fillMaxWidth()) {
                        if (fraccion > 0.02f) Spacer(Modifier.weight(fraccion))
                        Box(
                            modifier = Modifier
                                .width(4.dp)
                                .height(16.dp)
                                .clip(RoundedCornerShape(999.dp))
                                .background(if (res.nivel == "alto") LacreRojo else Marfil),
                        )
                        if (1f - fraccion > 0.02f) Spacer(Modifier.weight(1f - fraccion))
                    }
                }
                Spacer(Modifier.height(4.dp))
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("Suena humano", color = TextoTenue, fontSize = 11.sp)
                    Text("Zona gris", color = TextoTenue, fontSize = 11.sp)
                    Text("Suena a máquina", color = TextoTenue, fontSize = 11.sp)
                }
            }

            HorizontalDivider(color = BordeSutil)
            TextButton(onClick = onToggleDetalles, contentPadding = PaddingValues(0.dp)) {
                Text(
                    if (abierto) "▾ Cómo se ha calculado" else "▸ Cómo se ha calculado",
                    color = TextoTenue,
                    fontSize = 13.sp,
                )
            }
            AnimatedVisibility(visible = abierto) {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    res.resumenCifras.forEach { linea ->
                        Text("• $linea", color = TextoTenue, fontSize = 13.sp)
                    }
                    Text(
                        "Referencia: ${res.obrasBase} libros humanos (${MotorDetectame.formatearNumero(res.palabrasBase)} palabras).",
                        color = TextoTenue,
                        fontSize = 12.sp,
                    )
                }
            }
        }
    }
}

@Composable
private fun PantallaRasgos(
    base: BaseMovil,
    miEstilo: Set<String>,
    onAlternarEstilo: (String) -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Text("Rasgos de IA", fontFamily = FontFamily.Serif, fontSize = 26.sp, color = Marfil)
            Text(
                "Los ${base.rasgos.size} rasgos que busca Detectame. Toca cualquiera para marcarlo o quitarlo de «Mi estilo».",
                color = TextoTenue,
                fontSize = 13.sp,
                modifier = Modifier.padding(top = 4.dp, bottom = 8.dp),
            )
        }
        items(base.rasgos) { r ->
            val silenciado = r.id in miEstilo
            Surface(
                color = if (silenciado) OroSuave else PliegoFondo,
                shape = RoundedCornerShape(12.dp),
                border = BorderStroke(1.dp, if (silenciado) OroViejo else BordeSutil),
                modifier = Modifier.fillMaxWidth().clickable { onAlternarEstilo(r.id) },
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(r.nombre, fontFamily = FontFamily.Serif, fontSize = 17.sp, color = Marfil, modifier = Modifier.weight(1f))
                        if (silenciado) {
                            Text("Mi estilo", color = OroViejo, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                    Text(r.descripcion, color = TextoTenue, fontSize = 13.sp)
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PantallaAjustes(
    base: BaseMovil,
    sinConexion: Boolean,
    onSinConexion: (Boolean) -> Unit,
    variedad: String,
    onVariedad: (String) -> Unit,
    miEstilo: Set<String>,
    onQuitarEstilo: (String) -> Unit,
    onLimpiarEstilo: () -> Unit,
    librosPropios: List<LibroPropio>,
    onAnadirLibro: (LibroPropio) -> Unit,
    onBorrarLibro: (String) -> Unit,
    claveClaude: String,
    onGuardarClave: (String) -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var claveEdit by remember(claveClaude) { mutableStateOf(claveClaude) }
    var guardado by remember { mutableStateOf(false) }
    var buscandoAct by remember { mutableStateOf(false) }
    var estadoAct by remember { mutableStateOf<EstadoActualizacion?>(null) }
    var errorAct by remember { mutableStateOf<String?>(null) }
    var cargandoLibro by remember { mutableStateOf(false) }
    var errorLibro by remember { mutableStateOf<String?>(null) }

    val selectorLibro = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            cargandoLibro = true
            errorLibro = null
            scope.launch {
                val res = withContext(Dispatchers.IO) {
                    runCatching {
                        val nombre = LectorArchivos.nombreArchivo(context, uri)
                        val texto = LectorArchivos.leerTexto(context, uri)
                        val pals = MotorDetectame.contarPalabras(texto)
                        if (pals < 200) error("El archivo es demasiado corto ($pals palabras) para usarlo como libro de referencia.")
                        LibroPropio(UUID.randomUUID().toString(), nombre, pals)
                    }
                }
                res.onSuccess { onAnadirLibro(it) }
                    .onFailure { errorLibro = it.message }
                cargandoLibro = false
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text("Ajustes", fontFamily = FontFamily.Serif, fontSize = 26.sp, color = Marfil)

        // 1. Actualizaciones
        Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Actualizaciones", color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                Text(
                    "Versión instalada: Detectame ${MotorDetectame.VERSION_ACTUAL}",
                    color = TextoTenue,
                    fontSize = 13.sp,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = {
                            if (sinConexion) {
                                errorAct = "Desactiva «Trabajar sin conexión» para comprobar si hay una versión nueva."
                                estadoAct = null
                            } else {
                                buscandoAct = true
                                errorAct = null
                                scope.launch {
                                    runCatching { ActualizadorMovil.buscarActualizacion() }
                                        .onSuccess { estadoAct = it }
                                        .onFailure { errorAct = it.message }
                                    buscandoAct = false
                                }
                            }
                        },
                        enabled = !buscandoAct,
                        colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                        shape = RoundedCornerShape(8.dp),
                    ) {
                        if (buscandoAct) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = FondoMesa)
                            Spacer(Modifier.width(8.dp))
                        }
                        Text("Buscar actualizaciones", fontWeight = FontWeight.SemiBold)
                    }
                    if (estadoAct?.hayNueva == true) {
                        OutlinedButton(
                            onClick = {
                                val intent = Intent(Intent.ACTION_VIEW, Uri.parse(estadoAct!!.urlDescarga))
                                context.startActivity(intent)
                            },
                            border = BorderStroke(1.dp, OroViejo),
                        ) {
                            Text("Descargar APK", color = Marfil, fontSize = 13.sp)
                        }
                    }
                }
                estadoAct?.let {
                    Text(it.mensaje, color = if (it.hayNueva) OroViejo else Esmeralda, fontSize = 13.sp)
                }
                errorAct?.let {
                    Text(it, color = LacreRojo, fontSize = 12.sp)
                }
            }
        }

        // 2. Trabajar sin conexión
        Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(16.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Trabajar sin conexión", color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                    Text("Bloquea internet: ni Claude ni actualizaciones salen del teléfono.", color = TextoTenue, fontSize = 13.sp)
                }
                Switch(
                    checked = sinConexion,
                    onCheckedChange = onSinConexion,
                    colors = SwitchDefaults.colors(checkedTrackColor = OroViejo, checkedThumbColor = FondoMesa),
                )
            }
        }

        // 3. Biblioteca de referencia local
        Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Biblioteca de referencia", color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                val palsPropios = librosPropios.sumOf { it.palabras }
                Text(
                    "Base integrada: ${base.obrasBase} clásicos (${MotorDetectame.formatearNumero(base.palabrasBase)} palabras)." +
                        if (librosPropios.isNotEmpty()) {
                            " + ${librosPropios.size} propios (${MotorDetectame.formatearNumero(palsPropios)} palabras)."
                        } else "",
                    color = TextoTenue,
                    fontSize = 13.sp,
                )
                OutlinedButton(
                    onClick = { selectorLibro.launch(arrayOf("*/*")) },
                    enabled = !cargandoLibro,
                    border = BorderStroke(1.dp, OroViejo),
                ) {
                    Text(if (cargandoLibro) "Leyendo libro…" else "Añadir libro propio (.docx, .txt, .md)", color = Marfil, fontSize = 13.sp)
                }
                if (errorLibro != null) Text(errorLibro!!, color = LacreRojo, fontSize = 12.sp)
                librosPropios.forEach { libro ->
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "${libro.titulo} (${MotorDetectame.formatearNumero(libro.palabras)} pal.)",
                            color = Marfil,
                            fontSize = 13.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        TextButton(onClick = { onBorrarLibro(libro.id) }) {
                            Text("Quitar", color = LacreRojo, fontSize = 12.sp)
                        }
                    }
                }
            }
        }

        // 4. Esto es mi estilo
        Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("Esto es mi estilo (${miEstilo.size})", color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                    if (miEstilo.isNotEmpty()) {
                        TextButton(onClick = onLimpiarEstilo) {
                            Text("Restaurar todos", color = OroViejo, fontSize = 12.sp)
                        }
                    }
                }
                if (miEstilo.isEmpty()) {
                    Text(
                        "Aún no has marcado ningún rasgo como propio. Puedes hacerlo en cualquier pasaje del Corrector o en la pestaña Rasgos.",
                        color = TextoTenue,
                        fontSize = 13.sp,
                    )
                } else {
                    miEstilo.forEach { id ->
                        val nombre = base.rasgos.firstOrNull { it.id == id }?.nombre ?: id
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(nombre, color = Marfil, fontSize = 13.sp, modifier = Modifier.weight(1f))
                            TextButton(onClick = { onQuitarEstilo(id) }) {
                                Text("Volver a señalar", color = OroViejo, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }

        // 5. Variedad del español
        Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Variedad del español", color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                VARIEDADES.forEach { (clave, par) ->
                    val elegida = clave == variedad
                    Surface(
                        color = if (elegida) OroSuave else PliegoAlto,
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, if (elegida) OroViejo else BordeSutil),
                        modifier = Modifier.fillMaxWidth().clickable { onVariedad(clave) },
                    ) {
                        Text(
                            par.first,
                            color = Marfil,
                            fontSize = 14.sp,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                        )
                    }
                }
            }
        }

        // 6. Clave de Anthropic
        Surface(color = PliegoFondo, shape = RoundedCornerShape(14.dp), border = BorderStroke(1.dp, BordeSutil)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Clave de Anthropic (opcional)", color = Marfil, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                Text(
                    "Solo hace falta para pedir propuestas de reescritura a Claude. Se guarda únicamente en este teléfono.",
                    color = TextoTenue,
                    fontSize = 13.sp,
                )
                OutlinedTextField(
                    value = claveEdit,
                    onValueChange = { claveEdit = it; guardado = false },
                    placeholder = { Text("sk-ant-…", color = TextoTenue) },
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Password,
                        autoCorrectEnabled = false,
                    ),
                    singleLine = true,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedTextColor = Marfil,
                        unfocusedTextColor = Marfil,
                        focusedBorderColor = OroViejo,
                        unfocusedBorderColor = BordeSutil,
                        focusedContainerColor = PliegoAlto,
                        unfocusedContainerColor = PliegoAlto,
                        cursorColor = OroViejo,
                    ),
                    modifier = Modifier.fillMaxWidth(),
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = { onGuardarClave(claveEdit.trim()); guardado = true },
                        colors = ButtonDefaults.buttonColors(containerColor = Marfil, contentColor = FondoMesa),
                        shape = RoundedCornerShape(8.dp),
                    ) {
                        Text("Guardar clave", fontWeight = FontWeight.SemiBold)
                    }
                    if (claveClaude.isNotBlank()) {
                        OutlinedButton(
                            onClick = { claveEdit = ""; onGuardarClave(""); guardado = false },
                            border = BorderStroke(1.dp, BordeSutil),
                        ) {
                            Text("Borrar", color = LacreRojo, fontSize = 13.sp)
                        }
                    }
                    if (guardado) {
                        Text("Guardada", color = Esmeralda, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp))
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun BloqueEstiloMovil(
    titulo: String,
    resumen: String,
    elementos: List<ElementoEstilo>,
    vacio: String,
) {
    Surface(
        color = PliegoFondo,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, BordeSutil),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(titulo, color = Marfil, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                Text(resumen, color = OroViejo, fontSize = 12.sp)
            }
            if (elementos.isEmpty()) {
                Text(vacio, color = TextoTenue, fontSize = 13.sp)
            } else {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    elementos.forEach { el ->
                        Surface(
                            color = PliegoAlto,
                            shape = RoundedCornerShape(8.dp),
                            border = BorderStroke(1.dp, BordeSutil),
                        ) {
                            Text(
                                "${el.texto} ×${el.veces}",
                                color = Marfil,
                                fontSize = 12.sp,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                            )
                        }
                    }
                }
            }
        }
    }
}
