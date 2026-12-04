package pe.eduescale.mobile.ui.schools

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import com.google.zxing.BinaryBitmap
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import pe.eduescale.mobile.data.SchoolCoordinates

class SchoolNavigationQrUiTest {
    @get:Rule
    val compose = createComposeRule()

    @Test
    fun renderedCodesCanBeScannedAndFollowCoordinateChanges() {
        val coordinates = mutableStateOf(SchoolCoordinates(-12.1, -77.2))
        compose.setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                SchoolNavigationQrSection(coordinates.value)
            }
        }

        compose.onNodeWithContentDescription("Código QR de Google Maps").assertDoesNotExist()
        compose.onNodeWithContentDescription("Código QR de Waze").assertDoesNotExist()
        compose.onNodeWithText("Códigos QR de ubicación").performClick()
        assertEquals(
            "https://www.google.com/maps/search/?api=1&query=-12.1%2C-77.2",
            decode("Código QR de Google Maps"),
        )
        assertEquals(
            "https://waze.com/ul?ll=-12.1,-77.2&navigate=yes",
            decode("Código QR de Waze"),
        )
        compose.runOnIdle { coordinates.value = SchoolCoordinates(-3.7, -73.2) }
        assertEquals(
            "https://waze.com/ul?ll=-3.7,-73.2&navigate=yes",
            decode("Código QR de Waze"),
        )
        compose.onNodeWithText("Códigos QR de ubicación").performClick()
        compose.onNodeWithContentDescription("Código QR de Google Maps").assertDoesNotExist()
    }

    @Test
    fun missingCoordinatesExplainWhyCodesAreUnavailable() {
        compose.setContent {
            MaterialTheme {
                SchoolNavigationQrSection(null)
            }
        }

        compose.onNodeWithText("No hay coordenadas válidas para generar los códigos QR.").assertDoesNotExist()
        compose.onNodeWithText("Códigos QR de ubicación").performClick()
        compose.onNodeWithText("No hay coordenadas válidas para generar los códigos QR.").assertIsDisplayed()
        compose.onNodeWithContentDescription("Código QR de Google Maps").assertDoesNotExist()
        compose.onNodeWithContentDescription("Código QR de Waze").assertDoesNotExist()
    }

    private fun decode(description: String): String {
        val bitmap =
            compose
                .onNodeWithContentDescription(description)
                .captureToImage()
                .asAndroidBitmap()
        val pixels = IntArray(bitmap.width * bitmap.height)
        bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
        val source = RGBLuminanceSource(bitmap.width, bitmap.height, pixels)
        return QRCodeReader().decode(BinaryBitmap(HybridBinarizer(source))).text
    }
}
