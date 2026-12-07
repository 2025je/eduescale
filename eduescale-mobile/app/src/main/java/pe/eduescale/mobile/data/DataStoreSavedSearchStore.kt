package pe.eduescale.mobile.data

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.first
import pe.eduescale.mobile.ui.schools.SavedSearchStore
import javax.inject.Inject

class DataStoreSavedSearchStore
    @Inject
    constructor(
        private val preferences: DataStore<Preferences>,
    ) : SavedSearchStore {
        override suspend fun load(): List<SavedSearch> {
            val json = preferences.data.first()[KEY]
            return json?.let(SavedSearchJson::decode) ?: emptyList()
        }

        override suspend fun save(searches: List<SavedSearch>) {
            val json = SavedSearchJson.encode(searches)
            preferences.edit {
                it[KEY] = json
            }
        }

        private companion object {
            val KEY = stringPreferencesKey("saved_searches")
        }
    }
