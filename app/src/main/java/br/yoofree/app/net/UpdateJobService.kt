package br.yoofree.app.net

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import br.yoofree.app.R

/** Verificacao diaria opt-in do aviso de release (veja UpdateScheduler). */
class UpdateJobService : JobService() {

    override fun onStartJob(params: JobParameters?): Boolean {
        if (!UpdateScheduler.isEnabled(this)) return false
        Thread({
            try {
                val update = runCatching { UpdateChecker.checkNow() }.getOrNull()
                UpdateScheduler.markChecked(this)
                if (update != null &&
                    update.version != UpdateScheduler.lastNotifiedVersion(this) &&
                    canNotify()
                ) {
                    UpdateScheduler.markNotified(this, update.version)
                    notifyUpdate(update.version)
                }
            } finally {
                UpdateScheduler.scheduleNext(this)
                jobFinished(params, false)
            }
        }, "update-check").start()
        return true
    }

    override fun onStopJob(params: JobParameters?): Boolean =
        UpdateScheduler.isEnabled(this)

    private fun canNotify(): Boolean {
        if (Build.VERSION.SDK_INT < 33) return true
        return ContextCompat.checkSelfPermission(
            this, android.Manifest.permission.POST_NOTIFICATIONS
        ) == PackageManager.PERMISSION_GRANTED
    }

    private fun notifyUpdate(version: String) {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        val channel = "updates"
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(
                NotificationChannel(
                    channel,
                    getString(R.string.update_channel_name),
                    NotificationManager.IMPORTANCE_DEFAULT,
                )
            )
        }
        val open = Intent(Intent.ACTION_VIEW, Uri.parse(UpdateChecker.APK_URL))
        val pi = PendingIntent.getActivity(
            this, 0, open,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val n = NotificationCompat.Builder(this, channel)
            .setSmallIcon(R.drawable.ic_globe)
            .setContentTitle(getString(R.string.update_notification_title, version))
            .setContentText(getString(R.string.update_notification_text))
            .setContentIntent(pi)
            .setAutoCancel(true)
            .build()
        runCatching { nm.notify(4201, n) }
    }
}
