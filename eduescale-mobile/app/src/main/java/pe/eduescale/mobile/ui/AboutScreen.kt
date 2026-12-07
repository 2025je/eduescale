package pe.eduescale.mobile.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import pe.eduescale.mobile.R
import pe.eduescale.mobile.ui.components.BrandHeader

private data class AboutDependency(
    val name: String,
    val license: String,
    val version: String,
)

@Composable
internal fun AboutScreen(versionName: String) {
    var showLicense by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val dependencies =
        remember(context) {
            context.assets.open("about_dependencies.json").bufferedReader().use { reader ->
                Gson().fromJson<List<AboutDependency>>(
                    reader,
                    object : TypeToken<List<AboutDependency>>() {}.type,
                )
            }
        }

    Column(
        modifier =
            Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .windowInsetsPadding(WindowInsets.statusBars)
                .padding(horizontal = 16.dp),
    ) {
        Column(
            modifier =
                Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            BrandHeader(modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
            Text("Acerca de EduEscale", style = MaterialTheme.typography.headlineSmall)
            AboutApplicationCard(versionName)
            AboutTabs(
                showLicense = showLicense,
                dependencyCount = dependencies.size,
                onSelectLicense = { showLicense = true },
                onSelectDependencies = { showLicense = false },
            )
            if (showLicense) {
                AboutLicense()
            } else {
                AboutDependencies(dependencies)
            }
        }
    }
}

@Composable
private fun AboutApplicationCard(versionName: String) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surface,
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text(
                "EduEscale",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
            )
            Text("Versión $versionName")
            Text(
                "Licencia MIT · Copyright © 2026 2025je",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun AboutTabs(
    showLicense: Boolean,
    dependencyCount: Int,
    onSelectLicense: () -> Unit,
    onSelectDependencies: () -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        FilterChip(
            selected = !showLicense,
            onClick = onSelectDependencies,
            label = { Text("Dependencias ($dependencyCount)") },
        )
        FilterChip(
            selected = showLicense,
            onClick = onSelectLicense,
            label = { Text("Licencia") },
        )
    }
}

@Composable
private fun AboutLicense() {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surface,
    ) {
        Text(
            text = stringResource(R.string.app_license),
            modifier = Modifier.padding(16.dp),
            style = MaterialTheme.typography.bodySmall,
        )
    }
}

@Composable
private fun AboutDependencies(dependencies: List<AboutDependency>) {
    Text(
        "Dependencias directas de ejecución. No se incluyen las transitivas ni las de pruebas.",
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surface,
    ) {
        AboutDependencyTable(dependencies)
    }
}

@Composable
private fun AboutDependencyTable(dependencies: List<AboutDependency>) {
    Column(modifier = Modifier.horizontalScroll(rememberScrollState())) {
        Row {
            AboutDependencyCell("Nombre", 250.dp, header = true)
            AboutDependencyCell("Licencia", 115.dp, header = true)
            AboutDependencyCell("Versión", 120.dp, header = true)
        }
        HorizontalDivider()
        dependencies.forEachIndexed { index, dependency ->
            Row {
                AboutDependencyCell(dependency.name, 250.dp)
                AboutDependencyCell(dependency.license, 115.dp)
                AboutDependencyCell(dependency.version, 120.dp)
            }
            if (index < dependencies.lastIndex) {
                HorizontalDivider()
            }
        }
    }
}

@Composable
private fun AboutDependencyCell(
    text: String,
    cellWidth: Dp,
    header: Boolean = false,
) {
    Text(
        text = text,
        modifier = Modifier.width(cellWidth).padding(horizontal = 10.dp, vertical = 9.dp),
        style =
            if (header) {
                MaterialTheme.typography.labelLarge
            } else {
                MaterialTheme.typography.bodySmall
            },
        fontWeight = if (header) FontWeight.SemiBold else FontWeight.Normal,
    )
}
