package xyz.dalemdev.todolist.data.remote

import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path

@Serializable
data class Credentials(val login: String, val password: String)

@Serializable
data class TitleBody(val title: String)

@Serializable
data class AuthResponse(val login: String, val token: String)

@Serializable
data class TokenResponse(val token: String)

@Serializable
data class MeResponse(val login: String? = null)

@Serializable
data class OkResponse(val ok: Boolean = true)

@Serializable
data class ErrorResponse(val detail: String? = null)

@Serializable
data class TaskDto(
    val id: String,
    val title: String,
    val done: Boolean,
    @kotlinx.serialization.SerialName("created_at") val createdAt: String,
)

interface TodoApi {
    @POST("auth/guest")
    suspend fun guest(): TokenResponse

    @POST("auth/register")
    suspend fun register(@Body body: Credentials): AuthResponse

    @POST("auth/login")
    suspend fun login(@Body body: Credentials): AuthResponse

    @POST("auth/logout")
    suspend fun logout(): OkResponse

    @POST("auth/logout-all")
    suspend fun logoutAll(): OkResponse

    @GET("auth/me")
    suspend fun me(): MeResponse

    @GET("tasks")
    suspend fun tasks(): List<TaskDto>

    @POST("tasks")
    suspend fun create(@Body body: TitleBody): TaskDto

    @POST("tasks/{id}/edit")
    suspend fun edit(@Path("id") id: String, @Body body: TitleBody): TaskDto

    @POST("tasks/{id}/toggle")
    suspend fun toggle(@Path("id") id: String): TaskDto

    @POST("tasks/{id}/delete")
    suspend fun delete(@Path("id") id: String): OkResponse
}
