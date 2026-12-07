package pe.eduescale.mobile.ui.schools

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.google.zxing.BarcodeFormat
import com.google.zxing.EncodeHintType
import com.google.zxing.common.BitMatrix
import com.google.zxing.qrcode.QRCodeWriter
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel
import pe.eduescale.mobile.data.SchoolCoordinates
import pe.eduescale.mobile.navigation.SchoolNavigationLinks
import kotlin.math.floor
import kotlin.math.min

private const val QR_MARGIN_MODULES = 4
private const val MAX_LATITUDE = 90.0
private const val MAX_LONGITUDE = 180.0

internal fun navigationQrMatrix(link: String): BitMatrix =
    QRCodeWriter().encode(
        link,
        BarcodeFormat.QR_CODE,
        0,
        0,
        mapOf(
            EncodeHintType.ERROR_CORRECTION to ErrorCorrectionLevel.M,
            EncodeHintType.MARGIN to QR_MARGIN_MODULES,
        ),
    )

@OptIn(ExperimentalLayoutApi::class)
@Suppress("FunctionNaming")
@Composable
internal fun SchoolNavigationQrSection(coordinates: SchoolCoordinates?) {
    var expanded by remember { mutableStateOf(false) }
    val validCoordinates =
        coordinates?.takeIf {
            it.latitude.isFinite() && it.latitude in -MAX_LATITUDE..MAX_LATITUDE &&
                it.longitude.isFinite() && it.longitude in -MAX_LONGITUDE..MAX_LONGITUDE
        }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        TextButton(
            onClick = { expanded = !expanded },
            modifier =
                Modifier
                    .fillMaxWidth()
                    .semantics { stateDescription = if (expanded) "Expandido" else "Contraído" },
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "Códigos QR de ubicación",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                )
                Icon(
                    if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                    contentDescription = null,
                )
            }
        }
        if (expanded && validCoordinates == null) {
            Text(
                "No hay coordenadas válidas para generar los códigos QR.",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else if (expanded && validCoordinates != null) {
            FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                NavigationQr(
                    label = "Google Maps",
                    link = SchoolNavigationLinks.googleMapsLocation(validCoordinates),
                )
                NavigationQr(
                    label = "Waze",
                    link = SchoolNavigationLinks.wazeDirections(validCoordinates),
                )
            }
        }
    }
}

@Suppress("FunctionNaming")
@Composable
private fun NavigationQr(
    label: String,
    link: String,
) {
    val matrix = remember(link) { navigationQrMatrix(link) }
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(label, style = MaterialTheme.typography.labelLarge)
        Canvas(
            modifier =
                Modifier
                    .size(144.dp)
                    .semantics { contentDescription = "Código QR de $label" },
        ) {
            drawRect(Color.White)
            val module = floor(min(size.width / matrix.width, size.height / matrix.height))
            val left = floor((size.width - module * matrix.width) / 2)
            val top = floor((size.height - module * matrix.height) / 2)
            for (y in 0 until matrix.height) {
                for (x in 0 until matrix.width) {
                    if (matrix[x, y]) {
                        drawRect(
                            Color.Black,
                            topLeft = Offset(left + x * module, top + y * module),
                            size = Size(module, module),
                        )
                    }
                }
            }
        }
    }
}
