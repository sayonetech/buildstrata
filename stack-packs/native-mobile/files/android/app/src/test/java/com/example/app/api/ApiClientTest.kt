package com.example.app.api

import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class ApiClientTest {
    private val sent = mutableListOf<HttpRequest>()

    private fun client(status: Int, body: String, contentType: String? = "application/json") =
        ApiClient(
            baseUrl = "http://backend.test",
            transport = { request ->
                sent += request
                HttpResponse(status, contentType, body)
            }
        )

    @Test
    fun getDecodesJsonFromTheBaseUrl() = runTest {
        val body = client(200, """{"items": []}""").get("/api/v1/things")
        assertEquals("http://backend.test/api/v1/things", sent.single().url)
        assertEquals("GET", sent.single().method)
        assertTrue(body!!.jsonObject.containsKey("items"))
    }

    @Test
    fun postSendsJson() = runTest {
        client(201, """{"id": 1}""").post(
            "/api/v1/things",
            buildJsonObject {
                put("name", "a")
            }
        )
        assertEquals("POST", sent.single().method)
        assertEquals("application/json", sent.single().headers["Content-Type"])
        assertEquals("""{"name":"a"}""", sent.single().body)
    }

    @Test
    fun anErrorStatusThrowsTheProblemDocument() = runTest {
        val problem = """{"title": "Not Found", "status": 404, "detail": "No such thing"}"""
        try {
            client(404, problem, "application/problem+json").get("/api/v1/things/9")
            fail("expected ApiException")
        } catch (e: ApiException) {
            assertEquals(404, e.status)
            assertEquals("No such thing", e.message)
            assertEquals("Not Found", e.problem!!["title"]!!.jsonPrimitive.content)
        }
    }

    @Test
    fun anErrorWithoutJsonNamesTheStatus() = runTest {
        try {
            client(502, "Bad Gateway", "text/plain").get("/api/v1/things")
            fail("expected ApiException")
        } catch (e: ApiException) {
            assertEquals("HTTP 502", e.message)
        }
    }

    @Test
    fun anErrorPageThatIsNotJsonStillNamesTheStatus() = runTest {
        try {
            client(500, "<html>Internal Server Error</html>").get("/api/v1/things")
            fail("expected ApiException")
        } catch (e: ApiException) {
            assertEquals(500, e.status)
            assertEquals("HTTP 500", e.message)
        }
    }

    @Test
    fun aCutOffBodyIsABadResponse() = runTest {
        try {
            client(200, """{"items": [""").get("/api/v1/things")
            fail("expected BadResponseException")
        } catch (e: BadResponseException) {
            assertTrue(e.message!!.contains("http://backend.test/api/v1/things"))
        }
    }

    @Test
    fun anEmptyAnswerIsNoBody() = runTest {
        assertEquals(null, client(204, "").post("/api/v1/things", buildJsonObject {}))
    }

    @Test
    fun backendIsDownWhenItAnswersWithBrokenJson() = runTest {
        assertFalse(client(200, """{"status": "o""").backendIsUp())
    }

    @Test
    fun backendIsUpReadsTheHealthRoute() = runTest {
        assertTrue(client(200, """{"status": "ok"}""").backendIsUp())
        assertEquals("http://backend.test/healthz", sent.single().url)
        assertFalse(client(503, """{"status": "unavailable"}""").backendIsUp())
    }

    @Test
    fun backendIsDownWhenTheNetworkFails() = runTest {
        val refused = Transport { throw java.io.IOException("refused") }
        val offline =
            ApiClient("http://backend.test", refused, StandardTestDispatcher(testScheduler))
        assertFalse(offline.backendIsUp())
    }
}
