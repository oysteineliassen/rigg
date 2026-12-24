package no.rigg.app

import android.content.Context
import android.net.Uri
import android.util.AtomicFile
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File

/**
 * Automatisk backup på to måter:
 *
 * 1. Android sin egen backup til Google-kontoen. Den får bare ta med fila [localFile] (se res/xml/backup_rules.xml og
 *    data_extraction_rules.xml), ikke SharedPreferences, der AI-nøkkelen og Strava-innloggingen ligger. Når appen
 *    installeres på nytt, legger Android fila tilbake, og [restoreIfNew] leser den inn.
 * 2. En fil brukeren har valgt selv, for eksempel i Google Disk ([BackupFile]).
 *
 * Begge oppdateres når appen legges bort, hvis noe er endret.
 */
object AutoBackup {
    // Lever lenger enn skjermen: skrivingen skal bli ferdig selv om appen lukkes.
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex()

    fun localFile(context: Context) = File(context.filesDir, "backup/rigg-backup.json")

    /** Oppdaterer backupene i bakgrunnen. [onDone] kalles (på en bakgrunnstråd) når den valgte fila er forsøkt oppdatert. */
    fun update(context: Context, store: Store, onDone: (BackupFile) -> Unit = {}) {
        val app = context.applicationContext
        scope.launch {
            lock.withLock {
                val text = store.snapshot()?.takeIf { it.hasContent }?.let { encodeBackup(it) } ?: return@withLock
                val local = localFile(app)
                val changed = runCatching { local.readText() }.getOrNull() != text
                // Merkes før noe skrives, så en avbrutt oppdatering tas igjen neste gang.
                if (changed) store.updateBackupFile { it.copy(pending = true) }
                if (changed) runCatching { writeAtomic(local, text) }

                val target = store.loadBackupFile()?.takeIf { it.pending } ?: return@withLock
                if (runCatching { writeText(app, Uri.parse(target.uri), text) }.isSuccess) {
                    store.updateBackupFile { if (it.uri == target.uri) it.copy(pending = false, savedAtMs = System.currentTimeMillis()) else it }
                }
                store.loadBackupFile()?.let(onDone)
            }
        }
    }

    /** Ny installasjon der Android har lagt tilbake backup-fila: legger den inn i [store]. Ellers null. */
    fun restoreIfNew(context: Context, store: Store): ExportBundle? {
        if (!store.isNew) return null
        val text = runCatching { localFile(context).readText() }.getOrNull() ?: return null
        val bundle = decodeBackup(text)?.takeIf { it.hasContent } ?: return null
        // Tilgangen til Health Connect følger ikke med til en ny installasjon og må slås på igjen.
        store.saveAll(bundle.copy(profile = bundle.profile.copy(healthConnect = false, heartRate = false)))
        return bundle
    }

    /** Skriver [text] til en fil brukeren har valgt. Kaster unntak hvis det ikke går. */
    fun writeText(context: Context, uri: Uri, text: String) {
        val resolver = context.contentResolver
        // "wt" tømmer fila først. Med bare "w" kan resten av en eldre, lengre backup bli liggende igjen og
        // ødelegge den nye. Noen lagringsapper kjenner ikke "wt"; da brukes standarden.
        val out = runCatching { resolver.openOutputStream(uri, "wt") }.getOrNull() ?: resolver.openOutputStream(uri)
        out?.use { it.write(text.toByteArray()) }
            ?: throw IllegalStateException(tr("Couldn't get write access to the file", "Fikk ikke skrivetilgang til filen"))
    }

    /** Skriver til en midlertidig fil og bytter til slutt, så en avbrutt skriving ikke ødelegger den forrige. */
    private fun writeAtomic(file: File, text: String) {
        file.parentFile?.mkdirs()
        val atomic = AtomicFile(file)
        val out = atomic.startWrite()
        try {
            out.write(text.toByteArray())
            atomic.finishWrite(out)
        } catch (e: Exception) {
            atomic.failWrite(out)
            throw e
        }
    }
}
