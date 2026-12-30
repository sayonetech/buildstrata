package com.example.app.api

import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/** One HTTP exchange; tests pass their own [Transport] instead of the network. */
data class HttpRequest(
    val method: String,
    val url: String,
    val headers: Map<String, String>,
    val body: String? = null
)

data class HttpResponse(val status: Int, val contentType: String?, val body: String)

fun interface Transport {
    fun send(request: HttpRequest): HttpResponse
}

/** An error status from the backend, with its RFC 9457 problem document when it sent one. */
class ApiException(val status: Int, val problem: JsonObject? = null) :
    Exception(
        problem?.get("detail")?.jsonPrimitive?.contentOrNull
            ?: problem?.get("title")?.jsonPrimitive?.contentOrNull
            ?: "HTTP $status"
    )

/** A success status whose body is not the JSON it claims to be, such as an answer cut off on the way. */
class BadResponseException(url: String, cause: Throwable) :
    java.io.IOException("The answer from $url is not valid JSON", cause)

/** Calls the backend (paths such as /api/v1/things) and decodes its JSON. */
class ApiClient(
    val baseUrl: String,
    private val transport: Transport = UrlConnectionTransport,
    private val dispatcher: CoroutineDispatcher = Dispatchers.IO
) {
    suspend fun get(path: String): JsonElement? = send(HttpRequest("GET", baseUrl + path, ACCEPT))

    suspend fun post(path: String, body: JsonElement): JsonElement? = send(
        HttpRequest(
            "POST",
            baseUrl + path,
            ACCEPT + ("Content-Type" to "application/json"),
            body.toString()
        )
    )

    /** True when the backend answers its liveness route, /healthz, with {"status": "ok"}. */
    suspend fun backendIsUp(): Boolean = try {
        val body = get("/healthz")
        body is JsonObject && body["status"]?.jsonPrimitive?.contentOrNull == "ok"
    } catch (e: ApiException) {
        false
    } catch (e: java.io.IOException) {
        false
    }

    private suspend fun send(request: HttpRequest): JsonElement? {
        val response = withContext(dispatcher) { transport.send(request) }
        val isJson = response.contentType.orEmpty().contains("json") && response.body.isNotEmpty()
        val json =
            try {
                if (isJson) Json.parseToJsonElement(response.body) else null
            } catch (e: SerializationException) {
                // A cut-off answer, or an error page sent as JSON: an error status still names the status.
                if (response.status >= 400) null else throw BadResponseException(request.url, e)
            }
        if (response.status >= 400) throw ApiException(response.status, json as? JsonObject)
        return json
    }

    private companion object {
        val ACCEPT = mapOf("Accept" to "application/json, application/problem+json")
    }
}

/** The network, through java.net. */
object UrlConnectionTransport : Transport {
    override fun send(request: HttpRequest): HttpResponse {
        val connection = URL(request.url).openConnection() as HttpURLConnection
        try {
            connection.requestMethod = request.method
            connection.connectTimeout = TIMEOUT_MS
            connection.readTimeout = TIMEOUT_MS
            request.headers.forEach { (name, value) -> connection.setRequestProperty(name, value) }
            request.body?.let { body ->
                connection.doOutput = true
                connection.outputStream.use { it.write(body.toByteArray()) }
            }
            val status = connection.responseCode
            val stream = if (status >= 400) connection.errorStream else connection.inputStream
            val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            return HttpResponse(status, connection.contentType, text)
        } finally {
            connection.disconnect()
        }
    }

    private const val TIMEOUT_MS = 10_000
}
