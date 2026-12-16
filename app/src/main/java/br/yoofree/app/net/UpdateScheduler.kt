package br.yoofree.app.net

import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Context
import android.os.Build

/**
 * Aviso de release opt-in (desligado por padrao; politica do F-Droid exige
 * consentimento explicito). Usa JobScheduler: nao injeta WAKE_LOCK,
 * RECEIVE_BOOT_COMPLETED nem FOREGROUND_SERVICE no APK.
 *
 * O job nao e persistido: e reagendado quando o app abre e depois de cada
 * verificacao, entao nao precisa de receiver de boot.
 */
object UpdateScheduler {
    private const val PREFS = "yoofree"
    private const val KEY_ENABLED = "update_notify"
    private const val KEY_LAST_CHECK = "update_last_check"
    private const val KEY_LAST_VERSION = "update_notified_version"
    private const val JOB_ID = 4201
    private const val DAY_MS = 24L * 60 * 60 * 1000

    fun isEnabled(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, false)

    fun setEnabled(ctx: Context, enabled: Boolean) {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.edit().putBoolean(KEY_ENABLED, enabled).apply()
        if (enabled) {
            onChange(ctx)
        } else {
            jobScheduler(ctx)?.cancel(JOB_ID)
        }
    }

    /** Chamado ao abrir o app: se o aviso esta ligado, verifica se ja venceu. */
    fun onChange(ctx: Context) {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (!prefs.getBoolean(KEY_ENABLED, false)) return
        val last = prefs.getLong(KEY_LAST_CHECK, 0L)
        val wait = (last + DAY_MS - System.currentTimeMillis()).coerceAtLeast(0L)
        schedule(ctx, wait)
    }

    /** Depois de uma verificacao do JobService: proxima em 24 h. */
    fun scheduleNext(ctx: Context) {
        if (!isEnabled(ctx)) return
        schedule(ctx, DAY_MS)
    }

    private fun schedule(ctx: Context, delayMs: Long) {
        val js = jobScheduler(ctx) ?: return
        val builder = JobInfo.Builder(JOB_ID, ComponentName(ctx, UpdateJobService::class.java))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setMinimumLatency(delayMs)
        if (Build.VERSION.SDK_INT >= 26) builder.setImportantWhileForeground(false)
        runCatching { js.schedule(builder.build()) }
    }

    fun lastCheck(ctx: Context): Long =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getLong(KEY_LAST_CHECK, 0L)

    fun markChecked(ctx: Context) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putLong(KEY_LAST_CHECK, System.currentTimeMillis()).apply()
    }

    fun lastNotifiedVersion(ctx: Context): String? =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_LAST_VERSION, null)

    fun markNotified(ctx: Context, version: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_LAST_VERSION, version).apply()
    }

    private fun jobScheduler(ctx: Context): JobScheduler? =
        ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE) as? JobScheduler
}
