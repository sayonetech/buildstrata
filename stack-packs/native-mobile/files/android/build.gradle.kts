// The plugins every module uses, with the versions from gradle/libs.versions.toml. Their versions, with what they
// pull in, are pinned in buildscript-gradle.lockfile (`sh scripts/native.sh lock` writes it again).
buildscript {
    configurations.classpath {
        resolutionStrategy.activateDependencyLocking()
    }
}

plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.ktlint) apply false
}
