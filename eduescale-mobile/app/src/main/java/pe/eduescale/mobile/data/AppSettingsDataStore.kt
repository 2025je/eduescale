package pe.eduescale.mobile.data

import android.content.Context
import androidx.datastore.preferences.SharedPreferencesMigration
import androidx.datastore.preferences.preferencesDataStore
import pe.eduescale.mobile.ui.theme.THEME_PREFERENCES_NAME

internal val Context.appSettingsDataStore by preferencesDataStore(
    name = "app_settings",
    produceMigrations = { context -> listOf(SharedPreferencesMigration(context, THEME_PREFERENCES_NAME)) },
)
