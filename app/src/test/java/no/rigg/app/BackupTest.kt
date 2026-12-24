package no.rigg.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BackupTest {
    private val log = SessionLog(
        "2026-12-20", "Helkropp A", listOf(ExerciseResult("goblet_squat", listOf(SetResult(10, 22.5)))), 45, avgHr = 121, maxHr = 160,
    )

    @Test
    fun everythingSurvivesABackup() {
        val plan = ProgramGenerator.generate(Profile()).plan
        val before = ExportBundle(Profile(daysPerWeek = 4), plan, listOf(log), ReminderSettings(enabled = true))
        assertEquals(before, decodeBackup(encodeBackup(before)))
    }

    @Test
    fun otherFilesAreRejected() {
        listOf("", "hei", "[]", "{}", "{\"name\":\"noe annet\"}").forEach { assertNull(it, decodeBackup(it)) }
    }

    @Test
    fun backupsFromANewerVersionCanBeRead() {
        val text = encodeBackup(ExportBundle(Profile(), logs = listOf(log))).replaceFirst("{", "{\"nyttFelt\":1,")
        assertEquals(listOf(log), decodeBackup(text)?.logs)
    }

    /** En nyinstallert app uten innhold skal ikke skrive over en backup. */
    @Test
    fun anEmptyAppIsNotWorthSaving() {
        assertFalse(ExportBundle(Profile()).hasContent)
        assertTrue(ExportBundle(Profile(), logs = listOf(log)).hasContent)
        assertTrue(ExportBundle(Profile(), plan = ProgramGenerator.generate(Profile()).plan).hasContent)
    }
}
