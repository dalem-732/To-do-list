package xyz.dalemdev.todolist

import android.app.Application
import xyz.dalemdev.todolist.data.ServiceLocator

class TodoApp : Application() {
    lateinit var services: ServiceLocator
        private set

    override fun onCreate() {
        super.onCreate()
        services = ServiceLocator(this)
    }
}
