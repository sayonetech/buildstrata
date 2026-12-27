using Microsoft.OpenApi;
using Scalar.AspNetCore;

namespace Api.Infrastructure;

/// <summary>
/// The OpenAPI 3.1 document, built from the endpoints (Microsoft.AspNetCore.OpenApi), at /api/v1/schema, and the
/// Scalar reference page at /api/v1/docs. Both are on outside production, and in production only with
/// API_DOCS_ENABLED=true. openapi.json in the repo is a copy the tests keep equal to it.
/// </summary>
public static class ApiDocs
{
    public const string SchemaPath = "/api/v1/schema";
    public const string DocsPath = "/api/v1/docs";

    public static IServiceCollection AddApiDocs(this IServiceCollection services) =>
        services.AddOpenApi(o =>
        {
            o.OpenApiVersion = OpenApiSpecVersion.OpenApi3_1;
            o.AddDocumentTransformer((document, _, _) =>
            {
                document.Info = new OpenApiInfo { Title = "API", Version = "v1" };
                document.Servers = [];  // the same document on every machine
                return Task.CompletedTask;
            });
        });

    public static void MapApiDocs(this WebApplication app, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(app);
        var enabled = !app.Environment.IsProduction()
            || string.Equals(configuration["API_DOCS_ENABLED"], "true", StringComparison.OrdinalIgnoreCase);
        if (!enabled)
        {
            return;
        }
        app.MapOpenApi(SchemaPath).DisableRateLimiting();
        app.MapScalarApiReference(DocsPath, o => o.WithTitle("API").WithOpenApiRoutePattern(SchemaPath)).DisableRateLimiting();
    }
}
