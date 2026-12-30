package xyz.dalemdev.todolist.data.local

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "tasks")
data class TaskEntity(
    @PrimaryKey val id: String,
    val remoteId: String?,
    val title: String,
    val done: Boolean,
    val serverTitle: String?,
    val serverDone: Boolean,
    val createdAt: String,
    val deleted: Boolean = false,
) {
    val pending: Boolean
        get() = remoteId == null || deleted || title != serverTitle || done != serverDone
}
