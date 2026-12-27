package com.example.app

import org.junit.Assert.assertEquals
import org.junit.Test

class ConfigTest {
    @Test
    fun trailingSlashesGo() {
        assertEquals("https://api.example.com", apiUrl("https://api.example.com//"))
    }

    @Test
    fun theBuildSetsTheDefault() {
        assertEquals(apiUrl(BuildConfig.API_URL), apiUrl())
    }

    @Test
    fun emptyMeansTheEmulatorDefault() {
        assertEquals(DEFAULT_API_URL, apiUrl("  "))
    }

    @Test
    fun statusTextNamesEachState() {
        assertEquals("Checking the backend…", statusText(null))
        assertEquals("The backend is up", statusText(true))
        assertEquals("The backend cannot be reached", statusText(false))
    }
}
