using System.Net;
using Api.Infrastructure;
using Microsoft.AspNetCore.Hosting;
using Microsoft.Extensions.Logging;

namespace Api.Tests;

public class MiddlewareTests(AppFactory app) : IClassFixture<AppFactory>
{
    [Fact]
    public async Task A_sane_request_id_is_kept_and_a_new_one_made_otherwise()
    {
        var client = app.CreateClient();
        using var given = new HttpRequestMessage(HttpMethod.Get, "/healthz");
        given.Headers.Add("X-Request-ID", "abc-123");
        var kept = await client.SendAsync(given, TestContext.Current.CancellationToken);
        Assert.Equal("abc-123", kept.Headers.GetValues("X-Request-ID").Single());

        using var odd = new HttpRequestMessage(HttpMethod.Get, "/healthz");
        odd.Headers.Add("X-Request-ID", "no spaces allowed");
        var made = await client.SendAsync(odd, TestContext.Current.CancellationToken);
        Assert.Equal(32, made.Headers.GetValues("X-Request-ID").Single().Length);
    }

    [Fact]
    public async Task Answers_carry_security_headers()
    {
        var response = await app.CreateClient().GetAsync(new Uri("/healthz", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
        Assert.Equal("DENY", response.Headers.GetValues("X-Frame-Options").Single());
        Assert.False(response.Headers.Contains("Strict-Transport-Security"));
    }

    [Fact]
    public async Task Production_adds_hsts_and_hides_the_docs()
    {
        using var production = app.WithWebHostBuilder(b => b.UseEnvironment("Production"));
        var client = production.CreateClient();
        var response = await client.GetAsync(new Uri("/healthz", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.True(response.Headers.Contains("Strict-Transport-Security"));
        var docs = await client.GetAsync(new Uri(ApiDocs.SchemaPath, UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.NotFound, docs.StatusCode);
    }

    [Fact]
    public async Task Cors_allows_the_configured_origins()
    {
        using var cors = app.WithWebHostBuilder(b => b.UseSetting("CORS_ORIGINS", "http://localhost:3000"));
        using var request = new HttpRequestMessage(HttpMethod.Options, "/api/v1/ping");
        request.Headers.Add("Origin", "http://localhost:3000");
        request.Headers.Add("Access-Control-Request-Method", "GET");
        var response = await cors.CreateClient().SendAsync(request, TestContext.Current.CancellationToken);
        Assert.Equal("http://localhost:3000", response.Headers.GetValues("Access-Control-Allow-Origin").Single());
    }

    [Fact]
    public async Task The_api_is_rate_limited()
    {
        using var limited = app.WithWebHostBuilder(b => b.UseSetting("RATE_LIMIT_PER_MINUTE", "1"));
        var client = limited.CreateClient();
        var first = await client.GetAsync(new Uri("/api/v1/ping", UriKind.Relative), TestContext.Current.CancellationToken);
        var second = await client.GetAsync(new Uri("/api/v1/ping", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, first.StatusCode);
        Assert.Equal(HttpStatusCode.TooManyRequests, second.StatusCode);
    }

    [Theory]
    [InlineData("debug", LogLevel.Debug)]
    [InlineData("info", LogLevel.Information)]
    [InlineData("WARNING", LogLevel.Warning)]
    [InlineData("error", LogLevel.Error)]
    [InlineData("critical", LogLevel.Critical)]
    [InlineData(null, LogLevel.Information)]
    public void Log_levels_read_like_python_names(string? name, LogLevel level) => Assert.Equal(level, Observability.Level(name));

    [Fact]
    public async Task Json_logs_and_error_reporting_start()
    {
        using var configured = app.WithWebHostBuilder(b => b
            .UseSetting("LOG_FORMAT", "json")
            .UseSetting("LOG_LEVEL", "debug")
            .UseSetting("SENTRY_DSN", "https://public" + "@" + "sentry.invalid/1")
            .UseSetting("SENTRY_TRACES_SAMPLE_RATE", "0"));
        var response = await configured.CreateClient().GetAsync(new Uri("/healthz", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }
}
