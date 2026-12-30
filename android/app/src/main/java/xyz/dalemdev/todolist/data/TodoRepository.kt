package xyz.dalemdev.todolist.data

import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.Json
import retrofit2.HttpException
import xyz.dalemdev.todolist.data.local.TaskDao
import xyz.dalemdev.todolist.data.local.TaskEntity
import xyz.dalemdev.todolist.data.remote.Credentials
import xyz.dalemdev.todolist.data.remote.ErrorResponse
import xyz.dalemdev.todolist.data.remote.TaskDto
import xyz.dalemdev.todolist.data.remote.TitleBody
import xyz.dalemdev.todolist.data.remote.TodoApi
import java.io.IOException
import java.time.Instant
import java.util.UUID

class SessionExpiredException : Exception("Сессия истекла, войдите снова.")

class ApiException(message: String) : Exception(message)

class TodoRepository(
    private val api: TodoApi,
    private val dao: TaskDao,
    private val sessionStore: SessionStore,
    private val json: Json,
) {
    private val syncMutex = Mutex()

    val session: Flow<Session?> = sessionStore.session

    val tasks: Flow<List<TaskEntity>> = dao.observeVisible()

    suspend fun hasSession(): Boolean = sessionStore.current() != null

    suspend fun startGuest() {
        val token = api.guest().token
        sessionStore.save(Session(token, SessionKind.GUEST, null))
    }

    suspend fun renewGuest() {
        val current = sessionStore.current() ?: return
        if (current.kind != SessionKind.GUEST) return
        try {
            sessionStore.save(current.copy(token = api.guest().token))
        } catch (_: IOException) {
        }
    }

    suspend fun login(login: String, password: String, register: Boolean) {
        val previous = sessionStore.current()
        if (previous?.kind == SessionKind.GUEST) {
            runCatching { sync() }
        }
        val response = call {
            val body = Credentials(login.trim(), password)
            if (register) api.register(body) else api.login(body)
        }
        sessionStore.save(Session(response.token, SessionKind.USER, response.login))
        dao.clear()
        runCatching { refresh() }
    }

    suspend fun logout(everywhere: Boolean) {
        try {
            if (everywhere) api.logoutAll() else api.logout()
        } catch (_: IOException) {
        } catch (_: HttpException) {
        }
        sessionStore.clear()
        dao.clear()
    }

    suspend fun add(title: String) {
        dao.upsert(
            TaskEntity(
                id = UUID.randomUUID().toString(),
                remoteId = null,
                title = title.trim(),
                done = false,
                serverTitle = null,
                serverDone = false,
                createdAt = Instant.now().toString(),
            ),
        )
    }

    suspend fun edit(id: String, title: String) {
        val task = dao.byId(id) ?: return
        dao.upsert(task.copy(title = title.trim()))
    }

    suspend fun toggle(id: String) {
        val task = dao.byId(id) ?: return
        dao.upsert(task.copy(done = !task.done))
    }

    suspend fun delete(id: String) {
        val task = dao.byId(id) ?: return
        if (task.remoteId == null) dao.remove(id) else dao.upsert(task.copy(deleted = true))
    }

    suspend fun refresh() = syncMutex.withLock {
        withGuestRetry {
            val rejected = pushPending()
            pullRemote()
            if (rejected != null) throw ApiException(rejected)
        }
    }

    suspend fun sync() = refresh()

    private suspend fun pushPending(): String? {
        var rejected: String? = null
        for (task in dao.all()) {
            if (!task.pending) continue
            try {
                pushOne(task)
            } catch (e: HttpException) {
                when (e.code()) {
                    401 -> throw e
                    404 -> dao.remove(task.id)
                    409, 422 -> {
                        rejected = errorMessage(e)
                        if (task.remoteId == null) dao.remove(task.id) else dao.upsert(task.copy(title = task.serverTitle ?: task.title, done = task.serverDone, deleted = false))
                    }
                    else -> throw e
                }
            }
        }
        return rejected
    }

    private suspend fun pushOne(task: TaskEntity) {
        if (task.deleted) {
            task.remoteId?.let { api.delete(it) }
            dao.remove(task.id)
            return
        }
        var dto: TaskDto? = null
        val remoteId = task.remoteId ?: api.create(TitleBody(task.title)).also { dto = it }.id
        if (dto == null && task.title != task.serverTitle) dto = api.edit(remoteId, TitleBody(task.title))
        val serverDone = dto?.done ?: task.serverDone
        if (task.done != serverDone) dto = api.toggle(remoteId)
        val latest = dao.byId(task.id) ?: return
        val synced = dto
        dao.upsert(
            latest.copy(
                remoteId = remoteId,
                serverTitle = synced?.title ?: latest.serverTitle,
                serverDone = synced?.done ?: latest.serverDone,
                createdAt = if (task.remoteId == null && synced != null) synced.createdAt else latest.createdAt,
            ),
        )
    }

    private suspend fun pullRemote() {
        val remote = api.tasks()
        val local = dao.all()
        val byRemote = local.filter { it.remoteId != null }.associateBy { it.remoteId }
        val remoteIds = remote.map { it.id }.toSet()
        for (dto in remote) {
            val existing = byRemote[dto.id]
            if (existing == null) {
                dao.upsert(
                    TaskEntity(
                        id = UUID.randomUUID().toString(),
                        remoteId = dto.id,
                        title = dto.title,
                        done = dto.done,
                        serverTitle = dto.title,
                        serverDone = dto.done,
                        createdAt = dto.createdAt,
                    ),
                )
            } else if (!existing.pending) {
                dao.upsert(existing.copy(title = dto.title, done = dto.done, serverTitle = dto.title, serverDone = dto.done, createdAt = dto.createdAt))
            }
        }
        for (task in local) {
            if (task.remoteId != null && task.remoteId !in remoteIds && !task.pending) dao.remove(task.id)
        }
    }

    private suspend fun withGuestRetry(block: suspend () -> Unit) {
        try {
            block()
        } catch (e: HttpException) {
            if (e.code() != 401) throw ApiException(errorMessage(e))
            if (sessionStore.current() == null) return
            val current = sessionStore.current()
            if (current?.kind == SessionKind.USER) {
                sessionStore.clear()
                dao.clear()
                throw SessionExpiredException()
            }
            startGuest()
            try {
                block()
            } catch (retry: HttpException) {
                throw ApiException(errorMessage(retry))
            }
        }
    }

    private suspend fun <T> call(block: suspend () -> T): T = try {
        block()
    } catch (e: HttpException) {
        throw ApiException(errorMessage(e))
    }

    private fun errorMessage(e: HttpException): String {
        if (e.code() == 429) return "Слишком много запросов, попробуйте позже."
        val raw = runCatching { e.response()?.errorBody()?.string() }.getOrNull()
        val detail = raw?.let { runCatching { json.decodeFromString(ErrorResponse.serializer(), it).detail }.getOrNull() }
        return detail ?: "Ошибка сервера (" + e.code() + ")."
    }
}
