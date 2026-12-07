package pe.eduescale.mobile.data

import android.content.Context
import androidx.datastore.preferences.SharedPreferencesMigration
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import pe.eduescale.mobile.ui.theme.DataStoreThemeSettingsStore
import pe.eduescale.mobile.ui.theme.ThemeMode

@RunWith(RobolectricTestRunner::class)
class AppSettingsDataStoreTest {
    @get:Rule
    val temporaryFolder = TemporaryFolder()

    @Test
    fun migratesLegacyThemeAndSearchesAndPreservesBothOnWrites() =
        runBlocking {
            val context = RuntimeEnvironment.getApplication()
            val oldPreferences = context.getSharedPreferences("legacy_settings_test", Context.MODE_PRIVATE)
            val search = SavedSearch.from("Favorita", SchoolFilters(departamento = "Lima"))
            oldPreferences
                .edit()
                .clear()
                .putBoolean("dark_theme", true)
                .putString("saved_searches", SavedSearchJson.encode(listOf(search)))
                .commit()
            val scope = CoroutineScope(Dispatchers.IO + Job())
            try {
                val dataStore =
                    PreferenceDataStoreFactory.create(
                        migrations = listOf(SharedPreferencesMigration(context, "legacy_settings_test")),
                        scope = scope,
                        produceFile = { temporaryFolder.root.resolve("settings.preferences_pb") },
                    )
                val themeStore = DataStoreThemeSettingsStore(dataStore)
                val searchStore = DataStoreSavedSearchStore(dataStore)
                assertEquals(ThemeMode.DARK, themeStore.read())
                assertEquals(listOf(search), searchStore.load())

                themeStore.save(ThemeMode.LIGHT)
                assertEquals(listOf(search), searchStore.load())
                searchStore.save(emptyList())
                assertEquals(ThemeMode.LIGHT, themeStore.read())
            } finally {
                scope.cancel()
            }
        }
}
