package no.rigg.app

import android.app.Application
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val store = Store(app)

    /** Satt når appen er ny på telefonen og loggene er hentet tilbake fra backupen. Må stå før feltene som leser fra [store]. */
    val restored: ExportBundle? = AutoBackup.restoreIfNew(app, store)

    var profile by mutableStateOf(store.loadProfile()); private set
    var plan by mutableStateOf(store.loadPlan()); private set
    var logs by mutableStateOf(store.loadLogs()); private set
    var ai by mutableStateOf(store.loadAi()); private set
    var reminders by mutableStateOf(store.loadReminders()); private set

    var warnings by mutableStateOf<List<String>>(emptyList()); private set
    var busy by mutableStateOf(false); private set
    /** Kort beskjed nederst på skjermen: en feil, eller noe man bør vite. */
    var error by mutableStateOf<String?>(null); private set

    /** Øktmodus: økta som gjennomføres sett for sett, og om skjermen for den vises akkurat nå. */
    var guided by mutableStateOf(store.loadGuided()); private set
    var guidedVisible by mutableStateOf(true); private set

    /** Økes hver gang et nytt program er lagt inn, slik at UI kan navigere til programmet. */
    var planVersion by mutableStateOf(0); private set

    // Timerne bor i WorkoutTimers (prosess-nivå) slik at WorkoutTimerService kan kjøre dem videre med skjermen av.
    val restTimer: RestTimer? get() = WorkoutTimers.rest
    val sessionTimer: ActiveSession? get() = WorkoutTimers.session
    val timersPaused: Boolean get() = WorkoutTimers.paused

    /** Strava-oppsett, og status for opplastinger som er startet (nøkkel: [logKey]). */
    var strava by mutableStateOf(store.loadStrava()); private set
    var stravaUploads by mutableStateOf<Map<String, StravaUpload>>(emptyMap()); private set
    private val stravaJobs = mutableMapOf<String, kotlinx.coroutines.Job>()

    /** Økta som vises som delbart bilde (rett etter at den er logget, eller valgt fra historikken). */
    var shareLog by mutableStateOf<SessionLog?>(null)

    init {
        val savedSession = store.loadActiveSession() // før init, som forkaster klokka til økter eldre enn 12 timer
        WorkoutTimers.init(app)
        // Oppvarming eller tidssett som teller ned til null (også mens øktmodus er skjult): gå videre.
        viewModelScope.launch {
            snapshotFlow { WorkoutTimers.work?.finished }.collect { if (it == true) onWorkFinished() }
        }
        // HIIT: når pausen er over (eller hoppes over), starter neste øvelse av seg selv.
        viewModelScope.launch {
            var resting = false
            snapshotFlow { WorkoutTimers.rest != null }.collect { now ->
                if (resting && !now) onRestEnded()
                resting = now
            }
        }
        dropOrphanSession()
        // Øktmodus uten øktklokke er en gammel, glemt økt (klokka forkastes etter 12 timer).
        if (guided != null && WorkoutTimers.session == null) saveForgotten(savedSession)
        // Hvis Android lukket appen midt i en økt: få tjenesten og varselet tilbake.
        if (WorkoutTimers.isActive) WorkoutTimers.ensureService(app)
        restored?.let {
            ReminderScheduler.scheduleAll(app, reminders)
            refreshWidget()
            error = tr(
                "Welcome back! Your program and logs (${it.logs.size}) were restored from the backup.",
                "Velkommen tilbake! Programmet og loggene (${it.logs.size}) er hentet fra backupen.",
            )
        }
    }

    fun updateProfile(p: Profile) { profile = p; store.saveProfile(p) }
    fun updateAi(s: AiSettings) { ai = s; store.saveAi(s) }

    fun updateReminders(r: ReminderSettings) {
        reminders = r
        store.saveReminders(r)
        ReminderScheduler.scheduleAll(getApplication(), r)
    }

    fun dismissError() { error = null }

    private fun refreshWidget() = WorkoutWidgetProvider.updateAll(getApplication())

    /**
     * Hvis programmet byttes midt i en økt, finnes ikke dagen (og Avbryt-knappen) lenger: stopp klokka.
     * HIIT-økter står aldri i programmet, men er lagret i selve økta og fortsetter.
     */
    private fun dropOrphanSession() {
        val g = guided?.takeIf { canContinue(it, plan) }
        if (guided != null && g == null) saveGuided(null)
        val s = WorkoutTimers.session ?: return
        if (s.dayTitle != g?.dayTitle && plan?.days?.any { it.title == s.dayTitle } != true) stopSession()
    }

    /** Settene i en økt som ble glemt (ikke lagret på over 12 timer) legges i historikken, på dagen den ble gjort. */
    private fun saveForgotten(session: ActiveSession?) {
        val g = guided ?: return
        val day = dayFor(g)
        saveGuided(null)
        if (day == null || g.done.isEmpty() || session == null || session.dayTitle != g.dayTitle) return
        val end = g.lastSetAtMs.takeIf { it > session.startedAtMs } ?: (session.startedAtMs + estimateMinutes(day) * 60_000L)
        val log = SessionLog(
            dateOf(session.startedAtMs), g.dayTitle, guidedResults(g.done),
            durationMin = ((session.elapsedMs(end) + 30_000) / 60_000).toInt(),
            startedAtMs = session.startedAtMs,
            endedAtMs = end,
            hiit = day.hiit != null,
            loggedAtMs = System.currentTimeMillis(),
            note = g.note.trim(),
        )
        logs = insertLog(logs, log)
        store.saveLogs(logs)
        refreshWidget()
        error = tr(
            "“${g.dayTitle}” was never saved, so Rigg has added it to your history.",
            "«${g.dayTitle}» ble aldri lagret, så Rigg har lagt den i historikken.",
        )
    }

    private fun dateOf(ms: Long): String =
        java.time.Instant.ofEpochMilli(ms).atZone(java.time.ZoneId.systemDefault()).toLocalDate().toString()

    /** Før programmet byttes ut: sett som er gjort i en påbegynt økt lagres, i stedet for å bli borte med programmet. */
    private fun savePlannedWorkout() {
        val g = guided?.takeIf { it.day == null } ?: return
        val day = dayFor(g)
        if (day != null && g.done.isNotEmpty()) finishGuided(day) else discardGuided()
    }

    private fun setPlan(g: Generated) {
        savePlannedWorkout()
        plan = g.plan.copy(createdAt = LocalDate.now().toString())
        warnings = g.warnings
        planVersion++
        store.savePlan(plan)
        dropOrphanSession()
        refreshWidget()
    }

    /** Regelbasert. Instant og offline. */
    fun generateWithRules() {
        error = null
        setPlan(ProgramGenerator.generate(profile))
    }

    /** AI via API. Faller ikke tilbake stille: brukeren ser feilen. */
    fun generateWithAi() {
        error = null
        busy = true
        viewModelScope.launch {
            AiClient.generate(ai, profile)
                .onSuccess { setPlan(it) }
                .onFailure { error = it.message ?: tr("Unknown error", "Ukjent feil") }
            busy = false
        }
    }

    fun promptForClipboard(): String = AiClient.buildPrompt(profile)

    /** For "kopier prompt til chat, lim inn svaret"-flyten. */
    fun importPlan(raw: String): Boolean {
        error = null
        val r = AiClient.parsePlan(raw, profile)
        r.onSuccess { setPlan(it) }.onFailure { error = it.message ?: tr("Couldn't read the response", "Kunne ikke lese svaret") }
        return r.isSuccess
    }

    fun clearPlan() { plan = null; warnings = emptyList(); store.savePlan(null); dropOrphanSession(); refreshWidget() }

    /**
     * Loggfører en økt. [date] er satt når den føres i ettertid, på en annen dag: da brukes [minutes] som varighet, og en
     * økt som pågår nå, fortsetter urørt.
     */
    fun logSession(
        dayTitle: String,
        results: List<ExerciseResult> = emptyList(),
        hiit: Boolean = false,
        date: LocalDate? = null,
        minutes: Int = 0,
        note: String = "",
    ) {
        // Bruker øktklokka hvis den kjører for denne dagen, ellers det som er fylt inn (0 = ukjent varighet).
        val running = sessionTimer?.takeIf { date == null && it.dayTitle == dayTitle }
        val end = sessionEndMs(System.currentTimeMillis(), guided?.takeIf { it.dayTitle == dayTitle }?.lastSetAtMs ?: 0)
        val durationMin = running?.let { (it.elapsedSec(end) + 30) / 60 } ?: minutes
        val log = SessionLog(
            // Dagen økta startet, også når den varer over midnatt.
            running?.let { dateOf(it.startedAtMs) } ?: (date ?: LocalDate.now()).toString(), dayTitle, results, durationMin,
            startedAtMs = running?.startedAtMs ?: 0,
            endedAtMs = if (running != null) end else 0,
            hiit = hiit,
            loggedAtMs = System.currentTimeMillis(),
            note = note.trim(),
        )
        val updated = insertLog(logs, log)
        logs = updated
        if (results.any { it.sets.isNotEmpty() }) {
            shareLog = log
            when {
                // Klokkeslettet er ukjent når økta føres i ettertid: det velges i delingsbildet før den lastes opp eller får puls.
                date != null -> Unit
                // Venter litt på pulsen fra klokka før opplastingen, så den kommer med.
                strava.ready && strava.autoUpload -> uploadToStrava(log, waitForHeartRate = profile.heartRate)
                profile.heartRate -> fetchHeartRate(log, waitForWatch = true)
            }
        }
        store.saveLogs(updated)
        if (running != null) stopSession()
        if (date == null && guided?.dayTitle == dayTitle) saveGuided(null)
        refreshWidget()
        if (running != null && durationMin > 0 && profile.healthConnect) writeToHealthConnect(dayTitle, running.startedAtMs, end, hiit)
    }

    private fun writeToHealthConnect(title: String, startedAtMs: Long, endedAtMs: Long, hiit: Boolean) {
        val start = java.time.Instant.ofEpochMilli(startedAtMs)
        val end = java.time.Instant.ofEpochMilli(endedAtMs)
        viewModelScope.launch {
            HealthConnectSync.writeWorkout(getApplication(), title, start, end, hiit).onFailure {
                error = tr("Couldn't save the workout to Health Connect: ${it.message}", "Kunne ikke lagre økta i Health Connect: ${it.message}")
            }
        }
    }

    // ---------------------------------------------------------------- ØKTMODUS

    private fun saveGuided(g: GuidedWorkout?) {
        guided = g
        store.saveGuided(g)
    }

    /** Starter (eller åpner igjen) øktmodus for en dag. Øktklokka startes samtidig. */
    fun openGuided(day: WorkoutDay) {
        // En annen dag var i gang: lagre settene som ble gjort der før den nye starter.
        val old = guided
        if (old != null && old.dayTitle != day.title && old.done.isNotEmpty()) {
            dayFor(old)?.let { finishGuided(it) }
        }
        if (sessionTimer?.dayTitle != day.title) startSession(day.title)
        // Økter som ikke står i programmet (HIIT) lagres med, så de kan fortsette etter at appen er lukket.
        val inPlan = plan?.days?.any { it.title == day.title } == true
        if (guided?.dayTitle != day.title || (!inPlan && guided?.day != day)) {
            saveGuided(GuidedWorkout(day.title, day = if (inPlan) null else day))
        }
        guidedVisible = true
    }

    /** Økta en påbegynt øktmodus hører til: dagen i programmet, eller den lagrede (HIIT). */
    fun dayFor(g: GuidedWorkout): WorkoutDay? = g.day ?: plan?.days?.find { it.title == g.dayTitle }

    /** Starter en HIIT-økt med disse øvelsene. Avbryter ikke en annen påbegynt økt uten å lagre den. */
    fun startHiit(format: HiitFormat, exercises: List<Exercise>) {
        if (exercises.isEmpty()) return
        // En HIIT-økt som allerede er i gang, erstattes: settene som er gjort lagres først, ellers forkastes den.
        val old = guided
        if (old != null && old.dayTitle == Hiit.TITLE) {
            val oldDay = dayFor(old)
            if (old.done.isNotEmpty() && oldDay != null) {
                finishGuided(oldDay)
            } else {
                saveGuided(null)
                stopRestTimer()
                stopWork()
            }
        }
        openGuided(Hiit.day(format, exercises))
    }

    /** Starter nedtellingen for HIIT-øvelsen på [step]. */
    fun startHiitWork(step: Int) {
        val g = guided ?: return
        val day = dayFor(g) ?: return
        val h = day.hiit ?: return
        val st = sessionSteps(day).getOrNull(step) ?: return
        val name = ExerciseLibrary.get(st.pe.exerciseId)?.name ?: st.pe.exerciseId
        stopRestTimer()
        WorkoutTimers.startWork(getApplication(), WorkKind.SET, name, step, h.workSec)
    }

    private fun onRestEnded() {
        val g = guided ?: return
        val day = dayFor(g) ?: return
        if (day.hiit == null || !g.warmupDone || workTimer != null) return
        if (g.step < sessionSteps(day).size) startHiitWork(g.step)
    }

    fun updateGuided(g: GuidedWorkout) {
        // Går man til et annet sett mens planken teller, hører ikke nedtellingen til lenger.
        val w = workTimer
        if (w != null && w.kind == WorkKind.SET && w.index != g.step) stopWork()
        saveGuided(g)
    }

    // ---------------------------------------------------------------- OPPVARMING OG TIDSSETT
    // Nedtellingen ligger i WorkoutTimers, så den fortsetter når øktmodus skjules.

    val workTimer: WorkTimer? get() = WorkoutTimers.work

    private fun guidedDay(): WorkoutDay? = guided?.let { dayFor(it) }

    /** Oppvarmingen til [day]. Skifter med antall loggførte økter, så den varierer, men er lik gjennom én økt. */
    fun warmupItems(day: WorkoutDay): List<WarmupItem> = warmupFor(day, profile.equipment, logs.size)

    /** Starter nedtellingen for oppvarmingsøvelsen man står på. */
    fun startWarmup() {
        val g = guided ?: return
        val day = guidedDay() ?: return
        val item = warmupItems(day).getOrNull(g.warmupIndex) ?: return
        WorkoutTimers.startWork(getApplication(), WorkKind.WARMUP, item.name, g.warmupIndex, item.seconds)
    }

    /** Neste oppvarmingsøvelse med en gang (eller ferdig med oppvarmingen etter den siste). */
    fun nextWarmup() {
        val g = guided ?: return
        advanceWarmup(g, g.warmupIndex)
    }

    fun skipWarmup() {
        val g = guided ?: return
        if (workTimer?.kind == WorkKind.WARMUP) stopWork()
        saveGuided(g.copy(warmupDone = true))
    }

    private fun advanceWarmup(g: GuidedWorkout, from: Int) {
        val day = guidedDay() ?: return
        val items = warmupItems(day)
        val next = from + 1
        if (next < items.size) {
            saveGuided(g.copy(warmupIndex = next))
            WorkoutTimers.startWork(getApplication(), WorkKind.WARMUP, items[next].name, next, items[next].seconds)
        } else {
            if (workTimer?.kind == WorkKind.WARMUP) stopWork()
            saveGuided(g.copy(warmupDone = true, warmupIndex = items.size))
        }
    }

    /** Starter nedtellingen for et tidssett (planke, veggsitt ...). Vekten lagres med, så settet kan logges uten skjermen. */
    fun startTimedSet(step: Int, label: String, seconds: Int, weightKg: Double?, perSide: Boolean = false) =
        WorkoutTimers.startWork(getApplication(), WorkKind.SET, label, step, seconds, weightKg, perSide)

    /** Stopper tidssettet før tiden og logger tiden som ble holdt (per side: på siden man var på). */
    fun stopTimedSetEarly() {
        val w = workTimer?.takeIf { it.kind == WorkKind.SET } ?: return
        val held = when (w.side) {
            WorkSide.SWITCH -> w.holdSeconds
            else -> (w.totalSeconds - w.secondsLeft()).coerceAtLeast(0)
        }
        stopWork()
        guidedDay()?.let { completeSet(it, w.index, held, w.weightKg) }
    }

    fun stopWork() = WorkoutTimers.stopWork(getApplication())

    /** Logger et sett i øktmodus, går til neste og starter hvilen etter det. */
    fun completeSet(day: WorkoutDay, stepIndex: Int, value: Int, weightKg: Double?) {
        val g = guided ?: return
        val steps = sessionSteps(day)
        val step = steps.getOrNull(stepIndex) ?: return
        val slot = step.exerciseNo - 1
        val done = g.done.filterNot { it.slot == slot && it.setIndex == step.setIndex } +
            DoneSet(step.pe.exerciseId, slot, step.setIndex, value, weightKg)
        saveGuided(g.copy(step = stepIndex + 1, done = done, lastSetAtMs = System.currentTimeMillis()))
        if (step.restAfter > 0 && stepIndex + 1 < steps.size) startRestTimer(step.restAfter)
    }

    private fun onWorkFinished() {
        val w = WorkoutTimers.takeFinishedWork(getApplication()) ?: return
        val g = guided ?: return
        when (w.kind) {
            WorkKind.WARMUP -> if (!g.warmupDone && w.index == g.warmupIndex) advanceWarmup(g, w.index)
            WorkKind.SET -> if (w.index == g.step) guidedDay()?.let { completeSet(it, w.index, w.holdSeconds, w.weightKg) }
        }
    }

    /** Skjuler øktmodus uten å avslutte økta (klokka og settene beholdes). */
    fun hideGuided() { guidedVisible = false }

    /** Historikken som egen skjerm. [historyStart]: åpne rett på denne økta (null = lista). */
    var historyOpen by mutableStateOf(false); private set
    var historyStart by mutableStateOf<SessionLog?>(null); private set
    /** Vis bare uka som starter denne mandagen (fra søylene på Fremgang), null = alt. */
    var historyWeek by mutableStateOf<java.time.LocalDate?>(null); private set

    fun openHistory(start: SessionLog? = null, week: java.time.LocalDate? = null) {
        historyStart = start
        historyWeek = week
        historyOpen = true
    }

    fun closeHistory() {
        historyOpen = false
        historyStart = null
        historyWeek = null
    }

    /** Viser øktmodus igjen etter [hideGuided], f.eks. fra hvilebaren. Gjør ingenting uten en påbegynt økt. */
    fun showGuided() {
        val g = guided ?: return
        if (dayFor(g) != null) guidedVisible = true
    }

    /** Lagrer settene som er gjort som en vanlig logg, og avslutter økta. */
    fun finishGuided(day: WorkoutDay) {
        val g = guided ?: return
        val results = guidedResults(g.done)
        stopRestTimer()
        stopWork()
        logSession(day.title, results, hiit = day.hiit != null, note = g.note)
    }

    /** Avbryter økta uten å logge noe. */
    fun discardGuided() {
        saveGuided(null)
        stopRestTimer()
        stopWork()
        stopSession()
    }

    // ---------------------------------------------------------------- NESTE BLOKK

    fun startNextBlock() {
        val current = plan ?: return
        savePlannedWorkout() // først, så settene teller med når blokka lages
        setPlan(nextBlock(current, logs, profile))
    }

    fun undoLastLog() {
        lastLogged(logs)?.let { deleteLog(it) }
    }

    /** Retter en loggført økt. Gir den rettede loggen (nøkkelen fra [logKey] er da en annen), eller null hvis den ikke kan endres nå. */
    fun editLog(log: SessionLog, date: LocalDate, durationMin: Int, results: List<ExerciseResult>, note: String): SessionLog? {
        val key = logKey(log)
        val idx = logs.indexOfFirst { logKey(it) == key }
        if (idx == -1) return null
        if (stravaUploads[key] is StravaUpload.Working) {
            error = tr("The workout is being uploaded to Strava. Try again in a moment.", "Økta lastes opp til Strava nå. Prøv igjen om litt.")
            return null
        }
        val old = logs[idx]
        val updated = old.edited(date, durationMin, results, newNote = note)
        if (updated == old) return old
        val rest = logs.toMutableList().also { it.removeAt(idx) }
        logs = if (updated.date == old.date) rest.also { it.add(idx, updated) } else insertLog(rest, updated)
        store.saveLogs(logs)
        if (shareLog?.let { logKey(it) } == key) shareLog = updated
        refreshWidget()
        // Det som ventet på pulsen fra klokka, starter på nytt med den rettede loggen.
        when {
            stravaUploads[key] is StravaUpload.WaitingForHeartRate -> {
                stravaJobs.remove(key)?.cancel()
                stravaUploads = stravaUploads - key
                uploadToStrava(updated, waitForHeartRate = true)
            }
            key in heartRateLoading -> fetchHeartRate(updated, waitForWatch = true)
            old.avgHr != null && updated.avgHr == null && profile.heartRate -> fetchHeartRate(updated)
        }
        return updated
    }

    fun deleteLog(log: SessionLog) {
        val idx = logs.indexOf(log)
        if (idx == -1) return
        logs = logs.toMutableList().also { it.removeAt(idx) }
        store.saveLogs(logs)
        refreshWidget()
    }

    /** Bytter ut en øvelse i en gitt dag med en annen, uten å røre resten av programmet. */
    fun swapExercise(dayTitle: String, oldExerciseId: String, newExercise: Exercise) {
        val current = plan ?: return
        val newReps = ProgramGenerator.suggestedReps(newExercise, profile)
        val updatedDays = current.days.map { day ->
            if (day.title != dayTitle) return@map day
            day.copy(
                exercises = day.exercises.map { pe ->
                    if (pe.exerciseId == oldExerciseId) {
                        pe.copy(exerciseId = newExercise.id, reps = newReps, tip = newExercise.note)
                    } else pe
                },
            )
        }
        plan = current.copy(days = updatedDays)
        store.savePlan(plan)
    }

    /** Manuell justering av sett/reps/pause for én øvelse i en gitt dag. */
    fun updateExercise(dayTitle: String, exerciseId: String, sets: Int, reps: String, restSec: Int) {
        val current = plan ?: return
        val updatedDays = current.days.map { day ->
            if (day.title != dayTitle) return@map day
            day.copy(
                exercises = day.exercises.map { pe ->
                    if (pe.exerciseId == exerciseId) pe.copy(sets = sets, reps = reps, restSec = restSec) else pe
                },
            )
        }
        plan = current.copy(days = updatedDays)
        store.savePlan(plan)
    }

    // ---------------------------------------------------------------- ØKTKLOKKE OG HVILETIMER
    // Selve nedtellingen, lydene og varselet håndteres av WorkoutTimerService.

    /** Starter øktklokka, så varigheten logges automatisk når man trykker "Logg økt". */
    fun startSession(dayTitle: String) = WorkoutTimers.startSession(getApplication(), dayTitle)

    /** Avbryter øktklokka uten å logge noe. */
    fun stopSession() = WorkoutTimers.stopSession(getApplication())

    fun startRestTimer(seconds: Int) = WorkoutTimers.startRest(getApplication(), seconds)

    fun addRestSeconds(delta: Int) = WorkoutTimers.addRest(getApplication(), delta)

    fun stopRestTimer() = WorkoutTimers.stopRest(getApplication())

    // ---------------------------------------------------------------- STRAVA

    /** Identifiserer en logg uavhengig av om den er lastet opp (stravaActivityId endres underveis). */
    fun logKey(log: SessionLog): String = "${log.date}|${log.dayTitle}|${log.startedAtMs}|${log.results.hashCode()}"

    fun updateStrava(s: StravaSettings) {
        strava = s
        store.saveStrava(s)
    }

    /** Kalles når Strava sender oss tilbake etter innloggingen (rigg://localhost/strava?code=...). */
    fun finishStravaLogin(code: String?, errorParam: String?, scope: String?) {
        if (code == null) {
            if (errorParam != null) error = tr("Strava login was cancelled.", "Innloggingen til Strava ble avbrutt.")
            return
        }
        if (scope != null && "activity:write" !in scope) {
            error = tr(
                "Rigg needs permission to upload activities. Connect again and keep that box ticked.",
                "Rigg trenger tillatelse til å laste opp aktiviteter. Koble til på nytt og la den boksen være krysset av.",
            )
            return
        }
        viewModelScope.launch {
            runCatching { StravaClient.exchangeCode(strava, code) }
                .onSuccess { updateStrava(it) }
                .onFailure { error = tr("Couldn't connect to Strava: ${it.message}", "Kunne ikke koble til Strava: ${it.message}") }
        }
    }

    fun disconnectStrava() = updateStrava(strava.copy(accessToken = "", refreshToken = "", expiresAt = 0, athleteName = ""))

    // ---------------------------------------------------------------- PULS

    /** Henting av puls som pågår (nøkkel: [logKey]), så knappen kan vise det. */
    var heartRateLoading by mutableStateOf<Set<String>>(emptySet()); private set

    /** Pulsmålingene fra Health Connect for tidsrommet økta varte. Tom hvis puls er slått av eller ingen finnes. */
    private suspend fun heartRateFor(log: SessionLog): List<HrSample> {
        if (!profile.heartRate) return emptyList()
        val start = StrengthFit.startMsFor(log)
        val end = start + StrengthFit.elapsedSecFor(log) * 1000L
        return HealthConnectSync.readHeartRate(getApplication(), java.time.Instant.ofEpochMilli(start), java.time.Instant.ofEpochMilli(end))
    }

    /**
     * Henter puls til en logget økt og lagrer snitt og maks i loggen. [waitForWatch]: rett etter økta har klokka
     * sjelden rukket å synke, så da prøves det i opptil fem minutter uten å melde feil om den ikke kommer.
     */
    fun fetchHeartRate(log: SessionLog, waitForWatch: Boolean = false) {
        val key = logKey(log)
        if (key in heartRateLoading) return
        heartRateLoading = heartRateLoading + key
        viewModelScope.launch {
            var samples = heartRateFor(log)
            if (waitForWatch) repeat(10) {
                if (samples.isNotEmpty()) return@repeat
                kotlinx.coroutines.delay(30_000)
                samples = heartRateFor(log)
            }
            heartRateLoading = heartRateLoading - key
            if (samples.isEmpty()) {
                if (!waitForWatch) error = tr(
                    "No heart rate found for this workout in Health Connect yet. Sync the watch and try again.",
                    "Fant ingen puls for denne økta i Health Connect ennå. Synk klokka og prøv igjen.",
                )
            } else {
                saveHeartRate(key, samples)
            }
        }
    }

    private fun saveHeartRate(key: String, samples: List<HrSample>) {
        val (avg, max) = hrStats(samples) ?: return
        updateLog(key) { it.copy(avgHr = avg, maxHr = max) }
    }

    /** Endrer en logg (finnes via [logKey]) og lagrer, også i økta som vises som bilde. */
    private fun updateLog(key: String, change: (SessionLog) -> SessionLog): SessionLog? {
        val idx = logs.indexOfFirst { logKey(it) == key }
        if (idx == -1) return null
        val updated = change(logs[idx])
        logs = logs.toMutableList().also { it[idx] = updated }
        store.saveLogs(logs)
        if (shareLog?.let { logKey(it) } == key) shareLog = updated
        return updated
    }

    // ---------------------------------------------------------------- KLOKKESLETT FOR ELDRE LOGGER
    // Logger fra før Rigg lagret klokkeslett har bare dato. Da brukes klokkas økt i Health Connect, eller tiden du velger.

    /** Setter start (og slutt) for økta. Pulsen hentes på nytt for det nye tidsrommet. */
    fun setStartTime(log: SessionLog, startMs: Long, endMs: Long = startMs + StrengthFit.elapsedSecFor(log) * 1000L) {
        val updated = updateLog(logKey(log)) { it.copy(startedAtMs = startMs, endedAtMs = endMs, avgHr = null, maxHr = null) } ?: return
        if (profile.heartRate) fetchHeartRate(updated)
    }

    /** Leter etter klokkas styrkeøkt samme dag i Health Connect. [onResult] får true hvis tiden ble satt. */
    fun findStartTimeInHealthConnect(log: SessionLog, onResult: (Boolean) -> Unit) {
        viewModelScope.launch {
            val date = runCatching { LocalDate.parse(log.date) }.getOrNull()
            val found = date?.let { HealthConnectSync.findStrengthWorkout(getApplication(), it, log.durationMin) }
            if (found != null) setStartTime(log, found.first.toEpochMilli(), found.second.toEpochMilli())
            onResult(found != null)
        }
    }

    /** Sjekker om økta (lastet opp tidligere) fortsatt ligger på Strava, før den eventuelt lastes opp igjen. */
    fun checkStravaActivity(activityId: Long, onResult: (StravaClient.ActivityStatus) -> Unit) {
        viewModelScope.launch {
            val status = runCatching {
                val s = StravaClient.freshToken(strava)
                if (s != strava) updateStrava(s)
                StravaClient.activityStatus(s.accessToken, activityId)
            }.getOrDefault(StravaClient.ActivityStatus.UNKNOWN)
            onResult(status)
        }
    }

    /**
     * Laster opp økta til Strava som FIT-fil med riktige øvelser (og puls, hvis den finnes). Status havner i
     * [stravaUploads]. Med [waitForHeartRate] ventes det opptil fem minutter på at klokka har synket pulsen til
     * Health Connect; finnes den fortsatt ikke, lastes økta opp uten.
     *
     * [reupload]: lastes opp på nytt (f.eks. etter at aktiviteten ble slettet i Strava). Får en ny external_id,
     * ellers kan Strava avvise den som en kopi av den gamle.
     */
    fun uploadToStrava(log: SessionLog, waitForHeartRate: Boolean = false, reupload: Boolean = false) {
        if (!strava.ready) return
        val key = logKey(log)
        if (stravaUploads[key] is StravaUpload.Working || stravaUploads[key] is StravaUpload.WaitingForHeartRate) return
        stravaJobs[key] = viewModelScope.launch {
            var samples = heartRateFor(log)
            if (waitForHeartRate && samples.isEmpty()) {
                stravaUploads = stravaUploads + (key to StravaUpload.WaitingForHeartRate)
                repeat(10) {
                    if (samples.isNotEmpty() || stravaUploads[key] !is StravaUpload.WaitingForHeartRate) return@repeat
                    kotlinx.coroutines.delay(30_000)
                    samples = heartRateFor(log)
                }
            }
            if (samples.isNotEmpty()) saveHeartRate(key, samples)
            stravaUploads = stravaUploads + (key to StravaUpload.Working)
            runCatching {
                val s = StravaClient.freshToken(strava)
                if (s != strava) updateStrava(s)
                val externalId = "rigg-${StrengthFit.startMsFor(log)}" + if (reupload) "-${System.currentTimeMillis() / 1000}" else ""
                val description = StravaClient.describe(log)
                // Først Stravas eget JSON-format (Stravas øvelsesnavn, f.eks. rumensk markløft med manualer).
                // Avviser Strava fila, prøves FIT-fila (Garmins øvelsesnavn) i stedet.
                // Først full JSON, så en enklere JSON (uten sport_type og puls), til slutt FIT. Feilene vises etterpå.
                val errors = mutableListOf<String>()
                var done: StravaUpload.Done? = null
                // JSON er slått av: Strava avviste fila (oktober 2026), og hvert forsøk ga bare ventetid og en feilmelding.
                // Sett STRAVA_JSON = true for å prøve igjen.
                for ((minimal, suffix) in if (STRAVA_JSON) listOf(false to "", true to "-j2") else emptyList()) {
                    val json = withContext(Dispatchers.Default) {
                        StravaJson.forLog(log, samples, minimal = minimal).toByteArray(Charsets.UTF_8)
                    }
                    try {
                        done = StravaUpload.Done(StravaClient.upload(s.accessToken, json, "json", log.dayTitle, description, externalId + suffix))
                        break
                    } catch (e: StravaException) {
                        errors += e.message ?: "?"
                    }
                }
                done ?: run {
                    val fit = withContext(Dispatchers.Default) { StrengthFit.forLog(log, samples) }
                    val id = StravaClient.upload(s.accessToken, fit, "fit", log.dayTitle, description, "$externalId-fit")
                    StravaUpload.Done(id, jsonError = errors.distinct().joinToString(" / ").ifBlank { null })
                }
            }.onSuccess { done ->
                markUploaded(key, done.activityId)
                stravaUploads = stravaUploads + (key to done)
            }.onFailure { e ->
                val result = when {
                    // Første opplasting som Strava allerede har fra Rigg (samme fil): den er der, så det er greit.
                    e is StravaDuplicateException && !reupload && e.activityId == log.stravaActivityId -> StravaUpload.Done(e.activityId)
                    e is StravaDuplicateException -> StravaUpload.Failed(
                        tr(
                            "Strava rejected it as a copy of an activity with the same start time (probably from the watch). Delete that one in Strava and try again.",
                            "Strava avviste den som en kopi av en aktivitet med samme starttid (trolig fra klokka). Slett den i Strava og prøv igjen.",
                        ),
                        duplicateOf = e.activityId,
                    )
                    else -> StravaUpload.Failed(e.message ?: tr("Upload failed", "Opplastingen feilet"))
                }
                if (result is StravaUpload.Done) markUploaded(key, result.activityId)
                stravaUploads = stravaUploads + (key to result)
            }
        }
    }

    private companion object {
        const val STRAVA_JSON = false
    }

    /** Hopper over ventingen på puls og laster opp med en gang. */
    fun uploadNowWithoutWaiting(log: SessionLog) {
        val key = logKey(log)
        if (stravaUploads[key] is StravaUpload.WaitingForHeartRate) stravaUploads = stravaUploads - key
    }

    private fun markUploaded(key: String, activityId: Long) = updateLog(key) { it.copy(stravaActivityId = activityId) }

    fun pauseTimers() = WorkoutTimers.pause(getApplication())

    fun resumeTimers() = WorkoutTimers.resume(getApplication())

    // ---------------------------------------------------------------- BACKUP / EKSPORT

    /** Fila Rigg holder oppdatert av seg selv (null = ikke valgt). */
    var backupFile by mutableStateOf(store.loadBackupFile()); private set

    /** Oppdaterer de automatiske backupene hvis noe er endret. Kalles når appen legges bort. */
    fun backUp() = AutoBackup.update(getApplication(), store) { viewModelScope.launch { backupFile = store.loadBackupFile() } }

    /** Velger [uri] som fila Rigg holder oppdatert, og lagrer til den med en gang. */
    fun chooseBackupFile(uri: Uri) {
        val resolver = getApplication<Application>().contentResolver
        val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        // Uten varig tilgang ville backupen sluttet å virke neste gang telefonen startes.
        runCatching { resolver.takePersistableUriPermission(uri, flags) }.onFailure {
            error = tr(
                "This app doesn't let Rigg update the file later. Choose another location.",
                "Denne lagringsappen lar ikke Rigg oppdatere fila senere. Velg et annet sted.",
            )
            return
        }
        backupFile?.takeIf { it.uri != uri.toString() }?.let { releaseBackupFile(it) }
        val name = runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
        }.getOrNull().orEmpty()
        backupFile = BackupFile(uri.toString(), name)
        store.saveBackupFile(backupFile)
        backUp()
    }

    /** Slutter å oppdatere fila. Den blir liggende der den er. */
    fun stopBackupFile() {
        backupFile?.let { releaseBackupFile(it) }
        backupFile = null
        store.saveBackupFile(null)
    }

    private fun releaseBackupFile(b: BackupFile) {
        val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        runCatching { getApplication<Application>().contentResolver.releasePersistableUriPermission(Uri.parse(b.uri), flags) }
    }

    fun importJson(text: String): Boolean {
        val bundle = decodeBackup(text) ?: return false
        // Health Connect krever tillatelse på denne telefonen, så de valgene hentes ikke fra fila.
        store.saveAll(bundle.copy(profile = bundle.profile.copy(healthConnect = profile.healthConnect, heartRate = profile.heartRate)))
        profile = store.loadProfile()
        plan = bundle.plan
        logs = bundle.logs
        reminders = bundle.reminders
        ReminderScheduler.scheduleAll(getApplication(), reminders)
        planVersion++
        dropOrphanSession()
        refreshWidget()
        return true
    }

    fun exportTo(uri: Uri) {
        runCatching { AutoBackup.writeText(getApplication(), uri, encodeBackup(ExportBundle(profile, plan, logs, reminders))) }
            .onFailure { error = tr("Export failed: ${it.message}", "Kunne ikke eksportere: ${it.message}") }
    }

    fun importFrom(uri: Uri) {
        runCatching {
            val text = getApplication<Application>().contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() }
                ?: throw IllegalStateException(tr("No data found in the file", "Fant ingen data i filen"))
            if (!importJson(text)) throw IllegalStateException(tr("The file doesn't look like a valid backup", "Filen så ikke ut som en gyldig backup"))
        }.onFailure { error = it.message ?: tr("Import failed", "Kunne ikke importere") }
    }
}
