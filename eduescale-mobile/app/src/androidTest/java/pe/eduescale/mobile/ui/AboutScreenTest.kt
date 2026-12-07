package pe.eduescale.mobile.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.platform.app.InstrumentationRegistry
import com.google.gson.JsonParser
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import pe.eduescale.mobile.BuildConfig

class AboutScreenTest {
    @get:Rule
    val compose = createComposeRule()

    @Test
    fun showsApplicationVersionAndLicense() {
        val mapLibre =
            InstrumentationRegistry
                .getInstrumentation()
                .targetContext.assets
                .open("about_dependencies.json")
                .bufferedReader()
                .use { reader ->
                    JsonParser
                        .parseReader(reader)
                        .asJsonArray
                        .map { it.asJsonObject }
                        .single { it.get("name").asString == "org.maplibre.gl:android-sdk-opengl" }
                }
        val mapLibreVersion = mapLibre.get("version").asString
        assertEquals("BSD-2-Clause", mapLibre.get("license").asString)

        compose.setContent {
            MaterialTheme {
                AboutScreen(versionName = BuildConfig.VERSION_NAME)
            }
        }

        compose.onNodeWithText("Versión ${BuildConfig.VERSION_NAME}").assertIsDisplayed()
        compose.onNodeWithText("org.maplibre.gl:android-sdk-opengl").assertExists()
        compose.onNodeWithText("BSD-2-Clause").assertExists()
        compose.onNodeWithText(mapLibreVersion).assertExists()
        compose.onNode(hasText("Licencia") and hasClickAction()).performClick()
        compose.onNodeWithText("MIT License", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Permission is hereby granted", substring = true).assertExists()
    }

    @Test
    fun showsValhallaDependenciesOnlyInCompleteEdition() {
        compose.setContent {
            MaterialTheme {
                AboutScreen(versionName = BuildConfig.VERSION_NAME)
            }
        }

        assertEquals(
            if (BuildConfig.FLAVOR == "complete") 1 else 0,
            compose.onAllNodesWithText("io.github.rallista:valhalla-mobile").fetchSemanticsNodes().size,
        )
    }
}
