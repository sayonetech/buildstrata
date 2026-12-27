package com.example.app

/**
 * Where the backend is, without a trailing slash. The build sets BuildConfig.API_URL from API_URL in .env
 * (app/build.gradle.kts); the default reaches the backend on the computer that runs the emulator.
 */
fun apiUrl(value: String = BuildConfig.API_URL): String =
    value.trim().ifEmpty { DEFAULT_API_URL }.trimEnd('/')

const val DEFAULT_API_URL = "http://10.0.2.2:8000"
