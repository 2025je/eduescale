package pe.eduescale.mobile.ui.schools

import com.google.zxing.BinaryBitmap
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import pe.eduescale.mobile.data.SchoolCoordinates
import pe.eduescale.mobile.navigation.SchoolNavigationLinks

@RunWith(RobolectricTestRunner::class)
class SchoolNavigationQrTest {
    @Test
    fun encodesBothNavigationLinksWithTheSelectedCoordinates() {
        val coordinates = SchoolCoordinates(-12.1, -77.2)
        val google = SchoolNavigationLinks.googleMapsLocation(coordinates)
        val waze = SchoolNavigationLinks.wazeDirections(coordinates)

        assertEquals("https://www.google.com/maps/search/?api=1&query=-12.1%2C-77.2", decode(google))
        assertEquals("https://waze.com/ul?ll=-12.1,-77.2&navigate=yes", decode(waze))
    }

    private fun decode(link: String): String {
        val matrix = navigationQrMatrix(link)
        val scale = 4
        val width = matrix.width * scale
        val height = matrix.height * scale
        val pixels =
            IntArray(width * height) { index ->
                if (matrix[index % width / scale, index / width / scale]) 0xff000000.toInt() else 0xffffffff.toInt()
            }
        val source = RGBLuminanceSource(width, height, pixels)
        return QRCodeReader().decode(BinaryBitmap(HybridBinarizer(source))).text
    }
}
