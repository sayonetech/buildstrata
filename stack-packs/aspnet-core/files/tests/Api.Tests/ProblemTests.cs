using System.Net;
using System.Text.Json;
using Api.Infrastructure;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;

namespace Api.Tests;

public class ProblemTests(AppFactory app) : IClassFixture<AppFactory>
{
    static async Task<JsonElement> ProblemOf(HttpResponseMessage response)
    {
        Assert.Equal("application/problem+json", response.Content.Headers.ContentType?.MediaType);
        return JsonDocument.Parse(await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken)).RootElement;
    }

    [Fact]
    public async Task An_unknown_route_is_a_404_problem()
    {
        var response = await app.CreateClient().GetAsync(new Uri("/api/v1/nothing-here", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        var problem = await ProblemOf(response);
        Assert.Equal(404, problem.GetProperty("status").GetInt32());
        Assert.Equal("not_found", problem.GetProperty("code").GetString());
        Assert.Equal("/api/v1/nothing-here", problem.GetProperty("instance").GetString());
        Assert.Equal(response.Headers.GetValues("X-Request-ID").Single(), problem.GetProperty("request_id").GetString());
    }

    [Fact]
    public async Task Errors_are_problems_with_their_code()
    {
        await using var host = await StartWithRoutesAsync();
        var client = host.GetTestClient();

        var api = await client.GetAsync(new Uri("/api-error", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.Conflict, api.StatusCode);
        var problem = await ProblemOf(api);
        Assert.Equal("slot_taken", problem.GetProperty("code").GetString());
        Assert.Equal("The slot is taken.", problem.GetProperty("detail").GetString());

        var crash = await client.GetAsync(new Uri("/crash", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.InternalServerError, crash.StatusCode);
        var hidden = await ProblemOf(crash);
        Assert.Equal("internal_server_error", hidden.GetProperty("code").GetString());
        Assert.DoesNotContain("secret", hidden.GetProperty("detail").GetString(), StringComparison.Ordinal);

        var bad = await client.GetAsync(new Uri("/bad", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.BadRequest, bad.StatusCode);
        Assert.Equal("bad_request", (await ProblemOf(bad)).GetProperty("code").GetString());
    }

    /// <summary>A small app with the same error handling and three routes that fail.</summary>
    static async Task<WebApplication> StartWithRoutesAsync()
    {
        var builder = WebApplication.CreateBuilder();
        builder.WebHost.UseTestServer();
        builder.Services.AddProblems();
        var web = builder.Build();
        web.UseMiddleware<RequestIdMiddleware>();
        web.UseExceptionHandler();
        web.UseStatusCodePages();
        web.MapGet("/api-error", IResult () => throw new ApiException(409, "The slot is taken.", "slot_taken"));
        web.MapGet("/crash", IResult () => throw new InvalidOperationException("secret"));
        web.MapGet("/bad", IResult () => throw new BadHttpRequestException("bad"));
        await web.StartAsync(TestContext.Current.CancellationToken);
        return web;
    }

    [Theory]
    [InlineData(404, "not_found")]
    [InlineData(429, "too_many_requests")]
    [InlineData(599, "error")]
    public void Codes_are_the_status_in_snake_case(int status, string code) => Assert.Equal(code, Problems.Code(status));
}
