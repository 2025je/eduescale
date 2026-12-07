package pe.eduescale.mobile.ui.theme

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import timber.log.Timber
import java.io.IOException
import javax.inject.Inject

interface ThemeSettingsStore {
    suspend fun read(): ThemeMode

    suspend fun save(mode: ThemeMode)
}

class DataStoreThemeSettingsStore
    @Inject
    constructor(
        private val preferences: DataStore<Preferences>,
    ) : ThemeSettingsStore {
        override suspend fun read(): ThemeMode {
            val settings = preferences.data.first()
            return settings[THEME_KEY]?.let(ThemeMode::fromPreference)
                ?: settings[LEGACY_DARK_KEY]?.let { if (it) ThemeMode.DARK else ThemeMode.LIGHT }
                ?: ThemeMode.SYSTEM
        }

        override suspend fun save(mode: ThemeMode) {
            preferences.edit { settings ->
                settings[THEME_KEY] = mode.preferenceValue
                settings.remove(LEGACY_DARK_KEY)
            }
        }

        private companion object {
            val THEME_KEY = stringPreferencesKey(THEME_MODE_PREFERENCE_KEY)
            val LEGACY_DARK_KEY = booleanPreferencesKey(DARK_THEME_PREFERENCE_KEY)
        }
    }

@HiltViewModel
class ThemeViewModel
    @Inject
    constructor(
        private val store: ThemeSettingsStore,
    ) : ViewModel() {
        private val mutableMode = MutableStateFlow(ThemeMode.SYSTEM)
        val mode = mutableMode.asStateFlow()
        private val mutableError = MutableStateFlow<String?>(null)
        val error = mutableError.asStateFlow()
        private val mutex = Mutex()

        init {
            viewModelScope.launch {
                mutex.withLock {
                    try {
                        mutableMode.value = store.read()
                    } catch (error: IOException) {
                        Timber.e(error, "No se pudo leer el tema guardado.")
                        mutableError.value = "No se pudo leer el tema guardado."
                    }
                }
            }
        }

        fun setMode(mode: ThemeMode) {
            viewModelScope.launch {
                mutex.withLock {
                    try {
                        store.save(mode)
                        mutableMode.value = mode
                    } catch (error: IOException) {
                        Timber.e(error, "No se pudo guardar el tema.")
                        mutableError.value = "No se pudo guardar el tema."
                    }
                }
            }
        }

        fun clearError() {
            mutableError.value = null
        }
    }
