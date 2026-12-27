package no.rigg.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Calendar
import java.util.Locale

// ---------------------------------------------------------------- REGLENE

/**
 * Setter loggen inn etter datoen, sist på dagen sin. Rekkefølgen betyr noe: «forrige gang» og forslag til vekt
 * leses fra den siste loggen, så en økt som føres i ettertid skal ikke havne bakerst.
 */
fun insertLog(logs: List<SessionLog>, log: SessionLog): List<SessionLog> =
    logs.toMutableList().also { it.add(logs.indexOfLast { l -> l.date <= log.date } + 1, log) }

/** Loggen som sist ble ført (ikke nødvendigvis den med nyest dato). Eldre logger mangler tidspunktet: da gjelder rekkefølgen. */
fun lastLogged(logs: List<SessionLog>): SessionLog? =
    logs.withIndex().maxWithOrNull(compareBy<IndexedValue<SessionLog>>({ it.value.loggedAtMs }, { it.index }))?.value

/**
 * Loggen med rettet dato, varighet og sett. Flyttes økta til en annen dag, beholder den klokkeslettet, men pulsen
 * (målt på den gamle dagen) fjernes. Øvelser uten sett tas ut.
 */
fun SessionLog.edited(
    newDate: LocalDate,
    newDurationMin: Int,
    newResults: List<ExerciseResult>,
    zone: ZoneId = ZoneId.systemDefault(),
    newNote: String = note,
): SessionLog {
    val moved = newDate.toString() != date
    val start = if (moved && startedAtMs > 0) {
        newDate.atTime(Instant.ofEpochMilli(startedAtMs).atZone(zone).toLocalTime()).atZone(zone).toInstant().toEpochMilli()
    } else {
        startedAtMs
    }
    // Slutten følger starten og den nye varigheten. Pausene i økta (slutt - start - varighet) beholdes.
    val end = if (startedAtMs > 0 && endedAtMs > 0) {
        (endedAtMs + (start - startedAtMs) + (newDurationMin - durationMin) * 60_000L).coerceAtLeast(start + newDurationMin * 60_000L)
    } else {
        endedAtMs
    }
    return copy(
        date = newDate.toString(),
        durationMin = newDurationMin,
        startedAtMs = start,
        endedAtMs = end,
        results = newResults.filter { it.sets.isNotEmpty() },
        avgHr = if (moved) null else avgHr,
        maxHr = if (moved) null else maxHr,
        note = newNote.trim(),
    )
}

/** Settet fra tekstfeltene, eller null når det ikke ble gjort (tomt felt eller 0 reps). */
fun parseSet(reps: String, weight: String): SetResult? {
    val n = reps.trim().toIntOrNull()?.takeIf { it > 0 } ?: return null
    return SetResult(n, weight.trim().replace(',', '.').toDoubleOrNull()?.takeIf { it >= 0 && it.isFinite() })
}

/** Minuttene fra tekstfeltet. Tomt eller ugyldig = ukjent (0), og høyst ett døgn. */
fun parseMinutes(text: String): Int = text.trim().toIntOrNull()?.coerceIn(0, 24 * 60) ?: 0

/** «I dag», «I går» eller «lørdag 19. desember» (med årstall når det ikke er i år). */
fun dayLabel(date: LocalDate, today: LocalDate = LocalDate.now()): String = when (date) {
    today -> tr("Today", "I dag")
    today.minusDays(1) -> tr("Yesterday", "I går")
    else -> {
        val year = if (date.year == today.year) "" else " yyyy"
        val pattern = if (Lang.isNorwegian) "EEEE d. MMMM$year" else "EEEE, MMMM d$year"
        date.format(DateTimeFormatter.ofPattern(pattern, if (Lang.isNorwegian) Locale.forLanguageTag("nb") else Locale.ENGLISH))
    }
}

// ---------------------------------------------------------------- SKJEMAET

/** Tekstfeltene for ett sett. */
internal class SetFields(reps: String, weight: String) {
    var reps by mutableStateOf(reps)
    var weight by mutableStateOf(weight)

    fun result(): SetResult? = parseSet(reps, weight)
}

internal fun SetResult.fields() = SetFields(reps.toString(), weightKg?.let { formatWeight(it) } ?: "")

/** Ett sett: nummer, reps (eller sekunder) og vekt. [onRemove] gir et kryss for å ta bort settet. */
@Composable
internal fun SetFieldsRow(number: Int, fields: SetFields, timed: Boolean, weighted: Boolean, onRemove: (() -> Unit)? = null) {
    val colors = MaterialTheme.colorScheme
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(Modifier.size(30.dp).clip(CircleShape).background(colors.surfaceVariant), contentAlignment = Alignment.Center) {
            Text("$number", style = MaterialTheme.typography.labelLarge, color = colors.onSurfaceVariant)
        }
        OutlinedTextField(
            value = fields.reps,
            onValueChange = { fields.reps = it },
            suffix = { Text(if (timed) tr("sec", "sek") else "reps", color = colors.onSurfaceVariant) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier.weight(1f),
        )
        if (weighted) {
            Text("×", style = MaterialTheme.typography.titleMedium, color = colors.onSurfaceVariant)
            OutlinedTextField(
                value = fields.weight,
                onValueChange = { fields.weight = it },
                suffix = { Text("kg", color = colors.onSurfaceVariant) },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.weight(1f),
            )
        }
        if (onRemove != null) {
            IconButton(onClick = onRemove, modifier = Modifier.size(32.dp)) {
                Icon(
                    RiggIcons.Close, contentDescription = tr("Remove set $number", "Fjern sett $number"),
                    modifier = Modifier.size(16.dp), tint = colors.onSurfaceVariant,
                )
            }
        }
    }
}

/** Når økta ble gjort: trykk for å velge dag i kalenderen (ikke fram i tid). Med [minutes] kan varigheten også fylles inn. */
@Composable
internal fun LogWhen(date: LocalDate, onDate: (LocalDate) -> Unit, minutes: String? = null, onMinutes: (String) -> Unit = {}) {
    val colors = MaterialTheme.colorScheme
    val context = LocalContext.current
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(colors.surfaceContainer).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(colors.surfaceVariant).clickable {
                android.app.DatePickerDialog(
                    context, { _, y, m, d -> onDate(LocalDate.of(y, m + 1, d)) }, date.year, date.monthValue - 1, date.dayOfMonth,
                ).apply {
                    datePicker.maxDate = System.currentTimeMillis()
                    if (Lang.isNorwegian) datePicker.firstDayOfWeek = Calendar.MONDAY
                }.show()
            }.padding(horizontal = 14.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(tr("Date", "Dato"), style = MaterialTheme.typography.bodyMedium, color = colors.onSurfaceVariant)
            Text(dayLabel(date), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
            Text(tr("Change", "Bytt"), style = MaterialTheme.typography.labelLarge, color = colors.primary)
        }
        if (minutes != null) {
            OutlinedTextField(
                value = minutes,
                onValueChange = onMinutes,
                label = { Text(tr("Duration (optional)", "Varighet (valgfritt)")) },
                suffix = { Text("min", color = colors.onSurfaceVariant) },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

/** Eget notat om økta. */
@Composable
internal fun NoteField(note: String, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = note,
        onValueChange = onChange,
        label = { Text(tr("Note (optional)", "Notat (valgfritt)")) },
        maxLines = 4,
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
        shape = RoundedCornerShape(12.dp),
        modifier = Modifier.fillMaxWidth(),
    )
}

/** Retter en loggført økt: dato, varighet, notat og settene i hver øvelse. */
@Composable
internal fun EditLogDialog(log: SessionLog, onDismiss: () -> Unit, onSave: (LocalDate, Int, List<ExerciseResult>, String) -> Unit) {
    val colors = MaterialTheme.colorScheme
    var date by remember { mutableStateOf(log.localDate() ?: LocalDate.now()) }
    var minutes by remember { mutableStateOf(log.durationMin.takeIf { it > 0 }?.toString() ?: "") }
    var note by remember { mutableStateOf(log.note) }
    val exercises = remember {
        log.results.filter { it.sets.isNotEmpty() }.map { r ->
            r.exerciseId to mutableStateListOf<SetFields>().apply { addAll(r.sets.map { it.fields() }) }
        }
    }
    // Et trykk utenfor skal ikke kaste det man har rettet.
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(dismissOnClickOutside = false)) {
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(24.dp), colors = CardDefaults.cardColors(containerColor = colors.surface)) {
            Column(
                Modifier.padding(16.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Column {
                    SectionLabel(tr("Edit workout", "Endre økt"))
                    Text(log.dayTitle, style = MaterialTheme.typography.headlineSmall)
                }
                LogWhen(date, { date = it }, minutes, { minutes = it })
                NoteField(note) { note = it }
                exercises.forEach { (id, sets) ->
                    val ex = ExerciseLibrary.get(id)
                    val timed = log.hiit || ex?.timed == true
                    val weighted = (!log.hiit && ex?.isWeighted() == true) || log.results.any { r -> r.exerciseId == id && r.sets.any { it.weightKg != null } }
                    Column(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(colors.surfaceContainer).padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            if (ex != null) ExerciseTile(ex, size = 44.dp)
                            Text(ex?.name ?: id, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                        }
                        if (sets.isEmpty()) {
                            Text(
                                tr("Removed when you save.", "Fjernes når du lagrer."),
                                style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant,
                            )
                        }
                        sets.forEachIndexed { i, fields ->
                            key(fields) { SetFieldsRow(i + 1, fields, timed, weighted, onRemove = { sets.remove(fields) }) }
                        }
                        TextButton(onClick = { sets.add(SetFields(sets.lastOrNull()?.reps ?: "", sets.lastOrNull()?.weight ?: "")) }) {
                            Text(tr("Add set", "Legg til sett"))
                        }
                    }
                }
                if (log.stravaActivityId != null) {
                    Text(
                        tr(
                            "The workout is already on Strava. Changes here don't change it there.",
                            "Økta ligger allerede på Strava. Endringer her endrer den ikke der.",
                        ),
                        style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant,
                    )
                }
                Row {
                    TextButton(onClick = onDismiss) { Text(tr("Cancel", "Avbryt")) }
                    Spacer(Modifier.weight(1f))
                    Button(onClick = {
                        onSave(date, parseMinutes(minutes), exercises.map { (id, sets) -> ExerciseResult(id, sets.mapNotNull { it.result() }) }, note)
                    }) { Text(tr("Save", "Lagre")) }
                }
            }
        }
    }
}
