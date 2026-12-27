namespace Api.Endpoints;

/// <summary>
/// The API, every route under /api/v1 (no trailing slash). One static class per resource with a Map method, called
/// from MapV1; each endpoint names its result types so the OpenAPI document describes them.
/// </summary>
public static class V1
{
    public static RouteGroupBuilder MapV1(this RouteGroupBuilder api)
    {
        ArgumentNullException.ThrowIfNull(api);
        api.WithTags("v1");
        api.MapGet("/ping", () => TypedResults.Ok(new Pong("pong")))
            .WithName("ping")
            .WithSummary("Answers pong: the API is reachable.");
        return api;
    }
}

/// <summary>The answer of GET /api/v1/ping.</summary>
public sealed record Pong(string Message);
