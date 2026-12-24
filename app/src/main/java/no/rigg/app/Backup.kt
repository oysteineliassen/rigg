package no.rigg.app

import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

private val backupFormat = Json { encodeDefaults = true; ignoreUnknownKeys = true; coerceInputValues = true }

/** Innholdet i en backup-fil. AI-nøkkelen og Strava-innloggingen er ikke en del av [ExportBundle], så de kommer aldri med. */
fun encodeBackup(b: ExportBundle): String = backupFormat.encodeToString(b)

/** Null hvis teksten ikke er en backup fra Rigg. */
fun decodeBackup(text: String): ExportBundle? = runCatching { backupFormat.decodeFromString<ExportBundle>(text) }.getOrNull()

/** En tom app er ikke verdt å ta vare på, og skal aldri erstatte en backup med innhold. */
val ExportBundle.hasContent: Boolean get() = plan != null || logs.isNotEmpty()

/** Fila brukeren har valgt (f.eks. i Google Disk) som Rigg holder oppdatert. Gjelder bare denne telefonen. */
@Serializable
data class BackupFile(
    val uri: String,
    val name: String = "",
    val savedAtMs: Long = 0, // sist fila ble oppdatert (0 = ikke ennå)
    val pending: Boolean = true, // endringer som ikke er kommet fram til fila ennå
)
