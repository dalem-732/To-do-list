package xyz.dalemdev.todolist.data.remote

import okhttp3.Interceptor
import okhttp3.Response
import xyz.dalemdev.todolist.data.SessionStore

class AuthInterceptor(private val sessionStore: SessionStore) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val builder = chain.request().newBuilder()
            .header("Accept", "application/json")
            .header("X-Auth-Mode", "token")
        sessionStore.cachedToken?.let { builder.header("Authorization", "Bearer $it") }
        return chain.proceed(builder.build())
    }
}
