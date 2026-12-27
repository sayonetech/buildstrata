using System.Net;
using System.Text.Json;
using System.Text.Json.Nodes;
using Api.Infrastructure;

namespace Api.Tests;

/// <summary>
/// The API's OpenAPI 3.1 document builds, and openapi.json in the repo is the same document: after an API change run
/// `OPENAPI_UPDATE=1 dotnet test` (it rewrites the file) and commit it.
/// </summary>
public class OpenApiTests(AppFactory app) : IClassFixture<AppFactory>
{
    [Fact]
    public async Task The_schema_builds_and_matches_openapi_json()
    {
        var client = app.CreateClient();
        var response = await client.GetAsync(new Uri(ApiDocs.SchemaPath, UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var text = await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken);
        var served = JsonNode.Parse(text)!;
        Assert.StartsWith("3.1", served["openapi"]!.GetValue<string>(), StringComparison.Ordinal);
        Assert.NotNull(served["paths"]!["/healthz"]);
        Assert.NotNull(served["paths"]!["/api/v1/ping"]);

        var pretty = served.ToJsonString(new JsonSerializerOptions { WriteIndented = true }) + "\n";
        var committed = Path.Combine(RepoRoot(), "openapi.json");
        if (Environment.GetEnvironmentVariable("OPENAPI_UPDATE") == "1")
        {
            await File.WriteAllTextAsync(committed, pretty, TestContext.Current.CancellationToken);
        }
        Assert.True(File.Exists(committed), "openapi.json is missing: run OPENAPI_UPDATE=1 dotnet test");
        Assert.Equal(pretty, (await File.ReadAllTextAsync(committed, TestContext.Current.CancellationToken)).ReplaceLineEndings("\n"));
    }

    [Fact]
    public async Task The_docs_page_is_served()
    {
        var response = await app.CreateClient().GetAsync(new Uri(ApiDocs.DocsPath, UriKind.Relative), TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Contains("text/html", response.Content.Headers.ContentType?.MediaType, StringComparison.Ordinal);
    }

    static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "Api.slnx")))
        {
            dir = dir.Parent;
        }
        return dir?.FullName ?? throw new InvalidOperationException("Api.slnx not found above the test output");
    }
}
