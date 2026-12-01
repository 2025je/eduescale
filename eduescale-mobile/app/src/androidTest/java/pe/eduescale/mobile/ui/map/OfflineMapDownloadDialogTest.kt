package pe.eduescale.mobile.ui.map

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import pe.eduescale.mobile.map.OfflineMapBounds

class OfflineMapDownloadDialogTest {
    @get:Rule
    val compose = createComposeRule()

    @Test
    fun zoomSliderTracksChangesAndResetsForNewBounds() {
        val bounds = mutableStateOf(OfflineMapBounds(-77.0, -12.0, -76.999, -11.999, 4.0))
        var downloadedRange: Pair<Int, Int>? = null
        compose.setContent {
            MaterialTheme {
                OfflineMapDownloadDialog(
                    bounds = bounds.value,
                    onDismiss = {},
                    onDownload = { min, max -> downloadedRange = min to max },
                )
            }
        }

        compose.onNodeWithText("Zoom 2–6").assertIsDisplayed()
        compose
            .onAllNodes(SemanticsMatcher.keyIsDefined(SemanticsActions.SetProgress))[0]
            .performSemanticsAction(SemanticsActions.SetProgress) { it(3f) }
        compose.onNodeWithText("Zoom 3–6").assertIsDisplayed()
        compose.runOnIdle { bounds.value = bounds.value.copy(cameraZoom = 12.0) }
        compose.onNodeWithText("Zoom 10–14").assertIsDisplayed()
        compose.onNodeWithText("Descargar").performClick()
        compose.runOnIdle { assertEquals(10 to 14, downloadedRange) }
    }
}
