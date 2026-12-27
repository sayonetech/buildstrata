// The Android app: Kotlin and Jetpack Compose. AGP 9 compiles Kotlin itself (built-in Kotlin), so there is no
// Kotlin Android plugin; the Compose compiler plugin comes with the Kotlin version in gradle/libs.versions.toml.
plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.ktlint)
}

// Where the backend is: -PapiUrl=..., else API_URL (scripts/native.sh reads it from .env), else the computer that
// runs the emulator (10.0.2.2 is its loopback address as the Android emulator sees it).
val apiUrl: String =
    providers
        .gradleProperty("apiUrl")
        .orElse(providers.environmentVariable("API_URL"))
        .getOrElse("http://10.0.2.2:8000")

android {
    namespace = "com.example.app"
    // 37.2: Compose 1.13 needs API level 37.1 or later
    compileSdk {
        version = release(37) { minorApiLevel = 2 }
    }

    defaultConfig {
        // TODO: your own store id (docs/stack-conventions.md)
        applicationId = "com.example.app"
        minSdk = 26
        targetSdk = 37
        versionCode = 1
        versionName = "0.1.0"
        buildConfigField("String", "API_URL", "\"$apiUrl\"")
    }

    buildTypes {
        debug {
            // JaCoCo for the unit tests: createDebugUnitTestCoverageReport (scripts/native.sh coverage)
            enableUnitTestCoverage = true
        }
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        buildConfig = true
        compose = true
    }
}

ktlint {
    version.set(libs.versions.ktlint)
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.compose.material3)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)
    debugImplementation(libs.compose.ui.tooling)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
}
