package no.rigg.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import android.util.LruCache
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.produceState
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Ferdigrendrede 3D-animasjoner (laget med tools/3d/lag_app.sh) for øvelsene som har fått dem. Resten bruker
 * strekfigurene i Illustration.kt. Rammene ligger i assets/figur3d/<øvelse>/NN.webp: fra startstillingen (ramme 0)
 * til ytterstillingen (den siste). De spilles fram og tilbake, så returen trenger ingen egne bilder.
 */
object Figures3d {
    /** Mappene med bilder. */
    internal val FIGURES = setOf(
        "goblet_squat", "db_shoulder_press", "db_curl", "rdl_db", "db_lunge", "db_lateral_raise",
        "bb_bench", "db_bench", "bb_row", "db_row", "bb_deadlift", "bb_squat", "kb_swing",
        "bulgarian", "db_bulgarian", "hip_thrust_db", "kb_press", "kb_deadlift", "db_front_squat", "db_rear_fly",
        "pushup", "air_squat", "reverse_lunge", "glute_bridge", "plank", "side_plank", "pullup", "dips_chair",
    )

    /** Øvelser med samme bevegelse og samme muskler som en annen, og som derfor bruker bildene dens. */
    internal val SAME_AS = mapOf("kb_swing_cardio" to "kb_swing", "tempo_squat" to "air_squat")
    const val FRAMES = 49

    /** Bakgrunnen bildene er rendret på (samme som figurflisene i mørkt tema). */
    val background = Color(0xFF262523)

    fun has(exerciseId: String) = folder(exerciseId) in FIGURES

    fun folder(exerciseId: String) = SAME_AS[exerciseId] ?: exerciseId
}

/** Én repetisjon i millisekunder (litt roligere enn strekfigurene, siden figuren er mer detaljert). */
private const val REP_MS_3D = 3000

/** Bildene i full størrelse (px). */
private const val SOURCE_PX = 560

// Dekodede rammer, nøkkel "øvelse/ramme/nedskalering". En animasjon i full størrelse er ca. 61 MB.
private val cache = object : LruCache<String, ImageBitmap>(80 * 1024 * 1024) {
    override fun sizeOf(key: String, value: ImageBitmap) = value.width * value.height * 4
}

private fun loadFrame(context: Context, id: String, frame: Int, sample: Int): ImageBitmap? {
    val key = "$id/$frame/$sample"
    cache.get(key)?.let { return it }
    val opts = BitmapFactory.Options().apply {
        inSampleSize = sample
        // Full fargedybde: RGB_565 ga striper i det grå og en grønnaktig bakgrunn. HARDWARE ligger bare i
        // grafikkminnet, i stedet for både der og i det vanlige. (Ustabilt på Android 8.)
        inPreferredConfig = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) Bitmap.Config.HARDWARE else Bitmap.Config.ARGB_8888
    }
    val bmp = runCatching {
        context.assets.open("figur3d/$id/%02d.webp".format(frame)).use { BitmapFactory.decodeStream(it, null, opts) }
    }.getOrNull() ?: return null
    bmp.prepareToDraw() // lastes opp til grafikkortet i forkant, så første runde ikke hakker
    return bmp.asImageBitmap().also { cache.put(key, it) }
}

/**
 * 3D-figuren for [exerciseId], fyller hele [modifier]-flaten. Stillbildet viser ytterstillingen; med [animate]
 * spilles hele repetisjonen i loop. Rammene dekodes i bakgrunnen, nedskalert til størrelsen de vises i.
 */
@Composable
fun Figure3d(exerciseId: String, modifier: Modifier = Modifier, animate: Boolean = false) {
    val context = LocalContext.current.applicationContext
    val folder = Figures3d.folder(exerciseId)
    BoxWithConstraints(modifier.background(Figures3d.background)) {
        val px = if (constraints.maxWidth == Constraints.Infinity) SOURCE_PX else constraints.maxWidth
        var sample = 1
        while (SOURCE_PX / (sample * 2) >= px) sample *= 2
        // Animasjonen starter i startstillingen; stillbildet (i lister) viser ytterstillingen.
        val first = if (animate) 0 else Figures3d.FRAMES - 1
        val frames by produceState<List<ImageBitmap>>(emptyList(), folder, animate, sample) {
            // Ett bilde først, så figuren vises med en gang; animasjonen starter når alle rammene er lest inn.
            value = withContext(Dispatchers.IO) { listOfNotNull(loadFrame(context, folder, first, sample)) }
            if (animate) {
                value = withContext(Dispatchers.IO) {
                    (0 until Figures3d.FRAMES).mapNotNull { loadFrame(context, folder, it, sample) }
                }
            }
        }
        if (frames.isEmpty()) return@BoxWithConstraints
        // Hvilken ramme som vises. Leses bare i tegnefasen, så figuren tegnes på nytt hver skjermoppdatering
        // uten å bygges opp på nytt.
        val pos: State<Float> = if (animate && frames.size > 1) {
            rememberInfiniteTransition(label = "figur3d").animateFloat(
                initialValue = 0f,
                targetValue = 2f * (frames.size - 1), // fram og tilbake
                animationSpec = infiniteRepeatable(tween(REP_MS_3D, easing = LinearEasing), RepeatMode.Restart),
                label = "ramme",
            )
        } else {
            remember { mutableFloatStateOf(0f) }
        }
        // Skjermen oppdateres 60-120 ganger i sekundet, bildene 32. Tegn bare når det er et nytt bilde (sparer strøm).
        val index by remember(frames, pos) { derivedStateOf { frameAt(pos.value.toInt(), frames.size) } }
        // Ingen overtoning mellom rammene: det ga dobbeltbilder når figuren beveger seg raskt. Mange rammer gir flyten.
        Canvas(Modifier.fillMaxSize().clipToBounds()) {
            drawFrame(frames[index])
        }
    }
}

/** Rammen som vises på steg [step] når [count] rammer spilles fram og tilbake: 0, 1, .., siste, .., 1, 0, 1 .. */
internal fun frameAt(step: Int, count: Int): Int {
    if (count < 2) return 0
    val last = count - 1
    val s = step % (2 * last)
    return if (s <= last) s else 2 * last - s
}

/** Tegner en (kvadratisk) ramme sentrert og beskåret til hele flaten. */
private fun DrawScope.drawFrame(img: ImageBitmap) {
    val side = max(size.width, size.height).roundToInt()
    drawImage(
        img,
        srcSize = IntSize(img.width, img.height),
        dstOffset = IntOffset(((size.width - side) / 2).roundToInt(), ((size.height - side) / 2).roundToInt()),
        dstSize = IntSize(side, side),
    )
}
