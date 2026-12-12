package xyz.dalemdev.todolist.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.sessionDataStore by preferencesDataStore(name = "session")

enum class SessionKind { GUEST, USER }

data class Session(val token: String, val kind: SessionKind, val login: String?)

class SessionStore(private val context: Context) {
    private val tokenKey = stringPreferencesKey("token")
    private val kindKey = stringPreferencesKey("kind")
    private val loginKey = stringPreferencesKey("login")

    @Volatile
    var cachedToken: String? = null
        private set

    val session: Flow<Session?> = context.sessionDataStore.data.map { prefs ->
        val token = prefs[tokenKey]
        cachedToken = token
        if (token == null) {
            null
        } else {
            val kind = runCatching { SessionKind.valueOf(prefs[kindKey] ?: "") }.getOrDefault(SessionKind.GUEST)
            Session(token, kind, prefs[loginKey])
        }
    }

    suspend fun current(): Session? = session.first()

    suspend fun save(session: Session) {
        cachedToken = session.token
        context.sessionDataStore.edit { prefs ->
            prefs[tokenKey] = session.token
            prefs[kindKey] = session.kind.name
            if (session.login != null) prefs[loginKey] = session.login else prefs.remove(loginKey)
        }
    }

    suspend fun clear() {
        cachedToken = null
        context.sessionDataStore.edit { it.clear() }
    }
}
