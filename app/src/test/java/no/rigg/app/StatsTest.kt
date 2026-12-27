package no.rigg.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.util.Locale

class StatsTest {
    // Mandag 28. september 2026 er uke 40.
    private val today = LocalDate.of(2026, 9, 30) // onsdag
    private fun log(date: String, title: String = "A", min: Int = 30) = SessionLog(date, title, emptyList(), min)

    @Test
    fun countsThisWeekAndWeekdays() {
        val logs = listOf(log("2026-09-27"), log("2026-09-28"), log("2026-09-30"))
        assertEquals(2, logsThisWeek(logs, today).size)
        assertEquals(setOf(1, 3), trainedWeekdays(logs, today))
    }

    @Test
    fun nextDaySkipsDaysDoneThisWeek() {
        val plan = Plan(
            name = "P",
            days = listOf(WorkoutDay("A", emptyList()), WorkoutDay("B", emptyList()), WorkoutDay("C", emptyList())),
        )
        assertEquals("A", nextDay(plan, emptyList(), today)?.title)
        assertEquals("B", nextDay(plan, listOf(log("2026-09-28", "A")), today)?.title)
        assertEquals("C", nextDay(plan, listOf(log("2026-09-28", "B"), log("2026-09-29", "A")), today)?.title)
        val all = listOf(log("2026-09-28", "A"), log("2026-09-29", "B"), log("2026-09-30", "C"))
        assertNull(nextDay(plan, all, today))
        // Forrige uke teller ikke.
        assertEquals("A", nextDay(plan, listOf(log("2026-09-25", "A")), today)?.title)
    }

    @Test
    fun hiitAndExtraWorkoutsAreCountedSeparately() {
        val plan = Plan(name = "P", days = listOf(WorkoutDay("A", emptyList()), WorkoutDay("B", emptyList())))
        val logs = listOf(log("2026-09-28", "A"), log("2026-09-29", Hiit.TITLE), log("2026-09-30", "A"))
        assertEquals(1, planDaysDone(plan, logs, today))
        assertEquals("B", nextDay(plan, logs, today)?.title)
        val old = Locale.getDefault()
        try {
            Locale.setDefault(Locale.forLanguageTag("nb-NO"))
            assertEquals("1 av 2 økter + 2 ekstra", weekSummary(plan, logs, today))
            assertEquals("0 av 2 økter", weekSummary(plan, emptyList(), today))
        } finally {
            Locale.setDefault(old)
        }
    }

    @Test
    fun remindsOnlyWhenThereIsSomethingToDo() {
        val plan = Plan(name = "P", days = listOf(WorkoutDay("Bein", emptyList()), WorkoutDay("Rygg", emptyList())))
        assertTrue("Bein" in reminderText(plan, emptyList(), today)!!)
        assertTrue("Rygg" in reminderText(plan, listOf(log("2026-09-28", "Bein")), today)!!)
        // Trent i dag (også HIIT), eller ferdig for uka: ingen påminnelse.
        assertNull(reminderText(plan, listOf(log("2026-09-30", Hiit.TITLE)), today))
        assertNull(reminderText(plan, listOf(log("2026-09-28", "Bein"), log("2026-09-29", "Rygg")), today))
    }

    @Test
    fun oneSidedExercisesTakeTwiceAsLong() {
        fun day(id: String) = WorkoutDay("A", listOf(PlannedExercise(id, 6, "10", 0)))
        assertEquals(2 * estimateMinutes(day("goblet_squat")), estimateMinutes(day("db_lunge")))
    }

    @Test
    fun weightsUseTheDecimalSignOfTheLanguage() {
        val old = Locale.getDefault()
        try {
            Locale.setDefault(Locale.forLanguageTag("nb-NO"))
            assertEquals("12,5", formatWeight(12.5))
            assertEquals(listOf(12.5), parseWeights(formatWeight(12.5)))
            Locale.setDefault(Locale.ENGLISH)
            assertEquals("12.5", formatWeight(12.5))
            assertEquals("10", formatWeight(10.0))
            assertEquals("2.3", formatWeight(12.3 - 10))
        } finally {
            Locale.setDefault(old)
        }
    }

    @Test
    fun streakCountsWholeWeeks() {
        assertEquals(0, weekStreak(emptyList(), today))
        // Ingen økt denne uka ennå: forrige ukes rekke står.
        assertEquals(2, weekStreak(listOf(log("2026-09-15"), log("2026-09-22")), today))
        assertEquals(3, weekStreak(listOf(log("2026-09-15"), log("2026-09-22"), log("2026-09-29")), today))
        assertEquals(1, weekStreak(listOf(log("2026-09-08"), log("2026-09-29")), today))
    }

    @Test
    fun sessionsPerWeekOldestFirst() {
        val weeks = sessionsPerWeek(listOf(log("2026-09-22"), log("2026-09-23"), log("2026-09-29")), today, weeks = 3)
        assertEquals(listOf(38 to 0, 39 to 2, 40 to 1), weeks)
    }

    @Test
    fun totalsAndDeltas() {
        val logs = listOf(log("2026-08-01", min = 40), log("2026-09-10", min = 35), log("2026-09-29", min = 0))
        assertEquals(2, sessionsLastDays(logs, today))
        assertEquals(75, totalMinutes(logs))
        val d = LocalDate.of(2026, 9, 1)
        assertEquals("+6 kg", progressDelta(listOf(ProgressPoint(d, 8.0, "kg"), ProgressPoint(d, 14.0, "kg"))))
        assertEquals("+5", progressDelta(listOf(ProgressPoint(d, 13.0, "reps"), ProgressPoint(d, 18.0, "reps"))))
        assertEquals("", progressDelta(listOf(ProgressPoint(d, 13.0, "reps"))))
    }

    @Test
    fun extraDayIsTheOneLongestAgo() {
        val plan = Plan(name = "P", days = listOf(WorkoutDay("A", emptyList()), WorkoutDay("B", emptyList()), WorkoutDay("C", emptyList())))
        // Aldri trent: først i programmet.
        assertEquals("A", extraDay(plan, emptyList())?.title)
        // C aldri trent: den.
        assertEquals("C", extraDay(plan, listOf(log("2026-09-28", "A"), log("2026-09-29", "B")))?.title)
        // Alle trent: den som er lengst siden (B).
        assertEquals("B", extraDay(plan, listOf(log("2026-09-27", "B"), log("2026-09-28", "C"), log("2026-09-29", "A")))?.title)
    }

    @Test
    fun muscleLoadUsesExerciseWeights() {
        val l = SessionLog(
            "2026-10-02", "A",
            listOf(
                ExerciseResult("goblet_squat", List(3) { SetResult(10, 12.0) }), // lår 1, sete 0,6, mage 0,3, rygg 0,2
                ExerciseResult("pushup", listOf(SetResult(10))), // bryst 1, triceps 0,5, skuldre 0,4, mage 0,25
            ),
        )
        val load = muscleLoad(l)
        assertEquals(1f, load.getValue(Muscle.QUADS), 1e-5f)
        assertEquals(0.6f, load.getValue(Muscle.GLUTES_HAMS), 1e-5f)
        assertEquals(1f / 3f, load.getValue(Muscle.CHEST), 1e-5f)
        assertEquals(0.4f / 3f, load.getValue(Muscle.SHOULDERS), 1e-5f)
        assertEquals(listOf(Muscle.QUADS, Muscle.GLUTES_HAMS, Muscle.ABS), topMuscles(load))
        assertEquals(emptyMap<Muscle, Float>(), muscleLoad(SessionLog("2026-10-02", "A")))
    }

    @Test
    fun weeklyMusclesAddUpAcrossWorkouts() {
        fun l(date: String, id: String, sets: Int) = SessionLog(date, "A", listOf(ExerciseResult(id, List(sets) { SetResult(10) })))
        val logs = listOf(l("2026-09-23", "pushup", 9), l("2026-09-24", "pushup", 3), l("2026-09-30", "pushup", 1), l("2026-09-30", "bodyweight", 5))
        // Sju dager: 24. til 30. september.
        val week = logsLastDays(logs, today, 7)
        assertEquals(3, week.size)
        val sets = muscleSets(week) // bryst 1, triceps 0,5, skuldre 0,4, mage 0,25 per sett
        assertEquals(4f, sets.getValue(Muscle.CHEST), 1e-5f)
        assertEquals(2f, sets.getValue(Muscle.TRICEPS), 1e-5f)
        assertEquals(1f, relativeLoad(sets).getValue(Muscle.CHEST), 1e-5f)
        // Alle gruppene er med i lista, også de utrente, men ikke «helkropp».
        val byWork = musclesByWork(sets)
        assertEquals(Muscle.entries.size - 1, byWork.size)
        assertEquals(Muscle.CHEST, byWork.first().first)
        assertEquals(0f, byWork.last().second, 0f)
        val least = leastTrained(sets, n = 9)
        assertTrue(Muscle.ABS == least.last() && Muscle.CALVES in least && Muscle.CHEST !in least && Muscle.SHOULDERS !in least)
        assertEquals(3, leastTrained(sets).size)
        assertEquals(emptyMap<Muscle, Float>(), relativeLoad(muscleSets(emptyList())))
    }

    @Test
    fun setWorkCountsTimeRepsAndRelativeWeight() {
        assertEquals(1f, setWork(SetResult(45), timed = true, all = emptyList()), 1e-5f)
        assertEquals(2f / 3f, setWork(SetResult(30), timed = true, all = emptyList()), 1e-5f)
        assertEquals(1f, setWork(SetResult(10), timed = false, all = emptyList()), 1e-5f)
        assertEquals(1.3f, setWork(SetResult(40), timed = false, all = emptyList()), 1e-5f)
        val sets = listOf(SetResult(10, 10.0), SetResult(10, 20.0))
        assertEquals(0.5f, setWork(sets[0], timed = false, all = sets), 1e-5f)
        assertEquals(1f, setWork(sets[1], timed = false, all = sets), 1e-5f)
        assertEquals(0f, setWork(SetResult(0), timed = false, all = emptyList()), 1e-5f)
    }

    @Test
    fun everyExerciseHasMuscleWeights() {
        assertEquals(emptyList<String>(), ExerciseLibrary.all.map { it.id }.filter { it !in MuscleWeights.ids })
        assertEquals(emptyList<String>(), MuscleWeights.ids.filter { ExerciseLibrary.get(it) == null })
    }

    @Test
    fun muscleLevelsAreThreeSteps() {
        assertEquals(null, muscleLevel(0f))
        assertEquals(MuscleLevel.LOW, muscleLevel(0.3f))
        assertEquals(MuscleLevel.MEDIUM, muscleLevel(0.5f))
        assertEquals(MuscleLevel.HIGH, muscleLevel(1f))
    }
}
