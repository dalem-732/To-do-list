package xyz.dalemdev.todolist.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import retrofit2.HttpException
import xyz.dalemdev.todolist.TodoApp
import xyz.dalemdev.todolist.data.ApiException
import xyz.dalemdev.todolist.data.Session
import xyz.dalemdev.todolist.data.SessionExpiredException
import xyz.dalemdev.todolist.data.TodoRepository
import xyz.dalemdev.todolist.data.local.TaskEntity
import java.io.IOException

sealed interface SessionState {
    data object Loading : SessionState
    data object SignedOut : SessionState
    data class Active(val session: Session) : SessionState
}

data class UiState(
    val busy: Boolean = false,
    val syncing: Boolean = false,
    val offline: Boolean = false,
    val message: String? = null,
    val authOpen: Boolean = false,
)

class MainViewModel(private val repository: TodoRepository) : ViewModel() {
    val session: StateFlow<SessionState> = repository.session
        .map { if (it == null) SessionState.SignedOut else SessionState.Active(it) }
        .stateIn(viewModelScope, SharingStarted.Eagerly, SessionState.Loading)

    val tasks: StateFlow<List<TaskEntity>> = repository.tasks
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    private val _ui = MutableStateFlow(UiState())
    val ui: StateFlow<UiState> = _ui.asStateFlow()

    init {
        viewModelScope.launch {
            repository.renewGuest()
            if (repository.hasSession()) sync()
        }
    }

    fun continueAsGuest() = authAction { repository.startGuest() }

    fun login(login: String, password: String) = authAction { repository.login(login, password, register = false) }

    fun register(login: String, password: String) = authAction { repository.login(login, password, register = true) }

    fun logout(everywhere: Boolean) = viewModelScope.launch {
        _ui.update { it.copy(busy = true) }
        repository.logout(everywhere)
        _ui.update { UiState() }
    }

    fun add(title: String) = mutate { repository.add(title) }

    fun edit(id: String, title: String) = mutate { repository.edit(id, title) }

    fun toggle(id: String) = mutate { repository.toggle(id) }

    fun delete(id: String) = mutate { repository.delete(id) }

    fun sync() = viewModelScope.launch {
        _ui.update { it.copy(syncing = true) }
        val error = runCatchingNetwork { repository.refresh() }
        _ui.update { it.copy(syncing = false, offline = error is IOException, message = error?.let(::describe) ?: it.message) }
    }

    fun openAuth() = _ui.update { it.copy(authOpen = true, message = null) }

    fun closeAuth() = _ui.update { it.copy(authOpen = false, message = null) }

    fun consumeMessage() = _ui.update { it.copy(message = null) }

    private fun mutate(block: suspend () -> Unit) = viewModelScope.launch {
        block()
        sync()
    }

    private fun authAction(block: suspend () -> Unit) = viewModelScope.launch {
        _ui.update { it.copy(busy = true, message = null) }
        val error = runCatchingNetwork(block)
        _ui.update { it.copy(busy = false, message = error?.let(::describe), authOpen = it.authOpen && error != null) }
        if (error == null) sync()
    }

    private suspend fun runCatchingNetwork(block: suspend () -> Unit): Throwable? = try {
        block()
        null
    } catch (e: IOException) {
        e
    } catch (e: ApiException) {
        e
    } catch (e: SessionExpiredException) {
        e
    } catch (e: HttpException) {
        e
    }

    private fun describe(error: Throwable): String? = when (error) {
        is IOException -> "Нет связи с сервером. Изменения сохранены на устройстве."
        is HttpException -> "Ошибка сервера (" + error.code() + ")."
        else -> error.message
    }

    companion object {
        val Factory: ViewModelProvider.Factory = viewModelFactory {
            initializer {
                val app = this[ViewModelProvider.AndroidViewModelFactory.APPLICATION_KEY] as TodoApp
                MainViewModel(app.services.repository)
            }
        }
    }
}
