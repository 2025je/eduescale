pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "EduEscale"
include(":app")
include(":macrobenchmark")
include(":contracts")
project(":contracts").projectDir = file("../eduescale-contracts/kotlin")
