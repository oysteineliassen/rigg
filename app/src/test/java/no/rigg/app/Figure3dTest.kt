package no.rigg.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class Figure3dTest {
    @Test
    fun framesPlayBackAndForth() {
        assertEquals(listOf(0, 1, 2, 3, 2, 1, 0, 1), (0..7).map { frameAt(it, 4) })
        assertEquals(0, frameAt(5, 1))
    }

    /** Alle øvelsene med 3D-figur har alle bildene (mangler ett, hopper animasjonen). */
    @Test
    fun everyFigureHasAllItsFrames() {
        val dirs = File("src/main/assets/figur3d").listFiles().orEmpty()
        assertTrue(dirs.isNotEmpty())
        dirs.forEach { dir ->
            assertTrue(dir.name, Figures3d.has(dir.name))
            assertEquals(dir.name, (0 until Figures3d.FRAMES).map { "%02d.webp".format(it) }, dir.list().orEmpty().sorted())
        }
    }
}
