package com.example.app.api

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test

/** The real transport, against a server on this machine (the JDK's own). */
class UrlConnectionTransportTest {
    private lateinit var server: HttpServer
    private var received = ""

    @Before
    fun start() {
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/echo") { exchange ->
            received = exchange.requestBody.bufferedReader().readText()
            val body = """{"method": "${exchange.requestMethod}"}""".toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.createContext("/missing") { exchange ->
            val body = """{"title": "Not Found"}""".toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/problem+json")
            exchange.sendResponseHeaders(404, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
    }

    @After
    fun stop() = server.stop(0)

    private fun url(path: String) = "http://127.0.0.1:${server.address.port}$path"

    @Test
    fun sendsTheBodyAndReadsTheAnswer() {
        val response = UrlConnectionTransport.send(
            HttpRequest(
                "POST",
                url("/echo"),
                mapOf("Content-Type" to "application/json"),
                """{"a": 1}"""
            )
        )
        assertEquals(200, response.status)
        assertEquals("application/json", response.contentType)
        assertEquals("""{"method": "POST"}""", response.body)
        assertEquals("""{"a": 1}""", received)
    }

    @Test
    fun readsTheErrorBody() {
        val response = UrlConnectionTransport.send(HttpRequest("GET", url("/missing"), emptyMap()))
        assertEquals(404, response.status)
        assertEquals("""{"title": "Not Found"}""", response.body)
    }
}
