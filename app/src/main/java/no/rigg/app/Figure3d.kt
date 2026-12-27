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
 * Ferdigrendrede 3D-animasjoner (laget med tools/3d/lag_app.sh) for alle øvelsene og oppvarmingen.
 * Rammene ligger i assets/figur3d/<øvelse>/NN.webp: fra startstillingen (ramme 0) til ytterstillingen (den siste).
 * De spilles fram og tilbake, så returen trenger ingen egne bilder. Unntaket er [LOOPS].
 */
object Figures3d {
    /** Mappene med bilder. */
    internal val FIGURES = setOf(
        "goblet_squat", "db_shoulder_press", "db_curl", "rdl_db", "db_lunge", "db_lateral_raise",
        "bb_bench", "db_bench", "bb_row", "db_row", "bb_deadlift", "bb_squat", "kb_swing",
        "bulgarian", "db_bulgarian", "hip_thrust_db", "kb_press", "kb_deadlift", "db_front_squat", "db_rear_fly",
        "pushup", "air_squat", "reverse_lunge", "glute_bridge", "plank", "side_plank", "pullup", "dips_chair",
        "pushup_incline", "pushup_decline", "pushup_diamond", "pushup_archer", "pushup_band", "db_floor_press",
        "db_floor_press_1arm", "pike_pushup", "band_press", "band_lateral_raise", "db_triceps_ext",
        "band_triceps_pushdown", "chinup", "pullup_band_assist", "negative_pullup", "dead_hang", "db_row_bent",
        "kb_row", "band_row", "band_pulldown", "band_face_pull", "trx_row", "table_row", "band_curl", "superman",
        "jump_squat", "box_jump", "pistol_box", "band_squat", "wall_sit", "step_up", "walking_lunge",
        "lateral_lunge", "glute_bridge_1leg", "rdl_1leg_db", "band_pullthrough", "good_morning_band",
        "hamstring_slide", "calf_raise", "calf_raise_db", "dead_bug", "bird_dog", "hollow_hold", "leg_raise",
        "hanging_knee_raise", "hanging_leg_raise", "pallof_press", "russian_twist_db", "suitcase_carry",
        "ab_wheel_alt", "jump_rope", "burpee", "mountain_climber", "high_knees", "thruster_db",
        // Bare i oppvarmingen (warmupFor i Training.kt), som ellers låner figurene til øvelsene over.
        "jumping_jack", "hip_hinge", "leg_swing", "arm_circles", "band_pull_apart", "scap_squeeze", "cat_cow",
    )

    /** Øvelser med samme bevegelse og samme muskler som en annen, og som derfor bruker bildene dens. */
    internal val SAME_AS = mapOf("kb_swing_cardio" to "kb_swing", "tempo_squat" to "air_squat")
    const val FRAMES = 49

    /** Bevegelser som går rundt i ett (gange, hoppetau): etter siste ramme kommer den første, i stedet for å spille baklengs. */
    internal val LOOPS = setOf("suitcase_carry", "jump_rope")

    /*
     * Armsirklene er én hel sirkel, og spilles fram og tilbake med vilje: da går de forover og så bakover, slik
     * oppvarmingen sier.
     */

    /** Millisekunder fram og tilbake (eller én runde i [LOOPS]). De raske øvelsene i sitt eget tempo, resten rolig. */
    private val CYCLE_MS = mapOf(
        "jump_rope" to 800, "suitcase_carry" to 1300, "high_knees" to 1000, "mountain_climber" to 1200,
        "jump_squat" to 1900, "box_jump" to 2800, "burpee" to 3600, "negative_pullup" to 4500,
        "jumping_jack" to 1000, "leg_swing" to 1800, "arm_circles" to 3600, "cat_cow" to 5000,
    )

    fun cycleMs(folder: String) = CYCLE_MS[folder] ?: 3000

    /** Bakgrunnen bildene er rendret på (samme som figurflisene i mørkt tema). */
    val background = Color(0xFF262523)

    fun has(exerciseId: String) = folder(exerciseId) in FIGURES

    fun folder(exerciseId: String) = SAME_AS[exerciseId] ?: exerciseId
}

/** Bildene i full størrelse (px). */
private const val SOURCE_PX = 560

/** Hvor mye bildene kan skaleres ned når de leses, og fortsatt være minst [px] brede. */
private fun sampleFor(px: Int): Int {
    var sample = 1
    while (SOURCE_PX / (sample * 2) >= px.coerceAtLeast(1)) sample *= 2
    return sample
}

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
 * Stillbildet (ytterstillingen) til delebildet, minst [px] bredt om bildet er så stort. Delebildet tegnes uten
 * grafikkortet og kan derfor ikke bruke HARDWARE-bildene fra [loadFrame].
 */
fun stillFigure(context: Context, exerciseId: String, px: Int): Bitmap? {
    if (!Figures3d.has(exerciseId)) return null
    val opts = BitmapFactory.Options().apply { inSampleSize = sampleFor(px) }
    val path = "figur3d/${Figures3d.folder(exerciseId)}/%02d.webp".format(Figures3d.FRAMES - 1)
    return runCatching { context.assets.open(path).use { BitmapFactory.decodeStream(it, null, opts) } }.getOrNull()
}

/**
 * 3D-figuren for [exerciseId], fyller hele [modifier]-flaten. Stillbildet viser ytterstillingen; med [animate]
 * spilles hele repetisjonen i loop. Rammene dekodes i bakgrunnen, nedskalert til størrelsen de vises i.
 */
@Composable
fun Figure3d(exerciseId: String, modifier: Modifier = Modifier, animate: Boolean = false) {
    val context = LocalContext.current.applicationContext
    val folder = Figures3d.folder(exerciseId)
    val loop = folder in Figures3d.LOOPS
    BoxWithConstraints(modifier.background(Figures3d.background)) {
        val px = if (constraints.maxWidth == Constraints.Infinity) SOURCE_PX else constraints.maxWidth
        val sample = sampleFor(px)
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
                targetValue = cycleSteps(frames.size, loop).toFloat(),
                animationSpec = infiniteRepeatable(tween(Figures3d.cycleMs(folder), easing = LinearEasing), RepeatMode.Restart),
                label = "ramme",
            )
        } else {
            remember { mutableFloatStateOf(0f) }
        }
        // Skjermen oppdateres 60-120 ganger i sekundet, bildene 32. Tegn bare når det er et nytt bilde (sparer strøm).
        val index by remember(frames, pos) { derivedStateOf { frameAt(pos.value.toInt(), frames.size, loop) } }
        // Ingen overtoning mellom rammene: det ga dobbeltbilder når figuren beveger seg raskt. Mange rammer gir flyten.
        Canvas(Modifier.fillMaxSize().clipToBounds()) {
            drawFrame(frames[index])
        }
    }
}

/** Antall steg før bevegelsen er tilbake der den begynte. */
internal fun cycleSteps(count: Int, loop: Boolean) = if (loop) count else 2 * (count - 1)

/** Rammen som vises på steg [step] når [count] rammer spilles fram og tilbake (0, 1, .., siste, .., 1, 0, 1 ..) eller i [loop]. */
internal fun frameAt(step: Int, count: Int, loop: Boolean = false): Int {
    if (count < 2) return 0
    if (loop) return step % count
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
