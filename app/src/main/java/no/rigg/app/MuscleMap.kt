package no.rigg.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

// ---------------------------------------------------------------- BELASTNING (ren logikk, testes i StatsTest)

/**
 * Omtrent hvor mange sett hver muskelgruppe har fått i øktene. Hvert sett teller etter [setWork], ganget med hvor mye
 * musklen jobber i øvelsen ([MuscleWeights]): tre sett armhevinger er tre sett for brystet og halvannet for triceps.
 */
fun muscleSets(logs: List<SessionLog>): Map<Muscle, Float> {
    val sum = mutableMapOf<Muscle, Float>()
    logs.forEach { log ->
        log.results.forEach { r ->
            val ex = ExerciseLibrary.get(r.exerciseId) ?: return@forEach
            val work = r.sets.sumOf { setWork(it, log.hiit || ex.timed, r.sets).toDouble() }.toFloat()
            MuscleWeights.forExercise(ex).forEach { (m, w) -> sum[m] = (sum[m] ?: 0f) + work * w }
        }
    }
    return sum.filterValues { it > 0f }
}

/** Settene fra [muscleSets] som 0..1, der 1 er musklen som ble trent mest. */
fun relativeLoad(sets: Map<Muscle, Float>): Map<Muscle, Float> {
    val max = sets.values.maxOrNull() ?: return emptyMap()
    return sets.mapValues { it.value / max }
}

/** Hvor mye hver muskelgruppe ble trent i økta, 0..1 (1 = mest trent). */
fun muscleLoad(log: SessionLog): Map<Muscle, Float> = relativeLoad(muscleSets(listOf(log)))

/** Alle muskelgruppene med antall sett, mest trent først. Utrente er med (0). */
fun musclesByWork(sets: Map<Muscle, Float>): List<Pair<Muscle, Float>> =
    Muscle.entries.filter { it != Muscle.FULL_BODY }.map { it to (sets[it] ?: 0f) }.sortedByDescending { it.second }

/** Inntil [n] muskelgrupper som har fått lite eller ingenting i forhold til den mest trente, minst først. */
fun leastTrained(sets: Map<Muscle, Float>, n: Int = 3): List<Muscle> {
    val load = relativeLoad(sets)
    return musclesByWork(sets).map { it.first }.asReversed()
        .filter { m -> muscleLevel(load[m] ?: 0f).let { it == null || it == MuscleLevel.LOW } }.take(n)
}

/** «ca. 8 sett», «under 1 sett» eller «ikke trent». */
fun muscleSetsText(sets: Float): String {
    val whole = Math.round(sets)
    return when {
        sets <= 0f -> tr("not trained", "ikke trent")
        whole < 1 -> tr("under 1 set", "under 1 sett")
        else -> tr("about $whole ${if (whole == 1) "set" else "sets"}", "ca. $whole sett")
    }
}

/**
 * Hvor mye ett sett teller, rundt 1 for et vanlig sett:
 *  - Tidsøvelser: 45 sekunder = 1 (en planke på 30 sek teller 2/3).
 *  - Reps: 10 reps = 1, færre eller flere teller litt mindre eller mer (kvadratroten, 0,6–1,3).
 *  - Vekt: et lettere sett enn det tyngste i samme øvelse (f.eks. oppvarming) teller mindre. Kilo sammenlignes
 *    bare innen samme øvelse: 13,5 kg i tåhev og 13,5 kg i press er ikke like mye for musklene.
 */
fun setWork(set: SetResult, timed: Boolean, all: List<SetResult>): Float {
    if (set.reps <= 0) return 0f
    if (timed) return (set.reps / 45f).coerceIn(0.2f, 2f)
    val reps = kotlin.math.sqrt(set.reps / 10f).coerceIn(0.6f, 1.3f)
    val heaviest = all.mapNotNull { it.weightKg }.maxOrNull()?.takeIf { it > 0 }
    val kg = set.weightKg?.takeIf { it > 0 && heaviest != null }?.let { (it / heaviest!!).toFloat().coerceIn(0.5f, 1f) } ?: 1f
    return reps * kg
}

/** Muskelgruppene som ble trent mest, sterkest først. */
fun topMuscles(load: Map<Muscle, Float>, n: Int = 3): List<Muscle> =
    load.entries.filter { it.value >= 0.35f }.sortedByDescending { it.value }.take(n).map { it.key }

/**
 * Tre tydelige nivåer i stedet for en glidende skala, så det er lett å se forskjell: gul = litt, oransje = middels,
 * rød = mye (i forhold til musklen som ble trent mest). [argb] er fargen i kartet og forklaringen.
 */
enum class MuscleLevel(val argb: Int, val en: String, val no: String) {
    HIGH(0xFFD0312D.toInt(), "A lot", "Mye"),
    MEDIUM(0xFFF07A22.toInt(), "Medium", "Middels"),
    LOW(0xFFE8B746.toInt(), "A little", "Litt"),
    ;

    val label: String get() = tr(en, no)
}

fun muscleLevel(v: Float): MuscleLevel? = when {
    v <= 0f -> null
    v >= 0.75f -> MuscleLevel.HIGH
    v >= 0.4f -> MuscleLevel.MEDIUM
    else -> MuscleLevel.LOW
}

// ---------------------------------------------------------------- TEGNINGEN
//
// Kroppen er et ferdig bilde (res/drawable-nodpi/muscle_body.webp, generert for Rigg) der musklene er grå.
// muscle_labels.webp sier for hver piksel hvilken muskel den hører til og hvor lys den er:
//   R = Muscle.ordinal + 1 (0 = ikke en muskel), G = skygge (0..255 = 0..1,2), B = hvor mye av pikselen som er muskel.
// Trente muskler fylles med fargen for nivået ([MuscleLevel]) med bildets egen skygge. Laget av
// tools/muskelkart/lag_muskelkart.py.

private class MusclePixels(val width: Int, val height: Int, val body: IntArray, val labels: IntArray)

private object MuscleImages {
    @Volatile private var cached: MusclePixels? = null

    fun get(context: Context): MusclePixels = cached ?: synchronized(this) {
        cached ?: load(context).also { cached = it }
    }

    private fun load(context: Context): MusclePixels {
        val opts = BitmapFactory.Options().apply {
            inScaled = false
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        val body = BitmapFactory.decodeResource(context.resources, R.drawable.muscle_body, opts)
        val labels = BitmapFactory.decodeResource(context.resources, R.drawable.muscle_labels, opts)
        val w = body.width
        val h = body.height
        val bodyPx = IntArray(w * h).also { body.getPixels(it, 0, w, 0, 0, w, h) }
        val labelPx = IntArray(w * h).also { labels.getPixels(it, 0, w, 0, 0, w, h) }
        return MusclePixels(w, h, bodyPx, labelPx)
    }
}

/** Fargelegger bildet etter belastningen. Rask nok til å gjøres ved visning (et par hundre tusen piksler). */
private fun renderMuscleMap(context: Context, load: Map<Muscle, Float>): Bitmap {
    val px = MuscleImages.get(context)
    val out = px.body.copyOf()
    val muscles = Muscle.values()
    // Fargen per muskel som 0..255-verdier, null = utrent (blir grå som i bildet).
    val fill = muscles.map { m ->
        muscleLevel(load[m] ?: 0f)?.argb?.let { a ->
            floatArrayOf(((a shr 16) and 0xFF).toFloat(), ((a shr 8) and 0xFF).toFloat(), (a and 0xFF).toFloat())
        }
    }
    for (i in out.indices) {
        val l = px.labels[i]
        val id = (l shr 16) and 0xFF
        if (id == 0 || id > muscles.size) continue
        val col = fill[id - 1] ?: continue
        val shade = ((l shr 8) and 0xFF) / 255f * 1.2f * 1.15f
        val k = (l and 0xFF) / 255f
        val b = out[i]
        var c = b and 0xFF000000.toInt()
        for (ch in 0..2) {
            val shift = 16 - 8 * ch
            val target = (col[ch] * shade).coerceIn(0f, 255f)
            val base = ((b shr shift) and 0xFF).toFloat()
            c = c or ((base + (target - base) * k).toInt().coerceIn(0, 255) shl shift)
        }
        out[i] = c
    }
    return Bitmap.createBitmap(out, px.width, px.height, Bitmap.Config.ARGB_8888)
}

/**
 * Muskelkart forfra og bakfra, som i Strava: trente muskler i gult, oransje eller rødt etter hvor mye de ble
 * trent ([MuscleLevel]), resten grå.
 */
@Composable
fun MuscleMap(load: Map<Muscle, Float>, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val bitmap = remember(load) { renderMuscleMap(context, load).asImageBitmap() }
    Image(
        bitmap = bitmap,
        contentDescription = tr("Muscle map", "Muskelkart"),
        modifier = modifier,
        contentScale = ContentScale.Fit,
    )
}

/** Muskelkartet med «Forfra» og «Bakfra» under. */
@Composable
fun LabeledMuscleMap(load: Map<Muscle, Float>, height: Dp) {
    val color = MaterialTheme.colorScheme.onSurfaceVariant
    MuscleMap(load, Modifier.fillMaxWidth().height(height))
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceAround) {
        Text(tr("Front", "Forfra"), style = MaterialTheme.typography.labelMedium, color = color)
        Text(tr("Back", "Bakfra"), style = MaterialTheme.typography.labelMedium, color = color)
    }
}

/** Musklene trent til sammen i [logs] (f.eks. en uke): kart, hvilke som har fått minst, og omtrent antall sett for hver. */
@Composable
fun MuscleSummaryCard(title: String, logs: List<SessionLog>, modifier: Modifier = Modifier) {
    val colors = MaterialTheme.colorScheme
    val sets = remember(logs) { muscleSets(logs) }
    val load = remember(sets) { relativeLoad(sets) }
    Column(
        modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(colors.surfaceContainer).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text(title, style = MaterialTheme.typography.titleSmall)
        if (sets.isEmpty()) {
            Text(tr("No sets logged.", "Ingen sett logget."), style = MaterialTheme.typography.bodyMedium, color = colors.onSurfaceVariant)
            return@Column
        }
        LabeledMuscleMap(load, height = 280.dp)
        val least = leastTrained(sets)
        if (least.isNotEmpty()) {
            Text(
                tr("Trained least: ", "Minst trent: ") + least.joinToString(" · ") { it.label },
                style = MaterialTheme.typography.titleSmall,
                color = colors.tertiary,
            )
        }
        musclesByWork(sets).forEach { (m, n) ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(m.label, Modifier.width(104.dp), style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Box(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)).background(colors.surfaceContainerHighest)) {
                    muscleLevel(load[m] ?: 0f)?.let { level ->
                        Box(Modifier.fillMaxWidth(load.getValue(m)).height(8.dp).clip(RoundedCornerShape(4.dp)).background(Color(level.argb)))
                    }
                }
                Text(
                    muscleSetsText(n), Modifier.width(76.dp),
                    style = MaterialTheme.typography.bodySmall,
                    color = colors.onSurfaceVariant,
                    textAlign = TextAlign.End,
                )
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            MuscleLevel.entries.forEach { level ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Box(Modifier.size(10.dp).clip(RoundedCornerShape(3.dp)).background(Color(level.argb)))
                    Text(level.label, style = MaterialTheme.typography.labelMedium, color = colors.onSurfaceVariant)
                }
            }
        }
        Text(
            tr(
                "Each set counts in full for the main muscle and in part for the ones that help.",
                "Hvert sett teller helt for hovedmuskelen og delvis for musklene som hjelper til.",
            ),
            style = MaterialTheme.typography.bodySmall,
            color = colors.onSurfaceVariant,
        )
    }
}
