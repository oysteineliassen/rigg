package no.rigg.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId

class LogEditTest {
    private val zone = ZoneId.of("Europe/Oslo")
    private fun ms(text: String) = LocalDateTime.parse(text).atZone(zone).toInstant().toEpochMilli()
    private fun squat(kg: Double) = listOf(ExerciseResult("goblet_squat", listOf(SetResult(10, kg))))
    private fun log(date: String, kg: Double = 10.0, loggedAt: Long = 0) = SessionLog(date, "A", squat(kg), loggedAtMs = loggedAt)

    @Test
    fun aForgottenWorkoutIsPlacedByItsDate() {
        val logs = listOf(log("2026-12-14"), log("2026-12-18", 12.0), log("2026-12-21", 14.0))
        val forgotten = log("2026-12-18", 20.0, loggedAt = 5)
        val all = insertLog(logs, forgotten)
        assertEquals(listOf("2026-12-14", "2026-12-18", "2026-12-18", "2026-12-21"), all.map { it.date })
        assertEquals(forgotten, all[2])
        // «Forrige gang» er fortsatt den nyeste økta, ikke den som ble ført sist.
        assertEquals(14.0, ProgressionAdvisor.lastResult(all, "goblet_squat")!!.sets.first().weightKg!!, 0.0)
        assertEquals(log("2026-01-01"), insertLog(logs, log("2026-01-01")).first())
        assertEquals(log("2026-12-24"), insertLog(logs, log("2026-12-24")).last())
        assertEquals(1, insertLog(emptyList(), forgotten).size)
    }

    @Test
    fun undoTakesTheLogThatWasAddedLast() {
        val old = listOf(log("2026-12-14"), log("2026-12-21"))
        assertEquals("2026-12-21", lastLogged(old)!!.date) // eldre logger har ikke tidspunkt
        assertEquals("2026-12-01", lastLogged(insertLog(old, log("2026-12-01", loggedAt = 5)))!!.date)
        assertNull(lastLogged(emptyList()))
    }

    @Test
    fun correctingAWeightKeepsEverythingElse() {
        val wrong = SessionLog(
            "2026-12-21", "A", squat(100.0), durationMin = 40, startedAtMs = ms("2026-12-21T18:00:00"), stravaActivityId = 7,
            endedAtMs = ms("2026-12-21T18:45:00"), avgHr = 120, maxHr = 150, loggedAtMs = 9,
        )
        val fixed = wrong.edited(LocalDate.of(2026, 12, 21), 40, squat(10.0), zone)
        assertEquals(wrong.copy(results = squat(10.0)), fixed)
        assertEquals(wrong, wrong.edited(LocalDate.of(2026, 12, 21), 40, wrong.results, zone))
        // Notatet beholdes når det ikke endres, og kan rettes.
        val noted = wrong.copy(note = "Vond skulder")
        assertEquals("Vond skulder", noted.edited(LocalDate.of(2026, 12, 21), 40, wrong.results, zone).note)
        assertEquals("Bedre", noted.edited(LocalDate.of(2026, 12, 21), 40, wrong.results, zone, newNote = " Bedre ").note)
        // Øvelser uten sett tas ut.
        assertEquals(emptyList<ExerciseResult>(), wrong.edited(LocalDate.of(2026, 12, 21), 40, listOf(ExerciseResult("goblet_squat", emptyList())), zone).results)
    }

    @Test
    fun anotherDayKeepsTheTimeOfDayButNotTheHeartRate() {
        val log = SessionLog(
            "2026-12-21", "A", squat(10.0), durationMin = 40, startedAtMs = ms("2026-12-21T18:00:00"),
            endedAtMs = ms("2026-12-21T18:45:00"), avgHr = 120, maxHr = 150,
        )
        // Over skillet til sommertid: klokkeslettet skal være det samme, ikke antall timer.
        val moved = log.edited(LocalDate.of(2026, 7, 3), 40, log.results, zone)
        assertEquals("2026-07-03", moved.date)
        assertEquals(ms("2026-07-03T18:00:00"), moved.startedAtMs)
        assertEquals(ms("2026-07-03T18:45:00"), moved.endedAtMs)
        assertNull(moved.avgHr)
        assertNull(moved.maxHr)
        // Ny varighet flytter slutten, og de fem minuttene med pause beholdes.
        assertEquals(ms("2026-12-21T19:05:00"), log.edited(LocalDate.of(2026, 12, 21), 60, log.results, zone).endedAtMs)
        // Ukjent klokkeslett forblir ukjent.
        val unknown = SessionLog("2026-12-21", "A", squat(10.0)).edited(LocalDate.of(2026, 12, 20), 30, squat(10.0), zone)
        assertEquals(0L, unknown.startedAtMs)
        assertEquals(0L, unknown.endedAtMs)
        assertEquals(30, unknown.durationMin)
    }

    @Test
    fun fieldsAreRead() {
        assertEquals(SetResult(10, 12.5), parseSet(" 10 ", "12,5"))
        assertEquals(SetResult(10, 12.5), parseSet("10", "12.5"))
        assertEquals(SetResult(10, null), parseSet("10", ""))
        assertNull(parseSet("", "10"))
        assertNull(parseSet("0", "10"))
        assertEquals(0, parseMinutes(""))
        assertEquals(45, parseMinutes("45"))
        assertEquals(0, parseMinutes("-3"))
        assertEquals(1440, parseMinutes("99999"))
    }
}
