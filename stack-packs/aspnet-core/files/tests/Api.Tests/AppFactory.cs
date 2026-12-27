using Api.Infrastructure;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;

namespace Api.Tests;

/// <summary>
/// The app in memory, in the Testing environment (no .env read), on its own SQLite file with every migration
/// applied. Share one per test class: `public class XTests(AppFactory app) : IClassFixture&lt;AppFactory&gt;`.
/// </summary>
public sealed class AppFactory : WebApplicationFactory<Program>
{
    readonly string _database = Path.Combine(Path.GetTempPath(), $"api-tests-{Guid.NewGuid():N}.db");

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");
        builder.UseSetting("DATABASE_URL", $"Data Source={_database}");
        builder.UseSetting("REDIS_URL", string.Empty);
        builder.UseSetting("JOBS_SERVER", "false");
        builder.UseSetting("RATE_LIMIT_PER_MINUTE", "1000");
    }

    public async Task MigrateAsync()
    {
        await using var scope = Services.CreateAsyncScope();
        await scope.ServiceProvider.GetRequiredService<AppDbContext>().Database.MigrateAsync(TestContext.Current.CancellationToken);
    }

    public override async ValueTask DisposeAsync()
    {
        await base.DisposeAsync();
        Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
        File.Delete(_database);
    }
}
