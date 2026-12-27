package no.rigg.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlin.math.roundToLong

// ---------------------------------------------------------------- PERSONLIGE REKORDER (ren logikk, testes i RecordsTest)

/** WEIGHT = tyngre enn noen gang i øvelsen. REPS = flere reps (eller sekunder) enn noen gang med denne vekta. */
enum class RecordKind { WEIGHT, REPS }

/** En ny rekord: [set] er settet den ble satt i, [before] det som sto fra før (med samme vekt for [RecordKind.REPS]). */
data class PersonalRecord(val exerciseId: String, val kind: RecordKind, val set: SetResult, val before: SetResult)

/** Vekta i hele gram, så 12.5 kg alltid er lik 12.5 kg. Uten vekt = 0. */
private fun grams(set: SetResult): Long = ((set.weightKg ?: 0.0) * 1000).roundToLong()

/**
 * Det beste som er logget i hver øvelse. Første gang en øvelse logges, er det ingen rekord å slå. HIIT teller ikke:
 * der går settene på tid, og er ikke sammenlignbare med vanlige sett.
 */
class RecordBook(logs: List<SessionLog> = emptyList()) {
    private val best = HashMap<String, HashMap<Long, Int>>() // øvelse -> vekt i gram -> flest reps

    init { logs.forEach { add(it) } }

    fun add(log: SessionLog) {
        if (log.hiit) return
        log.results.forEach { r ->
            r.sets.filter { it.reps > 0 }.forEach { set ->
                val perWeight = best.getOrPut(r.exerciseId) { HashMap() }
                perWeight[grams(set)] = maxOf(perWeight[grams(set)] ?: 0, set.reps)
            }
        }
    }

    fun check(exerciseId: String, set: SetResult): PersonalRecord? {
        val seen = best[exerciseId] ?: return null
        if (set.reps <= 0) return null
        val kg = grams(set)
        val heaviest = seen.keys.max()
        if (kg > heaviest) {
            // Bare logget uten vekt før: da vet vi ikke hva som ble brukt, og kan ikke si at dette er tyngre.
            if (heaviest == 0L) return null
            return PersonalRecord(exerciseId, RecordKind.WEIGHT, set, SetResult(seen.getValue(heaviest), heaviest / 1000.0))
        }
        // En vekt som ikke er brukt før, men er lettere enn den tyngste, er ingen rekord.
        val sameWeight = seen[kg] ?: return null
        val most = seen.filterKeys { it >= kg }.values.max()
        return if (set.reps > most) PersonalRecord(exerciseId, RecordKind.REPS, set, SetResult(sameWeight, set.weightKg)) else null
    }

    /** Rekordene i en økt, høyst én per øvelse: den tyngste vekta, ellers flest reps med den tyngste. */
    fun recordsIn(results: List<ExerciseResult>): Map<String, PersonalRecord> =
        results.groupBy({ it.exerciseId }, { it.sets }).mapNotNull { (id, sets) ->
            sets.flatten().mapNotNull { check(id, it) }
                .maxWithOrNull(compareBy<PersonalRecord>({ it.kind == RecordKind.WEIGHT }, { grams(it.set) }, { it.set.reps }))
                ?.let { id to it }
        }.toMap()
}

/** Rekordene i hver loggførte økt, målt mot øktene før den. [logs] er i rekkefølgen de ble gjort (se [insertLog]). */
fun recordsPerLog(logs: List<SessionLog>): Map<SessionLog, Map<String, PersonalRecord>> {
    val book = RecordBook()
    return logs.associateWith { log ->
        val records = if (log.hiit) emptyMap() else book.recordsIn(log.results)
        book.add(log)
        records
    }
}

/**
 * Rekordene underveis i økta: stegnummer -> rekord. Måles mot tidligere økter, og meldes bare når settet også er
 * bedre enn det som er gjort tidligere i dag (tre like sett med ny vekt er én rekord, ikke tre).
 */
fun recordsPerStep(steps: List<WorkStep>, done: List<DoneSet>, logs: List<SessionLog>): Map<Int, PersonalRecord> {
    val book = RecordBook(logs)
    val today = HashMap<String, MutableList<SetResult>>()
    val out = mutableMapOf<Int, PersonalRecord>()
    steps.forEachIndexed { i, step ->
        val d = done.find { it.slot == step.exerciseNo - 1 && it.setIndex == step.setIndex } ?: return@forEachIndexed
        val set = SetResult(d.reps, d.weightKg)
        val earlier = today.getOrPut(d.exerciseId) { mutableListOf() }
        book.check(d.exerciseId, set)?.let { rec ->
            val matched = earlier.any { grams(it) >= grams(set) && (rec.kind == RecordKind.WEIGHT || it.reps >= set.reps) }
            if (!matched) out[i] = rec
        }
        earlier += set
    }
    return out
}

/** Stegene som er gjort siden forrige pause (flere i et supersett), når [step] er det neste. */
fun stepsSinceRest(steps: List<WorkStep>, step: Int): IntRange {
    var first = step - 1
    while (first > 0 && steps[first - 1].restAfter == 0) first--
    return first until step
}

/** «14 kg (før 12 kg)», «13 reps med 14 kg (før 12)» eller «60 sek (før 45)». */
fun recordText(r: PersonalRecord): String {
    val kg = r.set.weightKg?.takeIf { it > 0 }
    if (r.kind == RecordKind.WEIGHT) {
        return "${formatWeight(kg ?: 0.0)} kg " + tr("(was ${formatWeight(r.before.weightKg ?: 0.0)} kg)", "(før ${formatWeight(r.before.weightKg ?: 0.0)} kg)")
    }
    val unit = if (ExerciseLibrary.get(r.exerciseId)?.timed == true) tr("s", "sek") else "reps"
    return "${r.set.reps} $unit" + (kg?.let { tr(" with ${formatWeight(it)} kg", " med ${formatWeight(it)} kg") } ?: "") +
        tr(" (was ${r.before.reps})", " (før ${r.before.reps})")
}

fun recordCountText(n: Int): String =
    if (n == 1) tr("1 new record", "1 ny rekord") else tr("$n new records", "$n nye rekorder")

/** En pokal og teksten om rekorden. */
@Composable
fun RecordLine(text: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.tertiary) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Icon(RiggIcons.Trophy, contentDescription = null, tint = color, modifier = Modifier.size(16.dp))
        Text(text, style = MaterialTheme.typography.labelLarge, color = color)
    }
}
