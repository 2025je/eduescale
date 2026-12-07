package pe.eduescale.mobile.ui.history

import pe.eduescale.mobile.activity.ActivityHistoryRecord
import pe.eduescale.mobile.activity.SchoolComment
import pe.eduescale.mobile.activity.SchoolReminder

enum class ActivityHistoryFilter {
    ALL,
    COMMENTS,
    PENDING_REMINDERS,
    NON_PENDING_REMINDERS,
}

data class ActivityHistoryEntry(
    val id: String,
    val type: String,
    val status: String,
    val schoolName: String,
    val message: String,
    val date: String,
    val timestamp: Long,
    val isReminder: Boolean,
    val isPending: Boolean,
    val comment: SchoolComment? = null,
    val reminder: SchoolReminder? = null,
)

internal fun ActivityHistoryRecord.toHistoryEntry(
    schoolNames: Map<String, String>,
    now: Long,
): ActivityHistoryEntry {
    if (isReminder) {
        val reminder = SchoolReminder(id, schoolKey, requireNotNull(schoolName), message, createdAtMillis, status)
        val pending = isReminderPending(reminder, now)
        return ActivityHistoryEntry(
            id = "reminder-$id",
            type = "Alarma",
            status = reminderStatusLabel(reminder, now),
            schoolName = reminder.schoolName,
            message = message,
            date = formatActivityDate(createdAtMillis),
            timestamp = createdAtMillis,
            isReminder = true,
            isPending = pending,
            reminder = reminder,
        )
    }
    val comment = SchoolComment(id, schoolKey, message, createdAtMillis, updatedAtMillis)
    return ActivityHistoryEntry(
        id = "comment-$id",
        type = "Comentario",
        status = if (updatedAtMillis == null) "Guardado" else "Editado",
        schoolName = schoolNames[schoolKey] ?: "Colegio no disponible",
        message = message,
        date =
            buildString {
                append("Creado: ${formatActivityDate(createdAtMillis)}")
                updatedAtMillis?.let { append(" · Editado: ${formatActivityDate(it)}") }
            },
        timestamp = sortTimestamp,
        isReminder = false,
        isPending = false,
        comment = comment,
    )
}

internal fun ActivityHistoryEntry.matchesHistory(
    query: String,
    filter: ActivityHistoryFilter,
): Boolean {
    val matchesFilter =
        when (filter) {
            ActivityHistoryFilter.ALL -> true
            ActivityHistoryFilter.COMMENTS -> !isReminder
            ActivityHistoryFilter.PENDING_REMINDERS -> isReminder && isPending
            ActivityHistoryFilter.NON_PENDING_REMINDERS -> isReminder && !isPending
        }
    return matchesFilter &&
        (
            query.isBlank() ||
                schoolName.contains(query.trim(), ignoreCase = true) ||
                message.contains(query.trim(), ignoreCase = true)
        )
}

internal fun formatActivityDate(timestamp: Long): String =
    java.text.DateFormat
        .getDateTimeInstance(
            java.text.DateFormat.SHORT,
            java.text.DateFormat.SHORT,
        ).format(java.util.Date(timestamp))

internal fun isReminderPending(
    reminder: SchoolReminder,
    nowMillis: Long = System.currentTimeMillis(),
): Boolean = reminder.status == SchoolReminder.STATUS_PENDING && reminder.scheduledAtMillis > nowMillis

internal fun reminderStatusLabel(
    reminder: SchoolReminder,
    nowMillis: Long = System.currentTimeMillis(),
): String =
    when {
        isReminderPending(reminder, nowMillis) -> "Pendiente"
        reminder.status == SchoolReminder.STATUS_TRIGGERED -> "Disparada"
        reminder.status == SchoolReminder.STATUS_CANCELLED -> "Cancelada"
        else -> "Vencida"
    }
