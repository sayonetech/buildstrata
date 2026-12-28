using System.Diagnostics;
using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Api.Infrastructure;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Diagnostics.HealthChecks;

namespace Api.Tests;

public class HealthTests(AppFactory app) : IClassFixture<AppFactory>
{
    [Fact]
    public async Task Healthz_answers_ok()
    {
        var response = await app.CreateClient().GetAsync(new Uri("/healthz", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var body = await response.Content.ReadFromJsonAsync<Dictionary<string, string>>(TestContext.Current.CancellationToken);
        Assert.Equal("ok", body!["status"]);
    }

    [Fact]
    public async Task Readyz_reports_each_check()
    {
        await app.MigrateAsync();
        var response = await app.CreateClient().GetAsync(new Uri("/readyz", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
        Assert.Equal("ok", body.RootElement.GetProperty("status").GetString());
        Assert.Equal("ok", body.RootElement.GetProperty("checks").GetProperty("database").GetString());
        Assert.Equal("ok", body.RootElement.GetProperty("checks").GetProperty("migrations").GetString());
    }

    [Fact]
    public async Task Pending_migrations_make_readyz_fail()
    {
        await using var fresh = new AppFactory();
        var response = await fresh.CreateClient().GetAsync(new Uri("/readyz", UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
        Assert.Equal("unavailable", body.RootElement.GetProperty("status").GetString());
        Assert.Equal("pending", body.RootElement.GetProperty("checks").GetProperty("migrations").GetString());
    }

    [Fact]
    public async Task A_database_that_does_not_answer_fails_the_checks()
    {
        var options = new DbContextOptionsBuilder<AppDbContext>().UseSqlite("Data Source=/nonexistent/folder/x.db").Options;
        await using var db = new AppDbContext(options);
        var context = new HealthCheckContext();
        var database = await new DatabaseCheck(db).CheckHealthAsync(context, TestContext.Current.CancellationToken);
        var migrations = await new MigrationsCheck(db).CheckHealthAsync(context, TestContext.Current.CancellationToken);
        Assert.Equal(HealthStatus.Unhealthy, database.Status);
        Assert.Equal(HealthStatus.Unhealthy, migrations.Status);
    }

    /// <summary>A database that never answers, and never looks at its cancellation token.</summary>
    public sealed class HangingCheck : IHealthCheck
    {
        public async Task<HealthCheckResult> CheckHealthAsync(HealthCheckContext context, CancellationToken cancellationToken = default)
        {
            await new TaskCompletionSource().Task;
            return HealthCheckResult.Healthy("ok");
        }
    }

    [Fact]
    public async Task A_check_that_hangs_is_a_timeout_within_the_deadline()
    {
        await app.MigrateAsync();
        using var slow = app.WithWebHostBuilder(b => b.ConfigureServices(s => s.AddHealthChecks().AddReadyCheck<HangingCheck>("slow")));
        var watch = Stopwatch.StartNew();
        var response = await slow.CreateClient().GetAsync(new Uri("/readyz", UriKind.Relative), TestContext.Current.CancellationToken);
        watch.Stop();
        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        Assert.True(watch.Elapsed < Health.Deadline + TimeSpan.FromSeconds(2), $"/readyz took {watch.Elapsed}");
        using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
        Assert.Equal("timeout", body.RootElement.GetProperty("checks").GetProperty("slow").GetString());
        Assert.Equal("ok", body.RootElement.GetProperty("checks").GetProperty("database").GetString());
    }

    [Fact]
    public async Task The_probe_exits_1_when_nothing_answers()
    {
        Environment.SetEnvironmentVariable("PORT", "1");
        try
        {
            Assert.Equal(1, await HealthProbe.RunAsync());
        }
        finally
        {
            Environment.SetEnvironmentVariable("PORT", null);
        }
    }

    [Fact]
    public async Task The_app_migrates_its_database()
    {
        await using var fresh = new AppFactory();
        _ = fresh.Services;
        await using var scope = fresh.Services.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        Assert.NotEmpty(await db.Database.GetPendingMigrationsAsync(TestContext.Current.CancellationToken));
        await fresh.MigrateAsync();
        Assert.Empty(await db.Database.GetPendingMigrationsAsync(TestContext.Current.CancellationToken));
    }
}
