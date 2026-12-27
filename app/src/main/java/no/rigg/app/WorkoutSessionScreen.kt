package no.rigg.app

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog

/**
 * Øktmodus: økta gjennomføres ett sett om gangen. Oppvarming først, så hvert sett med forslag fra forrige gang,
 * hvilen vises som en stor nedtelling mellom settene, og tidsøvelser får en egen nedtelling.
 * Skjermen holdes på så lenge den vises.
 */
@Composable
fun WorkoutSessionScreen(vm: AppViewModel, day: WorkoutDay, state: GuidedWorkout) {
    val view = LocalView.current
    DisposableEffect(Unit) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
    val steps = remember(day) { sessionSteps(day) }
    val warmup = remember(day, vm.profile.equipment, vm.logs.size) { vm.warmupItems(day) }
    var confirmExit by remember { mutableStateOf(false) }
    val colors = MaterialTheme.colorScheme
    // Tilbake-knappen skjuler øktmodus (økta fortsetter), i stedet for å lukke appen midt i et sett.
    BackHandler { vm.hideGuided() }

    Column(Modifier.fillMaxSize().padding(horizontal = 20.dp)) {
        // Topplinje: avslutt, dagen og klokka, skjul.
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = { confirmExit = true }) {
                Icon(RiggIcons.Close, contentDescription = tr("End", "Avslutt"), tint = colors.onSurfaceVariant)
            }
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Text(day.title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                vm.sessionTimer?.takeIf { it.dayTitle == day.title }?.let {
                    PauseClock(it, paused = vm.timersPaused, onToggle = { if (vm.timersPaused) vm.resumeTimers() else vm.pauseTimers() })
                }
            }
            IconButton(onClick = { vm.hideGuided() }) {
                Icon(RiggIcons.ChevronDown, contentDescription = tr("Hide", "Skjul"), tint = colors.onSurfaceVariant)
            }
        }
        Spacer(Modifier.height(10.dp))
        StepProgress(steps.size, state.step)
        Spacer(Modifier.height(14.dp))

        val resting = vm.restTimer
        val paused = vm.timersPaused
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when {
                !state.warmupDone && warmup.isNotEmpty() ->
                    WarmupView(vm, warmup, state)
                resting != null && state.step in 1 until steps.size ->
                    RestView(vm, resting, steps, state, day.hiit)
                state.step < steps.size && day.hiit != null -> key(state.step) {
                    HiitSetView(vm, day.hiit, steps, state)
                }
                state.step < steps.size -> key(state.step) {
                    SetView(vm, day, steps, state)
                }
                else -> SummaryView(vm, day, state)
            }
            if (paused) PausedOverlay(vm, onResume = { vm.resumeTimers() })
        }
    }

    if (confirmExit) {
        AlertDialog(
            onDismissRequest = { confirmExit = false },
            title = { Text(tr("End the workout?", "Avslutte økta?")) },
            text = {
                Text(
                    tr(
                        "You can save the sets you've done so far, or discard the workout.",
                        "Du kan lagre settene du har gjort så langt, eller forkaste økta.",
                    ),
                )
            },
            confirmButton = {
                TextButton(onClick = { confirmExit = false; vm.finishGuided(day) }) { Text(tr("Save", "Lagre")) }
            },
            dismissButton = {
                Row {
                    TextButton(onClick = { confirmExit = false; vm.discardGuided() }) { Text(tr("Discard", "Forkast")) }
                    TextButton(onClick = { confirmExit = false }) { Text(tr("Continue", "Fortsett")) }
                }
            },
        )
    }
}

/** Øktklokka med pauseknapp: trykk for å sette alt (klokke, hvile, oppvarming, tidsøvelser) på pause. */
@Composable
private fun PauseClock(session: ActiveSession, paused: Boolean, onToggle: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Row(
        Modifier.padding(top = 2.dp).clip(CircleShape)
            .then(if (paused) Modifier.background(colors.primary) else Modifier.border(1.dp, colors.outline, CircleShape))
            .clickable(onClick = onToggle)
            .semantics { contentDescription = if (paused) tr("Resume", "Fortsett") else tr("Pause", "Pause") }
            .padding(start = 10.dp, end = 12.dp, top = 3.dp, bottom = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        val tint = if (paused) colors.onPrimary else colors.onSurfaceVariant
        Icon(if (paused) RiggIcons.Play else RiggIcons.Pause, contentDescription = null, tint = tint, modifier = Modifier.size(14.dp))
        SessionClock(session, style = MaterialTheme.typography.titleMedium.copy(fontFamily = Condensed, letterSpacing = 0.6.sp), color = tint)
    }
}

/** Dekker økta mens den står på pause, så ingenting trykkes ved et uhell. */
@Composable
private fun PausedOverlay(vm: AppViewModel, onResume: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Box(
        Modifier.fillMaxSize().background(colors.background.copy(alpha = 0.94f))
            // Fanger trykk, så knappene bak ikke kan brukes.
            .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null, onClick = {}),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Box(Modifier.size(84.dp).clip(CircleShape).background(colors.primaryContainer), contentAlignment = Alignment.Center) {
                Icon(RiggIcons.Pause, contentDescription = null, tint = colors.onPrimaryContainer, modifier = Modifier.size(36.dp))
            }
            Text(tr("Paused", "Pause"), style = MaterialTheme.typography.displaySmall)
            vm.workTimer?.takeIf { !it.finished }?.let {
                Text(
                    "${it.label}: " + tr("${formatDuration(it.secondsLeft())} left", "${formatDuration(it.secondsLeft())} igjen"),
                    style = MaterialTheme.typography.bodyLarge,
                    color = colors.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
            }
            vm.restTimer?.let {
                Text(
                    tr("Rest: ${formatDuration(it.secondsLeft())} left", "Hvile: ${formatDuration(it.secondsLeft())} igjen"),
                    style = MaterialTheme.typography.bodyLarge,
                    color = colors.onSurfaceVariant,
                )
            }
            Text(
                tr("The clock stands still until you continue.", "Klokka står stille til du fortsetter."),
                style = MaterialTheme.typography.bodyMedium,
                color = colors.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(4.dp))
            BigButton(tr("Continue", "Fortsett"), onClick = onResume, icon = RiggIcons.Play, modifier = Modifier.padding(horizontal = 24.dp))
        }
    }
}

/** Én bit per sett: gjort (rust), nå (lys), igjen (grå). */
@Composable
private fun StepProgress(count: Int, current: Int) {
    if (count == 0) return
    val colors = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(if (count > 24) 2.dp else 3.dp)) {
        repeat(count) { i ->
            Box(
                Modifier.weight(1f).height(5.dp).clip(RoundedCornerShape(3.dp)).background(
                    when {
                        i < current -> colors.secondary
                        i == current -> colors.onSurface
                        else -> colors.surfaceContainerHighest
                    },
                ),
            )
        }
    }
}

@Composable
private fun RoundButton(text: String, contentDescription: String, onClick: () -> Unit, size: Int = 60) {
    OutlinedButton(
        onClick = onClick,
        modifier = Modifier.size(size.dp).semantics { this.contentDescription = contentDescription },
        shape = CircleShape,
        contentPadding = PaddingValues(0.dp),
        border = BorderStroke(1.5.dp, MaterialTheme.colorScheme.outline),
        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.onSurface),
    ) { Text(text, fontSize = 26.sp, fontFamily = BodyFont) }
}

// ---------------------------------------------------------------- OPPVARMING

@Composable
private fun WarmupView(vm: AppViewModel, items: List<WarmupItem>, state: GuidedWorkout) {
    val index = state.warmupIndex.coerceIn(0, items.lastIndex)
    // Nedtellingen ligger i WorkoutTimers (fortsetter når øktmodus skjules, pipene kommer fra tjenesten).
    val timer = vm.workTimer?.takeIf { it.kind == WorkKind.WARMUP && it.index == index && !it.finished }
    @Suppress("UNUSED_VARIABLE")
    val tick = rememberTick(active = timer != null, periodMs = 200L)
    val left = timer?.secondsLeft()

    val colors = MaterialTheme.colorScheme
    val item = items[index]
    var preview by remember { mutableStateOf<WarmupItem?>(null) }
    preview?.let { WarmupInfoDialog(it, onDismiss = { preview = null }) }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        SectionLabel(tr("Warm-up · about ${(items.sumOf { it.seconds } + 30) / 60} min", "Oppvarming · ca. ${(items.sumOf { it.seconds } + 30) / 60} min"))
        Text(item.name, style = MaterialTheme.typography.headlineMedium)

        // Scenen med figuren og nedtellingen.
        Row(
            Modifier.fillMaxWidth().height(190.dp).clip(RoundedCornerShape(24.dp)).background(colors.surfaceVariant)
                .padding(end = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            key(index) {
                Figure3d(item.figure, Modifier.size(190.dp).clip(RoundedCornerShape(24.dp)), animate = true)
            }
            Text(
                formatDuration(left ?: item.seconds),
                style = MaterialTheme.typography.displayLarge,
                color = if (timer != null && !timer.paused) colors.onSurface else colors.onSurfaceVariant,
                modifier = Modifier.weight(1f),
                textAlign = TextAlign.Center,
            )
        }
        val context = LocalContext.current
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            TextButton(onClick = { openVideoSearch(context, item.video) }) {
                Icon(RiggIcons.Play, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(6.dp))
                Text(tr("Watch video", "Se video"))
            }
        }
        items.forEachIndexed { i, w ->
            val current = i == index
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp))
                    .background(if (current) colors.primaryContainer else colors.surfaceContainer)
                    .clickable { preview = w }
                    .padding(horizontal = 10.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Figure3dTile(w.figure, size = 36.dp)
                Text(
                    w.name,
                    Modifier.weight(1f),
                    style = MaterialTheme.typography.bodyLarge,
                    fontWeight = if (current) FontWeight.SemiBold else FontWeight.Normal,
                    color = when {
                        current -> colors.onPrimaryContainer
                        i < index -> colors.onSurfaceVariant
                        else -> colors.onSurface
                    },
                )
                if (i < index) CheckDot(18.dp)
                else Text(formatDuration(w.seconds), style = MaterialTheme.typography.bodyMedium, color = colors.onSurfaceVariant)
            }
        }
        Spacer(Modifier.height(8.dp))
        if (timer == null) {
            BigButton(
                if (index == 0) tr("Start warm-up", "Start oppvarming") else tr("Continue warm-up", "Fortsett oppvarmingen"),
                onClick = { vm.startWarmup() },
                icon = RiggIcons.Play,
            )
        } else {
            // Neste øvelse med en gang.
            BigButton(tr("Next", "Neste"), onClick = { vm.nextWarmup() })
        }
        TextButton(onClick = { vm.skipWarmup() }, modifier = Modifier.align(Alignment.CenterHorizontally)) {
            Text(tr("Skip warm-up", "Hopp over oppvarming"))
        }
    }
}

/** Oppvarmingsøvelsen i stort, animert, med navn og tid. Åpnes ved å trykke på en øvelse i lista. */
@Composable
private fun WarmupInfoDialog(item: WarmupItem, onDismiss: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Dialog(onDismissRequest = onDismiss) {
        Column(
            Modifier.clip(RoundedCornerShape(24.dp)).background(colors.surfaceContainer).padding(20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Figure3d(item.figure, Modifier.size(220.dp).clip(RoundedCornerShape(20.dp)), animate = true)
            Text(item.name, style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
            Text(
                tr("Warm-up · ${formatDuration(item.seconds)}", "Oppvarming · ${formatDuration(item.seconds)}"),
                style = MaterialTheme.typography.bodyMedium,
                color = colors.onSurfaceVariant,
            )
            val context = LocalContext.current
            OutlinedButton(onClick = { openVideoSearch(context, item.video) }) { Text(tr("Watch video", "Se video")) }
            TextButton(onClick = onDismiss) { Text(tr("Close", "Lukk")) }
        }
    }
}

// ---------------------------------------------------------------- ETT SETT

@Composable
private fun SetView(vm: AppViewModel, day: WorkoutDay, steps: List<WorkStep>, state: GuidedWorkout) {
    val step = steps[state.step]
    val pe = step.pe
    val slot = step.exerciseNo - 1
    val ex = ExerciseLibrary.get(pe.exerciseId)
    if (ex == null) {
        // Ukjent øvelse (f.eks. fra et gammelt AI-program): hopp over.
        LaunchedEffect(Unit) { vm.updateGuided(state.copy(step = state.step + 1)) }
        return
    }
    val colors = MaterialTheme.colorScheme
    val weights = remember(ex, vm.profile) { weightOptions(ex, vm.profile) }
    // Er øvelsen byttet ut i programmet underveis, gjelder ikke vekten fra den gamle.
    val doneHere = state.done.filter { it.slot == slot && it.exerciseId == ex.id }
    val previous = doneHere.find { it.setIndex == step.setIndex }
    val target = remember(step) { setTarget(ex, pe, step.setIndex, vm.logs, weights) }
    val lastTime = remember(ex) { lastSetSummary(vm.logs, ex) }
    val lastWeight = remember(ex) { ProgressionAdvisor.lastResult(vm.logs, ex.id)?.sets?.mapNotNull { it.weightKg }?.maxOrNull() }
    // Samme sett gjort tidligere i økta (tilbake-knappen) vinner; ellers forrige sett i dag; ellers forslaget.
    val earlierToday = doneHere.filter { it.setIndex < step.setIndex }.maxByOrNull { it.setIndex }
    // rememberSaveable: tallene man har stilt inn overlever at telefonen snus.
    var reps by rememberSaveable { mutableIntStateOf(previous?.reps ?: target.reps) }
    var weight by rememberSaveable { mutableStateOf(previous?.weightKg ?: earlierToday?.weightKg ?: target.weightKg) }

    fun complete(value: Int) = vm.completeSet(day, state.step, value, if (ex.isWeighted()) weight else null)

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            SectionLabel(
                tr(
                    "Exercise ${step.exerciseNo} of ${step.exerciseCount} · set ${step.setIndex + 1} of ${pe.sets}",
                    "Øvelse ${step.exerciseNo} av ${step.exerciseCount} · sett ${step.setIndex + 1} av ${pe.sets}",
                ),
                Modifier.weight(1f),
            )
            if (pe.group.isNotEmpty()) {
                val pos = steps.filter { it.pe.group == pe.group }.map { it.pe.exerciseId }.distinct().indexOf(pe.exerciseId) + 1
                Text(
                    tr("SUPERSET ${pe.group}$pos", "SUPERSETT ${pe.group}$pos"),
                    style = MaterialTheme.typography.labelMedium,
                    color = colors.tertiary,
                    modifier = Modifier.border(1.dp, colors.tertiary.copy(alpha = 0.4f), RoundedCornerShape(10.dp))
                        .padding(horizontal = 8.dp, vertical = 3.dp),
                )
            }
        }

        // Scenen med figuren.
        Box(
            Modifier.fillMaxWidth().height(230.dp).clip(RoundedCornerShape(24.dp)).background(colors.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            var showInfo by remember { mutableStateOf(false) }
            if (showInfo) ExerciseInfoDialog(ex, onDismiss = { showInfo = false })
            ExerciseIllustration(ex, modifier = Modifier.size(if (Figures3d.has(ex.id)) 230.dp else 200.dp).clickable { showInfo = true }, animate = true)
        }

        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(ex.name, style = MaterialTheme.typography.headlineMedium)
            Text(
                tr("Target ${pe.reps}", "Mål ${pe.reps}") + ex.perSideSuffix + (lastTime?.let { tr(" · last $it", " · sist $it") } ?: ""),
                style = MaterialTheme.typography.bodyMedium,
                color = colors.onSurfaceVariant,
            )
            ex.perSideHint?.let { PerSideHint(it) }
            if (pe.tip.isNotBlank()) {
                Text(pe.tip, style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
            }
        }

        if (ex.timed) {
            WorkTimer(
                vm = vm,
                step = state.step,
                seconds = reps,
                perSide = ex.perSide,
                onSecondsChange = { reps = it },
                onStart = { vm.startTimedSet(state.step, ex.name, reps, if (ex.isWeighted()) weight else null, ex.perSide) },
                onLogWithoutTimer = { complete(reps) },
            )
        } else {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                RoundButton("−", tr("Fewer reps", "Færre reps"), onClick = { if (reps > 0) reps-- })
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(reps.toString(), style = MaterialTheme.typography.displayLarge)
                    SectionLabel(if (ex.perSide) tr("Reps per side", "Reps per side") else "Reps")
                }
                RoundButton("+", tr("More reps", "Flere reps"), onClick = { reps++ })
            }
        }

        if (ex.isWeighted()) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    SectionLabel(tr("Weight", "Vekt"), Modifier.weight(1f))
                    val w = weight
                    if (w != null && lastWeight != null && w > lastWeight + 0.001) {
                        Icon(RiggIcons.ArrowUp, contentDescription = null, tint = colors.tertiary, modifier = Modifier.size(14.dp))
                        Spacer(Modifier.width(4.dp))
                        Text(
                            tr("up from ${formatWeight(lastWeight)} kg", "opp fra ${formatWeight(lastWeight)} kg"),
                            style = MaterialTheme.typography.bodySmall,
                            color = colors.tertiary,
                        )
                    }
                }
                if (weights.isNotEmpty()) {
                    val window = weightWindow(weights, weight)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        window.forEach { w ->
                            val selected = weight?.let { kotlin.math.abs(it - w) < 0.001 } == true
                            Box(
                                Modifier.weight(1f).height(44.dp).clip(RoundedCornerShape(12.dp))
                                    .then(
                                        if (selected) Modifier.background(colors.inverseSurface)
                                        else Modifier.border(1.dp, colors.outlineVariant, RoundedCornerShape(12.dp)),
                                    )
                                    .clickable { weight = w },
                                contentAlignment = Alignment.Center,
                            ) {
                                Text(
                                    if (selected) "${formatWeight(w)} kg" else formatWeight(w),
                                    style = MaterialTheme.typography.titleMedium.copy(fontFamily = Condensed),
                                    fontWeight = if (selected) FontWeight.Bold else FontWeight.SemiBold,
                                    color = if (selected) colors.inverseOnSurface else colors.onSurfaceVariant,
                                    maxLines = 1,
                                )
                            }
                        }
                    }
                    // Flere vekter enn det er plass til: pilene flytter vinduet.
                    if (weights.size > window.size) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            TextButton(onClick = { weight = stepWeight(weight, weights, up = false) }) { Text(tr("− lighter", "− lettere")) }
                            TextButton(onClick = { weight = stepWeight(weight, weights, up = true) }) { Text(tr("heavier +", "tyngre +")) }
                        }
                    }
                } else {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        RoundButton("−", tr("Lighter", "Lettere"), onClick = { weight = stepWeight(weight, weights, up = false) }, size = 48)
                        Text(
                            weight?.let { "${formatWeight(it)} kg" } ?: "–",
                            Modifier.weight(1f),
                            style = MaterialTheme.typography.headlineMedium,
                            textAlign = TextAlign.Center,
                        )
                        RoundButton("+", tr("Heavier", "Tyngre"), onClick = { weight = stepWeight(weight, weights, up = true) }, size = 48)
                    }
                    Text(
                        tr(
                            "Tip: enter the weights you own on the Setup tab, and you can tap them here.",
                            "Tips: legg inn vektene du har på Oppsett-fanen, så kan du trykke på dem her.",
                        ),
                        style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant,
                    )
                }
            }
        }

        if (!ex.timed) {
            Spacer(Modifier.height(4.dp))
            BigButton(tr("Set done", "Ferdig sett"), onClick = { complete(reps) }, icon = RiggIcons.Check)
        }

        steps.getOrNull(state.step + 1)?.let { next ->
            val nextEx = ExerciseLibrary.get(next.pe.exerciseId)
            var showNext by remember { mutableStateOf(false) }
            if (showNext && nextEx != null) ExerciseInfoDialog(nextEx, onDismiss = { showNext = false })
            Row(
                Modifier.clip(RoundedCornerShape(12.dp)).clickable(enabled = nextEx != null) { showNext = true },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (nextEx != null) ExerciseTile(nextEx, size = 36.dp)
                Text(
                    tr("Next: ", "Neste: ") + (nextEx?.name ?: next.pe.exerciseId) +
                        tr(", set ${next.setIndex + 1}", ", sett ${next.setIndex + 1}") + " · " +
                        if (step.restAfter > 0) tr("after ${step.restAfter} s rest", "etter ${step.restAfter} sek pause") else tr("straight away", "rett etterpå"),
                    style = MaterialTheme.typography.bodyMedium, color = colors.onSurfaceVariant,
                )
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(
                onClick = { vm.updateGuided(state.copy(step = state.step - 1)) },
                enabled = state.step > 0,
            ) { Text(tr("Back", "Tilbake")) }
            TextButton(onClick = { vm.updateGuided(state.copy(step = state.step + 1)) }) { Text(tr("Skip set", "Hopp over sett")) }
        }
    }
}

// ---------------------------------------------------------------- HIIT

/**
 * Én HIIT-øvelse: stor figur og nedtelling. Første øvelse startes med knappen; etter det går økta av seg selv
 * (arbeid, pause, neste øvelse) til den er ferdig. Pause-knappen øverst stopper alt.
 */
@Composable
private fun HiitSetView(vm: AppViewModel, hiit: HiitSpec, steps: List<WorkStep>, state: GuidedWorkout) {
    val step = steps[state.step]
    val ex = ExerciseLibrary.get(step.pe.exerciseId)
    if (ex == null) {
        LaunchedEffect(Unit) { vm.updateGuided(state.copy(step = state.step + 1)) }
        return
    }
    val colors = MaterialTheme.colorScheme
    val timer = vm.workTimer?.takeIf { it.kind == WorkKind.SET && it.index == state.step && !it.finished }
    @Suppress("UNUSED_VARIABLE")
    val tick = rememberTick(active = timer != null, periodMs = 200L)
    val running = timer != null
    val left = timer?.secondsLeft() ?: hiit.workSec
    var showInfo by remember { mutableStateOf(false) }
    if (showInfo) ExerciseInfoDialog(ex, onDismiss = { showInfo = false })

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            SectionLabel(
                tr(
                    "Round ${step.setIndex + 1} of ${hiit.rounds} · exercise ${step.exerciseNo} of ${step.exerciseCount}",
                    "Runde ${step.setIndex + 1} av ${hiit.rounds} · øvelse ${step.exerciseNo} av ${step.exerciseCount}",
                ),
                Modifier.weight(1f),
            )
            Text(
                "HIIT",
                style = MaterialTheme.typography.labelMedium,
                color = colors.tertiary,
                modifier = Modifier.border(1.dp, colors.tertiary.copy(alpha = 0.4f), RoundedCornerShape(10.dp))
                    .padding(horizontal = 8.dp, vertical = 3.dp),
            )
        }
        Box(
            Modifier.fillMaxWidth().height(230.dp).clip(RoundedCornerShape(24.dp)).background(colors.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            ExerciseIllustration(ex, modifier = Modifier.size(if (Figures3d.has(ex.id)) 230.dp else 200.dp).clickable { showInfo = true }, animate = true)
        }
        Text(ex.name, style = MaterialTheme.typography.headlineMedium)

        // Nedtellingen, med en stolpe som tømmes.
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
            Text(
                formatDuration(left),
                style = MaterialTheme.typography.displayLarge.copy(fontSize = 84.sp),
                color = if (running) colors.onSurface else colors.onSurfaceVariant,
            )
            val fraction = if (timer == null) 1f else (timer.remainingMs().coerceAtLeast(0) / (hiit.workSec * 1000f)).coerceIn(0f, 1f)
            Box(Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp)).background(colors.surfaceContainerHighest)) {
                Box(Modifier.fillMaxWidth(fraction).height(8.dp).clip(RoundedCornerShape(4.dp)).background(colors.secondary))
            }
        }

        if (!running) {
            BigButton(
                if (state.done.isEmpty()) tr("Start", "Start") else tr("Continue", "Fortsett"),
                onClick = { vm.startHiitWork(state.step) },
                icon = RiggIcons.Play,
            )
        } else {
            Button(
                onClick = { vm.stopTimedSetEarly() },
                modifier = Modifier.fillMaxWidth().height(58.dp),
                shape = RoundedCornerShape(18.dp),
                colors = ButtonDefaults.buttonColors(containerColor = colors.inverseSurface, contentColor = colors.inverseOnSurface),
            ) { Text(tr("Done, take the break", "Ferdig, ta pausen"), style = MaterialTheme.typography.labelLarge) }
        }

        steps.getOrNull(state.step + 1)?.let { next ->
            val nextEx = ExerciseLibrary.get(next.pe.exerciseId)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                if (nextEx != null) ExerciseTile(nextEx, size = 36.dp)
                Text(
                    tr("Next: ", "Neste: ") + (nextEx?.name ?: next.pe.exerciseId) + " · " +
                        if (step.restAfter == hiit.roundRestSec && next.setIndex > step.setIndex) {
                            tr("after ${step.restAfter} s round break", "etter ${step.restAfter} sek rundepause")
                        } else {
                            tr("after ${step.restAfter} s rest", "etter ${step.restAfter} sek pause")
                        },
                    style = MaterialTheme.typography.bodyMedium, color = colors.onSurfaceVariant,
                )
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(
                onClick = { vm.stopWork(); vm.updateGuided(state.copy(step = state.step - 1)) },
                enabled = state.step > 0,
            ) { Text(tr("Back", "Tilbake")) }
            TextButton(onClick = { vm.stopWork(); vm.updateGuided(state.copy(step = state.step + 1)) }) {
                Text(tr("Skip exercise", "Hopp over øvelsen"))
            }
        }
    }
}

// ---------------------------------------------------------------- HVILE

@Composable
private fun RestView(vm: AppViewModel, timer: RestTimer, steps: List<WorkStep>, state: GuidedWorkout, hiit: HiitSpec?) {
    @Suppress("UNUSED_VARIABLE")
    val tick = rememberTick(active = true, periodMs = 100L)
    val msLeft = timer.remainingMs().coerceAtLeast(0)
    val left = timer.secondsLeft()
    val fraction = if (timer.totalSeconds <= 0) 0f else (msLeft / (timer.totalSeconds * 1000f)).coerceIn(0f, 1f)
    val colors = MaterialTheme.colorScheme

    val lastStep = steps[state.step - 1]
    val lastEx = ExerciseLibrary.get(lastStep.pe.exerciseId)
    val lastDone = state.done.find { it.slot == lastStep.exerciseNo - 1 && it.setIndex == lastStep.setIndex }
    val upcoming = remember(steps, state.step) { stepsUntilRest(steps, state.step) }
    // Rekordene siden forrige pause. I et supersett kan det være flere.
    val records = remember(steps, state.step, state.done, vm.logs) {
        if (hiit != null) emptyList() else recordsPerStep(steps, state.done, vm.logs).let { all -> stepsSinceRest(steps, state.step).mapNotNull(all::get) }
    }
    // Med flere kommende øvelser blir ringen litt mindre, så alt får plass.
    val ringSize = if (upcoming.size > 1) 190.dp else 250.dp

    Column(Modifier.fillMaxSize().padding(bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        // Siste sett, med mulighet til å rette det.
        if (lastEx != null && lastDone != null) {
            val unit = if (hiit != null || lastEx.timed) tr(" s", " sek") else ""
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp))
                    .background(if (records.isEmpty()) colors.surfaceContainer else colors.primaryContainer),
            ) {
                Row(
                    Modifier.fillMaxWidth().padding(start = 14.dp, end = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Icon(RiggIcons.Check, contentDescription = null, tint = colors.tertiary, modifier = Modifier.size(16.dp))
                    Text(
                        "${lastEx.name} · ${tr("set", "sett")} ${lastStep.setIndex + 1}: " +
                            "${lastDone.reps}$unit" + (lastDone.weightKg?.let { " × ${formatWeight(it)} kg" } ?: ""),
                        Modifier.weight(1f),
                        style = MaterialTheme.typography.bodyMedium,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    // I HIIT starter neste øvelse når pausen er over, så der rettes ingenting underveis.
                    if (hiit == null) {
                        TextButton(onClick = {
                            vm.stopRestTimer()
                            vm.updateGuided(state.copy(step = state.step - 1))
                        }) { Text(tr("Edit", "Endre")) }
                    } else {
                        Spacer(Modifier.height(48.dp))
                    }
                }
                records.forEach { rec ->
                    val name = ExerciseLibrary.get(rec.exerciseId)?.name ?: rec.exerciseId
                    RecordLine(
                        // Settet over sier hvilken øvelse det gjelder, unntatt i et supersett.
                        (if (rec.exerciseId == lastEx.id) tr("New record: ", "Ny rekord: ") else tr("New record, $name: ", "Ny rekord, $name: ")) + recordText(rec),
                        Modifier.padding(start = 14.dp, end = 14.dp, bottom = 12.dp),
                        color = colors.onPrimaryContainer,
                    )
                }
            }
        }

        Column(
            Modifier.weight(1f).fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(if (upcoming.size > 1) 14.dp else 24.dp, Alignment.CenterVertically),
        ) {
            val roundRest = hiit != null && steps[state.step - 1].restAfter == hiit.roundRestSec && steps[state.step].setIndex > steps[state.step - 1].setIndex
            SectionLabel(
                when {
                    roundRest -> tr("Round ${steps[state.step - 1].setIndex + 1} done · rest", "Runde ${steps[state.step - 1].setIndex + 1} ferdig · hvile")
                    else -> tr("Rest", "Hvile")
                },
                color = colors.onSurfaceVariant,
            )
            // Ringen får plassen som er igjen, så knappene under alltid synes, også på en liten skjerm med stor skrift.
            BoxWithConstraints(
                Modifier.weight(1f, fill = false).sizeIn(maxWidth = ringSize, maxHeight = ringSize).aspectRatio(1f, matchHeightConstraintsFirst = true),
                contentAlignment = Alignment.Center,
            ) {
                val track = colors.surfaceContainerHighest
                val ring = colors.secondary
                val showRing = maxHeight >= 96.dp // under det er det bare plass til tallene
                val clock = with(LocalDensity.current) { (maxHeight * if (showRing) 0.336f else 0.8f).toSp() }
                if (showRing) Canvas(Modifier.fillMaxSize()) {
                    val stroke = 12.dp.toPx()
                    val inset = stroke / 2
                    val arcSize = Size(size.width - stroke, size.height - stroke)
                    drawArc(track, 0f, 360f, false, topLeft = Offset(inset, inset), size = arcSize, style = Stroke(stroke))
                    if (fraction > 0f) {
                        drawArc(ring, -90f, 360f * fraction, false, topLeft = Offset(inset, inset), size = arcSize, style = Stroke(stroke, cap = StrokeCap.Round))
                    }
                }
                Text(
                    formatDuration(left), Modifier.wrapContentSize(unbounded = true),
                    style = MaterialTheme.typography.displayLarge.copy(fontSize = clock, lineHeight = clock), maxLines = 1, softWrap = false,
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedButton(
                    onClick = { vm.addRestSeconds(15) },
                    modifier = Modifier.height(48.dp),
                    border = BorderStroke(1.5.dp, colors.outline),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = colors.onSurface),
                ) { Text(tr("+15 s", "+15 sek"), style = MaterialTheme.typography.labelLarge) }
                Button(
                    onClick = { vm.stopRestTimer() },
                    modifier = Modifier.height(48.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = colors.inverseSurface, contentColor = colors.inverseOnSurface),
                ) { Text(tr("Skip rest", "Hopp over hvilen"), style = MaterialTheme.typography.labelLarge) }
            }
        }

        // Alt som kommer før neste pause (i et supersett flere øvelser rett etter hverandre), så alt kan planlegges nå.
        upcoming.forEachIndexed { i, st ->
            NextStepCard(vm, st, state, if (i == 0) tr("Next", "Neste") else tr("Straight after", "Rett etterpå"), compact = upcoming.size > 1, hiit = hiit)
        }
    }
}

/** Kort med et kommende sett: figur, navn, sett nummer og målet (reps/tid og vekt). Trykk for detaljer. */
@Composable
private fun NextStepCard(vm: AppViewModel, next: WorkStep, state: GuidedWorkout, label: String, compact: Boolean, hiit: HiitSpec? = null) {
    val nextEx = ExerciseLibrary.get(next.pe.exerciseId) ?: return
    val colors = MaterialTheme.colorScheme
    val weights = remember(nextEx, vm.profile) { weightOptions(nextEx, vm.profile) }
    val target = remember(next) { setTarget(nextEx, next.pe, next.setIndex, vm.logs, weights) }
    val sameEarlier = state.done.filter { it.slot == next.exerciseNo - 1 && it.exerciseId == nextEx.id && it.setIndex < next.setIndex }
        .maxByOrNull { it.setIndex }
    val w = sameEarlier?.weightKg ?: target.weightKg
    val unit = if (nextEx.timed) tr(" s", " sek") else ""
    var showNext by remember { mutableStateOf(false) }
    if (showNext) ExerciseInfoDialog(nextEx, onDismiss = { showNext = false })
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(colors.surfaceContainer)
            .clickable { showNext = true }.padding(if (compact) 10.dp else 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        ExerciseTile(nextEx, size = if (compact) 52.dp else 64.dp, animate = true)
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SectionLabel(label)
                if (next.pe.group.isNotEmpty()) {
                    Text(tr("SUPERSET ${next.pe.group}", "SUPERSETT ${next.pe.group}"), style = MaterialTheme.typography.labelSmall, color = colors.tertiary)
                }
            }
            Text(
                if (hiit != null) nextEx.name else "${nextEx.name} · ${tr("set", "sett")} ${next.setIndex + 1}",
                style = MaterialTheme.typography.titleMedium,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                if (hiit != null) {
                    tr("${hiit.workSec} s · round ${next.setIndex + 1} of ${hiit.rounds}", "${hiit.workSec} sek · runde ${next.setIndex + 1} av ${hiit.rounds}")
                } else {
                    tr("Target ", "Mål ") + "${target.reps}$unit" + nextEx.perSideSuffix +
                        (if (nextEx.isWeighted() && w != null) " × ${formatWeight(w)} kg" else "")
                },
                style = MaterialTheme.typography.bodyMedium,
                color = colors.onSurfaceVariant,
            )
        }
    }
}

/** Påminnelse om at øvelsen tas én side om gangen. */
@Composable
private fun PerSideHint(text: String) {
    val colors = MaterialTheme.colorScheme
    Row(
        Modifier.padding(top = 4.dp).clip(RoundedCornerShape(10.dp)).background(colors.primaryContainer)
            .padding(horizontal = 10.dp, vertical = 6.dp),
    ) {
        Text(text, style = MaterialTheme.typography.bodySmall, color = colors.onPrimaryContainer)
    }
}

/**
 * Nedtelling for tidsøvelser (planke, veggsitt ...): juster sekundene, trykk Start. Selve nedtellingen ligger i
 * WorkoutTimers, så den fortsetter når øktmodus skjules, og tjenesten piper de siste tre sekundene og ved null.
 * Ved null logges settet automatisk (AppViewModel). Stopper man tidlig, logges tiden man holdt.
 */
@Composable
private fun WorkTimer(
    vm: AppViewModel,
    step: Int,
    seconds: Int,
    perSide: Boolean,
    onSecondsChange: (Int) -> Unit,
    onStart: () -> Unit,
    onLogWithoutTimer: () -> Unit,
) {
    val timer = vm.workTimer?.takeIf { it.kind == WorkKind.SET && it.index == step && !it.finished }
    @Suppress("UNUSED_VARIABLE")
    val tick = rememberTick(active = timer != null, periodMs = 200L)
    val left = timer?.secondsLeft()

    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        val running = timer != null
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            if (!running) RoundButton("−", tr("5 seconds less", "5 sekunder mindre"), onClick = { onSecondsChange((seconds - 5).coerceAtLeast(5)) })
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                val switching = timer?.side == WorkSide.SWITCH
                Text(
                    formatDuration(left ?: seconds),
                    style = MaterialTheme.typography.displayLarge,
                    color = if (switching) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.onSurface,
                )
                SectionLabel(
                    when (timer?.side) {
                        null -> if (perSide) tr("Seconds per side", "Sekunder per side") else tr("Seconds", "Sekunder")
                        WorkSide.NONE -> tr("Hold", "Hold")
                        WorkSide.FIRST -> tr("Hold · side 1 of 2", "Hold · side 1 av 2")
                        WorkSide.SWITCH -> tr("Switch sides", "Bytt side")
                        WorkSide.SECOND -> tr("Hold · side 2 of 2", "Hold · side 2 av 2")
                    },
                )
            }
            if (!running) RoundButton("+", tr("5 seconds more", "5 sekunder mer"), onClick = { onSecondsChange(seconds + 5) })
        }
        if (!running) {
            BigButton(tr("Start", "Start"), onClick = onStart, icon = RiggIcons.Play)
            TextButton(onClick = onLogWithoutTimer) { Text(tr("Log without timer", "Logg uten tidtaker")) }
        } else {
            Button(
                onClick = { vm.stopTimedSetEarly() },
                modifier = Modifier.fillMaxWidth().height(58.dp),
                shape = RoundedCornerShape(18.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MaterialTheme.colorScheme.inverseSurface,
                    contentColor = MaterialTheme.colorScheme.inverseOnSurface,
                ),
            ) { Text(tr("Stop and log the time held", "Stopp og logg tiden"), style = MaterialTheme.typography.labelLarge) }
        }
    }
}

// ---------------------------------------------------------------- OPPSUMMERING

@Composable
private fun SummaryView(vm: AppViewModel, day: WorkoutDay, state: GuidedWorkout) {
    val colors = MaterialTheme.colorScheme
    val setsDone = state.done.size
    var note by rememberSaveable { mutableStateOf(state.note) }
    val records = remember(state.done, vm.logs) {
        if (day.hiit != null) emptyMap() else RecordBook(vm.logs).recordsIn(guidedResults(state.done))
    }
    Column(
        Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            CheckDot(34.dp)
            Column {
                Text(tr("Workout done!", "Økta er ferdig!"), style = MaterialTheme.typography.headlineMedium)
                Text(
                    tr("$setsDone sets", "$setsDone sett") +
                        (vm.sessionTimer?.takeIf { it.dayTitle == day.title }?.let { " · " + formatDuration(it.elapsedSec()) } ?: ""),
                    style = MaterialTheme.typography.bodyMedium,
                    color = colors.onSurfaceVariant,
                )
                if (records.isNotEmpty()) RecordLine(recordCountText(records.size), Modifier.padding(top = 4.dp))
            }
        }
        Spacer(Modifier.height(6.dp))
        day.exercises.forEachIndexed { slot, pe ->
            val ex = ExerciseLibrary.get(pe.exerciseId)
            val sets = state.done.filter { it.slot == slot }.sortedBy { it.setIndex }
            val unit = if (day.hiit != null || ex?.timed == true) tr(" s", " sek") else ""
            val text = if (sets.isEmpty()) tr("skipped", "hoppet over") else sets.joinToString("  ·  ") { s ->
                "${s.reps}$unit" + (s.weightKg?.let { " × ${formatWeight(it)}" } ?: "")
            } + if (sets.any { it.weightKg != null }) " kg" else ""
            var showInfo by remember { mutableStateOf(false) }
            if (showInfo && ex != null) ExerciseInfoDialog(ex, onDismiss = { showInfo = false })
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(colors.surfaceContainer)
                    .clickable(enabled = ex != null) { showInfo = true }.padding(12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (ex != null) ExerciseTile(ex, size = 44.dp)
                Column(Modifier.weight(1f)) {
                    Text(ex?.name ?: pe.exerciseId, style = MaterialTheme.typography.titleSmall)
                    Text(text, style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
                    records[pe.exerciseId]?.takeIf { sets.isNotEmpty() }
                        ?.let { RecordLine(tr("Record: ", "Rekord: ") + recordText(it), Modifier.padding(top = 2.dp)) }
                }
            }
        }
        NoteField(note) {
            note = it
            vm.updateGuided(state.copy(note = it)) // lagres underveis, så den ikke går tapt om appen lukkes
        }
        Spacer(Modifier.height(8.dp))
        BigButton(tr("Save workout", "Lagre økta"), onClick = { vm.finishGuided(day) }, icon = RiggIcons.Check)
        TextButton(
            onClick = { vm.updateGuided(state.copy(step = (state.step - 1).coerceAtLeast(0))) },
            modifier = Modifier.align(Alignment.CenterHorizontally),
        ) { Text(tr("Back to the last set", "Tilbake til siste sett")) }
    }
}
