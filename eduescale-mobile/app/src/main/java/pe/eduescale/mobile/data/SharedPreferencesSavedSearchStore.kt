package pe.eduescale.mobile.data

import android.annotation.SuppressLint
import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import pe.eduescale.mobile.ui.schools.SavedSearchStore
import pe.eduescale.mobile.ui.theme.THEME_PREFERENCES_NAME
import java.io.IOException
import javax.inject.Inject

class SharedPreferencesSavedSearchStore
    @Inject
    constructor(
        @ApplicationContext context: Context,
    ) : SavedSearchStore {
        private val preferences = context.getSharedPreferences(THEME_PREFERENCES_NAME, Context.MODE_PRIVATE)

        override suspend fun load(): List<SavedSearch> =
            withContext(Dispatchers.IO) {
                preferences.getString(KEY, null)?.let(SavedSearchJson::decode) ?: emptyList()
            }

        @SuppressLint("UseKtx")
        override suspend fun save(searches: List<SavedSearch>) =
            withContext(Dispatchers.IO) {
                val json = SavedSearchJson.encode(searches)
                if (!preferences.edit().putString(KEY, json).commit()) {
                    throw IOException("No se pudieron guardar las búsquedas.")
                }
            }

        private companion object {
            const val KEY = "saved_searches"
        }
    }
