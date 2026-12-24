package no.rigg.app

import android.content.Context
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** Enkel lokal lagring i SharedPreferences. Alt er lagret som JSON. */
class Store(context: Context) {
    private val prefs = context.getSharedPreferences("rigg", Context.MODE_PRIVATE)
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; encodeDefaults = true }

    fun loadProfile(): Profile = decode("profile") ?: Profile()
    fun saveProfile(p: Profile) = put("profile", json.encodeToString(p))

    fun loadPlan(): Plan? = decode("plan")
    fun savePlan(p: Plan?) = if (p == null) prefs.edit().remove("plan").apply() else put("plan", json.encodeToString(p))

    fun loadLogs(): List<SessionLog> = decode("logs") ?: emptyList()
    fun saveLogs(l: List<SessionLog>) = put("logs", json.encodeToString(l))

    fun loadAi(): AiSettings = AiSettings(
        provider = runCatching { Provider.valueOf(prefs.getString("ai_provider", "") ?: "") }.getOrDefault(Provider.ANTHROPIC),
        apiKey = prefs.getString("ai_key", "") ?: "",
        model = prefs.getString("ai_model", "") ?: "",
    )

    fun saveAi(s: AiSettings) {
        prefs.edit()
            .putString("ai_provider", s.provider.name)
            .putString("ai_key", s.apiKey)
            .putString("ai_model", s.model)
            .apply()
    }

    /** Strava-innlogging og -valg. Egen nøkkel, så den aldri kommer med i backup-fila. */
    fun loadStrava(): StravaSettings = decode("strava") ?: StravaSettings()
    fun saveStrava(s: StravaSettings) = put("strava", json.encodeToString(s))

    fun loadReminders(): ReminderSettings = decode("reminders") ?: ReminderSettings()
    fun saveReminders(r: ReminderSettings) = put("reminders", json.encodeToString(r))

    /** Pågående økt, lagret slik at øktklokka overlever at Android lukker appen i bakgrunnen. */
    fun loadActiveSession(): ActiveSession? = decode("active_session")
    fun saveActiveSession(s: ActiveSession?) =
        if (s == null) prefs.edit().remove("active_session").apply() else put("active_session", json.encodeToString(s))

    /** Økta som gjennomføres i øktmodus, så den ikke går tapt om Android lukker appen. */
    fun loadGuided(): GuidedWorkout? = decode("guided")
    fun saveGuided(g: GuidedWorkout?) =
        if (g == null) prefs.edit().remove("guided").apply() else put("guided", json.encodeToString(g))

    /** Backup-fila brukeren har valgt. Er ikke med i selve backupen: tilgangen gjelder bare denne telefonen. */
    fun loadBackupFile(): BackupFile? = decode("backup_file")
    fun saveBackupFile(b: BackupFile?) =
        if (b == null) prefs.edit().remove("backup_file").apply() else put("backup_file", json.encodeToString(b))

    fun updateBackupFile(change: (BackupFile) -> BackupFile) { loadBackupFile()?.let { saveBackupFile(change(it)) } }

    /** Ingenting er lagret ennå (appen er nettopp installert). */
    val isNew: Boolean get() = BACKUP_KEYS.none { prefs.contains(it) }

    /**
     * Alt som skal være med i en backup. Null hvis noe av det ikke lar seg lese: da ville en god backup blitt
     * erstattet av en med tomme felt.
     */
    fun snapshot(): ExportBundle? {
        val readable = isReadable<Profile>("profile") && isReadable<Plan>("plan") &&
            isReadable<List<SessionLog>>("logs") && isReadable<ReminderSettings>("reminders")
        return if (readable) ExportBundle(loadProfile(), loadPlan(), loadLogs(), loadReminders()) else null
    }

    fun saveAll(b: ExportBundle) {
        saveProfile(b.profile)
        savePlan(b.plan)
        saveLogs(b.logs)
        saveReminders(b.reminders)
    }

    private inline fun <reified T> isReadable(key: String) = !prefs.contains(key) || decode<T>(key) != null

    private fun put(key: String, value: String) = prefs.edit().putString(key, value).apply()

    private inline fun <reified T> decode(key: String): T? =
        prefs.getString(key, null)?.let { runCatching { json.decodeFromString<T>(it) }.getOrNull() }

    private companion object {
        val BACKUP_KEYS = listOf("profile", "plan", "logs", "reminders")
    }
}
