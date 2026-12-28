using Api.Infrastructure;
using Microsoft.AspNetCore.Builder;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;

namespace Api.Tests;

public class DatabaseUrlTests
{
    [Fact]
    public void Postgres_urls_become_npgsql_connection_strings()
    {
        var (kind, connection) = DatabaseUrl.Parse("postgres://app:s%40fe@db:5433/shop");
        Assert.Equal(DatabaseKind.Postgres, kind);
        Assert.Contains("host=db", connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("port=5433", connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("database=shop", connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("username=app", connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("password=s@fe", connection, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Mysql_urls_get_the_default_port()
    {
        var (kind, connection) = DatabaseUrl.Parse("mysql://app@db/shop");
        Assert.Equal(DatabaseKind.MySql, kind);
        Assert.Contains("port=3306", connection, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("password", connection, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Sql_server_urls_in_prisma_form_are_read()
    {
        var (kind, connection) = DatabaseUrl.Parse("sqlserver://localhost:1433;database=shop;user=sa;password=x");
        Assert.Equal(DatabaseKind.SqlServer, kind);
        Assert.Contains("server=localhost,1433", connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("user id=sa", connection, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Sql_server_trusts_the_certificate_only_on_this_machine_or_when_asked()
    {
        Assert.DoesNotContain("trustservercertificate", DatabaseUrl.Parse("sqlserver://db.example.com:1433;database=shop").Connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("trustservercertificate=True", DatabaseUrl.Parse("sqlserver://127.0.0.1:1433;database=shop").Connection, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("trustservercertificate=true", DatabaseUrl.Parse("sqlserver://db:1433;trustServerCertificate=true").Connection, StringComparison.OrdinalIgnoreCase);
    }

    [Theory]
    [InlineData("postgres://app@db/shop?sslmode=require", "ssl mode=Require")]
    [InlineData("postgres://app@db/shop?sslmode=verify-full&sslrootcert=/certs/ca.pem", "ssl mode=VerifyFull")]
    [InlineData("postgres://app@db/shop?sslmode=verify-full&sslrootcert=/certs/ca.pem", "root certificate=/certs/ca.pem")]
    [InlineData("mysql://app@db/shop?sslmode=require", "sslmode=Required")]
    [InlineData("mysql://app@db/shop?sslmode=verify-full", "sslmode=VerifyFull")]
    public void Tls_options_are_kept(string url, string expected) =>
        Assert.Contains(expected, DatabaseUrl.Parse(url).Connection, StringComparison.OrdinalIgnoreCase);

    [Theory]
    [InlineData("postgres://app@db/shop", "timeout=5", "command timeout=30")]
    [InlineData("mysql://app@db/shop", "connection timeout=5", "default command timeout=30")]
    [InlineData("sqlserver://db:1433;database=shop", "connect timeout=5", "command timeout=30")]
    public void Urls_get_connect_and_command_time_limits(string url, string connect, string command)
    {
        var parts = DatabaseUrl.Parse(url).Connection.Split(';').Select(part => part.Trim().ToUpperInvariant()).ToList();
        Assert.Contains(connect.ToUpperInvariant(), parts);
        Assert.Contains(command.ToUpperInvariant(), parts);
    }

    [Fact]
    public void A_sql_server_url_may_set_its_own_time_limits() =>
        Assert.Contains("command timeout=60", DatabaseUrl.Parse("sqlserver://db:1433;command timeout=60").Connection, StringComparison.OrdinalIgnoreCase);

    [Theory]
    [InlineData("postgres://app@db/shop?sslmode=sometimes")]
    [InlineData("postgres://app@db/shop?connect_timeout=5")]
    public void Unknown_options_are_refused(string url) => Assert.Throws<ArgumentException>(() => DatabaseUrl.Parse(url));

    [Theory]
    [InlineData("sqlite://local.db", DatabaseKind.Sqlite)]
    [InlineData("Data Source=local.db", DatabaseKind.Sqlite)]
    [InlineData("Host=db;Database=shop", DatabaseKind.Postgres)]
    [InlineData("Server=db;Database=shop", DatabaseKind.SqlServer)]
    public void Other_forms_are_recognised(string url, DatabaseKind kind) => Assert.Equal(kind, DatabaseUrl.Parse(url).Kind);

    [Theory]
    [InlineData("redis://localhost:6379/0", "localhost:6379,abortConnect=false,defaultDatabase=0")]
    [InlineData("rediss://user:pw@cache:6380", "cache:6380,abortConnect=false,password=pw,user=user,ssl=true")]
    [InlineData("localhost:6379", "localhost:6379")]
    public void Redis_urls_become_options(string url, string options) => Assert.Equal(options, DatabaseUrl.Redis(url));
}

public class DotEnvTests
{
    [Fact]
    public void Lines_become_settings_and_the_environment_wins()
    {
        Environment.SetEnvironmentVariable("DOTENV_TEST_SET", "from-environment");
        try
        {
            var values = DotEnv.Parse(["# a comment", "", "PLAIN=1", "QUOTED=\"two words\"", "DOTENV_TEST_SET=from-file", "no-equals"]);
            Assert.Equal("1", values["PLAIN"]);
            Assert.Equal("two words", values["QUOTED"]);
            Assert.False(values.ContainsKey("DOTENV_TEST_SET"));
            Assert.Equal(2, values.Count);
        }
        finally
        {
            Environment.SetEnvironmentVariable("DOTENV_TEST_SET", null);
        }
    }

    [Fact]
    public async Task Development_reads_dot_env_from_the_content_root()
    {
        var root = Directory.CreateTempSubdirectory("api-dotenv-").FullName;
        try
        {
            await File.WriteAllTextAsync(Path.Combine(root, ".env"), "DOTENV_FILE_TEST=yes\n", TestContext.Current.CancellationToken);
            var builder = WebApplication.CreateBuilder(new WebApplicationOptions { EnvironmentName = "Development", ContentRootPath = root });
            builder.AddDotEnv();
            Assert.Equal("yes", builder.Configuration["DOTENV_FILE_TEST"]);

            var testing = WebApplication.CreateBuilder(new WebApplicationOptions { EnvironmentName = "Testing", ContentRootPath = root });
            testing.AddDotEnv();
            Assert.Null(testing.Configuration["DOTENV_FILE_TEST"]);
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }
}

public class MigrateTests
{
    [Fact]
    public async Task Migrate_applies_every_migration()
    {
        var file = Path.Combine(Path.GetTempPath(), $"api-migrate-{Guid.NewGuid():N}.db");
        var builder = WebApplication.CreateBuilder(new WebApplicationOptions { EnvironmentName = "Testing" });
        builder.Configuration["DATABASE_URL"] = $"Data Source={file}";
        builder.Services.AddAppDatabase(builder.Configuration);
        await using var app = builder.Build();
        await app.MigrateDatabaseAsync();
        await using var scope = app.Services.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        Assert.Empty(await db.Database.GetPendingMigrationsAsync(TestContext.Current.CancellationToken));
        Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
        File.Delete(file);
    }
}
