package xyz.dalemdev.todolist.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun AppRoot(viewModel: MainViewModel) {
    val session by viewModel.session.collectAsStateWithLifecycle()
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    when (val state = session) {
        SessionState.Loading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
        SessionState.SignedOut -> AuthScreen(
            ui = ui,
            guestActive = false,
            onLogin = viewModel::login,
            onRegister = viewModel::register,
            onGuest = viewModel::continueAsGuest,
            onBack = {},
        )
        is SessionState.Active -> if (ui.authOpen) {
            BackHandler { viewModel.closeAuth() }
            AuthScreen(
                ui = ui,
                guestActive = true,
                onLogin = viewModel::login,
                onRegister = viewModel::register,
                onGuest = {},
                onBack = viewModel::closeAuth,
            )
        } else {
            val tasks by viewModel.tasks.collectAsStateWithLifecycle()
            TasksScreen(
                session = state.session,
                tasks = tasks,
                ui = ui,
                onAdd = viewModel::add,
                onEdit = viewModel::edit,
                onToggle = viewModel::toggle,
                onDelete = viewModel::delete,
                onRefresh = viewModel::sync,
                onSignIn = viewModel::openAuth,
                onLogout = { viewModel.logout(everywhere = false) },
                onLogoutAll = { viewModel.logout(everywhere = true) },
                onMessageShown = viewModel::consumeMessage,
            )
        }
    }
}
