package no.rigg.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.util.Locale

class RecordsTest {
    private fun norwegian(block: () -> Unit) {
        val old = Locale.getDefault()
        Locale.setDefault(Locale.forLanguageTag("nb-NO"))
        try { block() } finally { Locale.setDefault(old) }
    }

    private fun log(date: String, vararg results: ExerciseResult, hiit: Boolean = false) = SessionLog(date, "A", results.toList(), hiit = hiit)
    private fun result(id: String, vararg sets: Pair<Int, Double?>) = ExerciseResult(id, sets.map { SetResult(it.first, it.second) })

    private val before = listOf(
        log("2026-09-01", result("goblet_squat", 10 to 12.0, 8 to 12.0), result("pushup", 15 to null), result("plank", 45 to null)),
        log("2026-09-03", result("goblet_squat", 12 to 10.0)),
    )

    @Test
    fun heavierThanEverIsARecord() = norwegian {
        val r = RecordBook(before).check("goblet_squat", SetResult(6, 12.5))!!
        assertEquals(RecordKind.WEIGHT, r.kind)
        assertEquals("12,5 kg (før 12 kg)", recordText(r))
    }

    @Test
    fun moreRepsAtTheSameWeightIsARecord() = norwegian {
        val book = RecordBook(before)
        assertEquals("11 reps med 12 kg (før 10)", recordText(book.check("goblet_squat", SetResult(11, 12.0))!!))
        assertEquals("16 reps (før 15)", recordText(book.check("pushup", SetResult(16))!!))
        assertEquals("60 sek (før 45)", recordText(book.check("plank", SetResult(60))!!))
        // Likt, færre, eller ingen reps.
        assertNull(book.check("goblet_squat", SetResult(10, 12.0)))
        assertNull(book.check("pushup", SetResult(14)))
        assertNull(book.check("pushup", SetResult(0)))
    }

    @Test
    fun lighterWeightsCountOnlyWhenNothingHeavierWasBetter() {
        val logs = listOf(log("2026-09-01", result("goblet_squat", 10 to 10.0, 12 to 14.0)))
        val book = RecordBook(logs)
        assertNull(book.check("goblet_squat", SetResult(11, 10.0))) // 12 reps med 14 kg er bedre
        assertEquals(10, book.check("goblet_squat", SetResult(13, 10.0))!!.before.reps)
        assertNull(book.check("goblet_squat", SetResult(30, 8.0))) // vekta er aldri brukt før
    }

    @Test
    fun nothingToBeatIsNoRecord() {
        assertNull(RecordBook(before).check("db_row", SetResult(10, 20.0)))
        // Tidligere ført uten vekt: vi vet ikke hva som ble brukt.
        assertNull(RecordBook(listOf(log("2026-09-01", result("db_row", 10 to null)))).check("db_row", SetResult(10, 8.0)))
        // HIIT går på tid, og teller verken som rekord eller som noe å slå.
        assertNull(RecordBook(listOf(log("2026-09-01", result("pushup", 40 to null), hiit = true))).check("pushup", SetResult(50)))
    }

    @Test
    fun eachLogIsComparedWithTheOnesBeforeIt() {
        val better = log("2026-09-05", result("goblet_squat", 8 to 14.0, 10 to 14.0, 12 to 12.0), result("pushup", 15 to null))
        val hiit = log("2026-09-06", result("pushup", 60 to null), hiit = true)
        val same = log("2026-09-07", result("goblet_squat", 10 to 14.0), result("pushup", 17 to null))
        val perLog = recordsPerLog(before + better + hiit + same)
        assertEquals(emptyMap<String, PersonalRecord>(), perLog[before[0]])
        assertEquals(emptyMap<String, PersonalRecord>(), perLog[before[1]])
        // Én rekord per øvelse: den tyngste vekta, i det beste settet.
        assertEquals(mapOf("goblet_squat" to SetResult(10, 14.0)), perLog.getValue(better).mapValues { it.value.set })
        assertEquals(emptyMap<String, PersonalRecord>(), perLog[hiit])
        assertEquals(mapOf("pushup" to SetResult(15)), perLog.getValue(same).mapValues { it.value.before })
    }

    @Test
    fun duringTheWorkoutARecordIsAnnouncedOnce() {
        val day = WorkoutDay("A", listOf(PlannedExercise("goblet_squat", 4, "8-12", 60)))
        val steps = sessionSteps(day)
        fun done(vararg sets: Pair<Int, Double>) = sets.mapIndexed { i, s -> DoneSet("goblet_squat", 0, i, s.first, s.second) }
        // Ny vekt i sett 1 meldes, ikke igjen i sett 2 og 3. Enda tyngre i sett 4 er en ny rekord.
        assertEquals(setOf(0, 3), recordsPerStep(steps, done(8 to 14.0, 8 to 14.0, 9 to 14.0, 5 to 16.0), before).keys)
        // Flere reps for hvert sett: hvert av dem er bedre enn det forrige.
        val reps = recordsPerStep(steps, done(11 to 12.0, 11 to 12.0, 13 to 12.0), before)
        assertEquals(setOf(0, 2), reps.keys)
        assertEquals(10, reps.getValue(2).before.reps)
    }

    @Test
    fun restShowsTheStepsSinceTheLastRest() {
        val day = WorkoutDay(
            "A",
            listOf(PlannedExercise("db_row", 1, "8-12", 60), PlannedExercise("goblet_squat", 2, "8-12", 60, group = "A"), PlannedExercise("pushup", 2, "8-12", 60, group = "A")),
        )
        val steps = sessionSteps(day) // roing | knebøy, armheving | knebøy, armheving
        assertEquals(0 until 1, stepsSinceRest(steps, 1))
        assertEquals(1 until 3, stepsSinceRest(steps, 3))
        assertEquals(3 until 5, stepsSinceRest(steps, 5))
    }
}
