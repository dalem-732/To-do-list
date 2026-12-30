package xyz.dalemdev.todolist

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import xyz.dalemdev.todolist.ui.AppRoot
import xyz.dalemdev.todolist.ui.MainViewModel
import xyz.dalemdev.todolist.ui.theme.TodoTheme

class MainActivity : ComponentActivity() {
    private val viewModel: MainViewModel by viewModels { MainViewModel.Factory }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            TodoTheme {
                AppRoot(viewModel)
            }
        }
    }
}
