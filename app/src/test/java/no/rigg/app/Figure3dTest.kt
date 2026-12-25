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
        assertEquals(0, frameAt(cycleSteps(4, loop = false), 4))
    }

    /** Gange og hoppetau går rundt, og bruker alle bildene én gang per runde. */
    @Test
    fun loopsStartOver() {
        assertEquals(listOf(0, 1, 2, 3, 0, 1), (0..5).map { frameAt(it, 4, loop = true) })
        assertEquals(4, cycleSteps(4, loop = true))
        assertTrue(Figures3d.FIGURES.containsAll(Figures3d.LOOPS))
    }

    @Test
    fun everyExerciseHasAFigure() {
        assertEquals(emptyList<String>(), ExerciseLibrary.all.map { it.id }.filterNot(Figures3d::has))
    }

    /** Alle øvelsene med 3D-figur har alle bildene (mangler ett, hopper animasjonen). */
    @Test
    fun everyFigureHasAllItsFrames() {
        val dirs = File("src/main/assets/figur3d").listFiles().orEmpty()
        assertEquals(Figures3d.FIGURES.sorted(), dirs.map { it.name }.sorted())
        dirs.forEach { dir ->
            assertEquals(dir.name, (0 until Figures3d.FRAMES).map { "%02d.webp".format(it) }, dir.list().orEmpty().sorted())
        }
    }

    /** Oppvarmingen: alle variantene, med og uten utstyr, har en 3D-figur. Og ingen bilder ligger ubrukt i appen. */
    @Test
    fun everyWarmupHasAFigure() {
        val day = WorkoutDay("Test", ExerciseLibrary.all.distinctBy { it.pattern }.map { PlannedExercise(it.id, 3, "8-12", 60) })
        val single = day.exercises.map { day.copy(exercises = listOf(it)) } // korte dager, så ingenting kuttes fra oppvarmingen
        val figures = (single + day).flatMap { d ->
            listOf(emptySet(), Equipment.entries.toSet()).flatMap { eq -> (0 until 60).flatMap { warmupFor(d, eq, it) } }
        }.map { it.figure }.toSet()
        assertEquals(emptySet<String>(), figures - Figures3d.FIGURES)
        val used = figures + ExerciseLibrary.all.map { Figures3d.folder(it.id) }
        assertEquals(emptySet<String>(), Figures3d.FIGURES - used)
    }

    /** Musklene er malt på figuren, så øvelser som deler bilder må ha samme vekting. */
    @Test
    fun sharedFiguresShowTheSameMuscles() {
        Figures3d.SAME_AS.forEach { (id, other) ->
            assertTrue(id, Figures3d.has(id))
            assertEquals(
                MuscleWeights.forExercise(ExerciseLibrary.get(other)!!),
                MuscleWeights.forExercise(ExerciseLibrary.get(id)!!),
            )
        }
    }
}
