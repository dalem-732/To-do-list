package xyz.dalemdev.todolist.data

import android.content.Context
import androidx.room.Room
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import xyz.dalemdev.todolist.BuildConfig
import xyz.dalemdev.todolist.data.local.TodoDatabase
import xyz.dalemdev.todolist.data.remote.AuthInterceptor
import xyz.dalemdev.todolist.data.remote.TodoApi
import java.util.concurrent.TimeUnit

class ServiceLocator(context: Context) {
    val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    val sessionStore = SessionStore(context)

    private val client = OkHttpClient.Builder()
        .addInterceptor(AuthInterceptor(sessionStore))
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()

    private val api: TodoApi = Retrofit.Builder()
        .baseUrl(BuildConfig.API_BASE_URL)
        .client(client)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()
        .create(TodoApi::class.java)

    private val database = Room.databaseBuilder(context, TodoDatabase::class.java, "todo.db")
        .fallbackToDestructiveMigration()
        .build()

    val repository = TodoRepository(api, database.taskDao(), sessionStore, json)
}
