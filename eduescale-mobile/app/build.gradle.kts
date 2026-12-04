import groovy.json.JsonOutput
import org.gradle.api.GradleException
import org.gradle.api.artifacts.ExternalModuleDependency
import org.gradle.api.artifacts.result.ResolvedDependencyResult
import org.gradle.api.attributes.Category
import org.gradle.api.file.DirectoryProperty
import org.gradle.api.provider.ListProperty
import org.gradle.api.tasks.Input
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.TaskAction
import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.google.devtools.ksp")
    id("com.google.dagger.hilt.android")
    id("io.gitlab.arturbosch.detekt")
    id("org.jlleitschuh.gradle.ktlint")
}

abstract class GenerateAboutDependencies : DefaultTask() {
    @get:Input
    abstract val entries: ListProperty<String>

    @get:OutputDirectory
    abstract val outputDirectory: DirectoryProperty

    @TaskAction
    fun generate() {
        val dependencies =
            entries.get().map { entry ->
                val (name, license, version) = entry.split('\t')
                mapOf("name" to name, "license" to license, "version" to version)
            }
        val output = outputDirectory.file("about_dependencies.json").get().asFile
        output.parentFile.mkdirs()
        output.writeText(JsonOutput.toJson(dependencies), Charsets.UTF_8)
    }
}

detekt {
    toolVersion = "1.23.8"
    baseline = file("detekt-baseline.xml")
}

ktlint {
    version.set("1.7.1")
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

val signingPropertiesPath = providers.environmentVariable("EDUESCALE_KEYSTORE_PROPERTIES").orNull
val releaseSigningProperties = Properties()

if (signingPropertiesPath != null) {
    val signingPropertiesFile = file(signingPropertiesPath)
    if (!signingPropertiesFile.isFile) {
        throw GradleException("No se encontró el archivo de propiedades de firma.")
    }
    signingPropertiesFile.inputStream().use { releaseSigningProperties.load(it) }

    val requiredSigningProperties =
        listOf(
            "storeFile",
            "storePassword",
            "keyAlias",
            "keyPassword",
        )
    val missingSigningProperties =
        requiredSigningProperties.filter {
            releaseSigningProperties.getProperty(it).isNullOrBlank()
        }
    if (missingSigningProperties.isNotEmpty()) {
        throw GradleException("Faltan propiedades requeridas para firmar release.")
    }
    if (!file(releaseSigningProperties.getProperty("storeFile")).isFile) {
        throw GradleException("No se encontró el keystore configurado para release.")
    }
}

android {
    lint {
        warningsAsErrors = true
    }

    namespace = "pe.eduescale.mobile"
    compileSdk = 37

    defaultConfig {
        applicationId = "pe.eduescale.mobile"
        minSdk = 26
        targetSdk = 37
        testInstrumentationRunner = "pe.eduescale.mobile.HiltTestRunner"
        versionCode = 1
        versionName = "1.0"
    }

    flavorDimensions += "edition"
    productFlavors {
        create("complete") {
            dimension = "edition"
        }
        create("lite") {
            dimension = "edition"
            applicationIdSuffix = ".lite"
            versionNameSuffix = "-lite"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    signingConfigs {
        if (signingPropertiesPath != null) {
            create("release") {
                storeFile = file(releaseSigningProperties.getProperty("storeFile"))
                storePassword = releaseSigningProperties.getProperty("storePassword")
                keyAlias = releaseSigningProperties.getProperty("keyAlias")
                keyPassword = releaseSigningProperties.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        getByName("debug") {
            if (signingPropertiesPath != null) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
        getByName("release") {
            if (signingPropertiesPath != null) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
        create("benchmark") {
            initWith(getByName("release"))
            signingConfig = signingConfigs.getByName("debug")
            matchingFallbacks += listOf("release")
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
}

tasks.withType<Test>().configureEach {
    for (directory in listOf(
        rootProject.file("test-fixtures"),
        rootProject.file("../test-fixtures"),
    )) {
        inputs.files(
            fileTree(directory) {
                include("desktop-contract-*.base64", "desktop-encrypted-school-data.base64", "eduescale-v1-cases.json")
            },
        )
    }
}

dependencies {
    val hiltVersion = "2.61"
    val composeBomVersion = "2026.12.00"
    val navigationVersion = "2.10.2"
    val roomVersion = "2.8.5"

    implementation("androidx.activity:activity-ktx:1.13.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.core:core-ktx:1.19.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-ktx:2.11.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.11.1")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.11.1")
    implementation("androidx.datastore:datastore-preferences:1.3.0")
    implementation("androidx.work:work-runtime-ktx:2.12.0")
    implementation("androidx.profileinstaller:profileinstaller:1.4.1")
    implementation("androidx.paging:paging-runtime:3.5.3")
    implementation("androidx.paging:paging-compose:3.5.3")
    implementation(platform("androidx.compose:compose-bom:$composeBomVersion"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material3.adaptive:adaptive:1.3.0")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.navigation:navigation-compose:$navigationVersion")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
    implementation("com.google.code.gson:gson:2.15.0")
    implementation("com.google.zxing:core:3.5.4")
    implementation("androidx.room:room-runtime:$roomVersion")
    implementation("androidx.room:room-ktx:$roomVersion")
    implementation("androidx.room:room-paging:$roomVersion")
    ksp("androidx.room:room-compiler:$roomVersion")
    implementation("com.google.dagger:hilt-android:$hiltVersion")
    ksp("com.google.dagger:hilt-android-compiler:$hiltVersion")
    implementation("com.squareup.okhttp3:okhttp:5.5.1")
    implementation("org.maplibre.gl:android-sdk-opengl:13.8.0")
    implementation("com.jakewharton.timber:timber:5.0.1")
    add("completeImplementation", "io.github.rallista:valhalla-mobile:0.6.6")
    add("completeImplementation", "io.github.rallista:valhalla-models:0.6.0")
    add("completeImplementation", "io.github.rallista:valhalla-models-config:0.6.0")

    testImplementation("junit:junit:4.13.2")
    testImplementation("androidx.navigation:navigation-testing:$navigationVersion")
    testImplementation("androidx.paging:paging-testing:3.5.3")
    testImplementation("app.cash.turbine:turbine:1.2.1")
    testImplementation("com.google.dagger:hilt-android-testing:$hiltVersion")
    testImplementation("com.squareup.okhttp3:mockwebserver:5.5.1")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.11.0")
    testImplementation("org.robolectric:robolectric:4.18.1")
    kspTest("com.google.dagger:hilt-android-compiler:$hiltVersion")
    androidTestImplementation("androidx.navigation:navigation-testing:$navigationVersion")
    androidTestImplementation("androidx.room:room-testing:$roomVersion")
    androidTestImplementation("app.cash.turbine:turbine:1.2.1")
    androidTestImplementation("com.google.dagger:hilt-android-testing:$hiltVersion")
    kspAndroidTest("com.google.dagger:hilt-android-compiler:$hiltVersion")
    androidTestImplementation(platform("androidx.compose:compose-bom:$composeBomVersion"))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}

androidComponents {
    onVariants { variant ->
        val runtime = configurations.named("${variant.name}RuntimeClasspath")
        val declared =
            listOf(
                configurations.named("implementation"),
                configurations.named("${variant.flavorName}Implementation"),
            )
        val generate =
            tasks.register<GenerateAboutDependencies>("generate${variant.name.replaceFirstChar { it.uppercase() }}AboutDependencies") {
                entries.set(
                    providers.provider {
                        val direct =
                            declared
                                .flatMap { configuration ->
                                    configuration
                                        .get()
                                        .dependencies
                                        .withType(ExternalModuleDependency::class.java)
                                        .filter { dependency ->
                                            dependency.attributes
                                                .getAttribute(Category.CATEGORY_ATTRIBUTE)
                                                ?.name
                                                ?.contains("platform") != true
                                        }.map { "${it.group}:${it.name}" }
                                }.toSet()
                        val resolved =
                            runtime
                                .get()
                                .incoming
                                .resolutionResult
                                .rootComponent
                                .get()
                                .dependencies
                                .filterIsInstance<ResolvedDependencyResult>()
                                .mapNotNull { it.selected.moduleVersion }
                                .associateBy { "${it.group}:${it.name}" }
                        val missing = direct - resolved.keys
                        if (missing.isNotEmpty()) {
                            throw GradleException("No se pudieron resolver las dependencias directas: $missing")
                        }
                        direct.sorted().map { name ->
                            val module = resolved.getValue(name)
                            val license =
                                when {
                                    module.group.startsWith("androidx.") -> "Apache-2.0"
                                    module.group == "org.jetbrains.kotlinx" -> "Apache-2.0"
                                    module.group == "com.google.code.gson" -> "Apache-2.0"
                                    module.group == "com.google.zxing" -> "Apache-2.0"
                                    module.group == "com.google.dagger" -> "Apache-2.0"
                                    module.group == "com.squareup.okhttp3" -> "Apache-2.0"
                                    module.group == "com.jakewharton.timber" -> "Apache-2.0"
                                    module.group == "org.maplibre.gl" -> "BSD-2-Clause"
                                    module.group == "io.github.rallista" -> "MIT"
                                    else -> "Licencia no especificada"
                                }
                            "$name\t$license\t${module.version}"
                        }
                    },
                )
            }
        variant.sources.assets?.addGeneratedSourceDirectory(generate, GenerateAboutDependencies::outputDirectory)
    }
}
