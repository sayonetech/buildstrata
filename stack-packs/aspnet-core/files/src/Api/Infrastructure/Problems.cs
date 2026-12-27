using System.Net;
using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;

namespace Api.Infrastructure;

/// <summary>
/// An HTTP error with its own `code`: `throw new ApiException(409, "The slot is taken.", "slot_taken")`. List each
/// code your API returns in docs/.
/// </summary>
public sealed class ApiException(int status, string detail, string code) : Exception(detail)
{
    public int Status { get; } = status;
    public string Code { get; } = code;
}

/// <summary>
/// Every error is an RFC 9457 problem (application/problem+json) with `code` (the status phrase in snake case unless
/// an ApiException names one) and `request_id`:
/// {"type": "...", "title": "Not Found", "status": 404, "instance": "/api/v1/x", "code": "not_found", "request_id": "..."}
/// https://www.rfc-editor.org/rfc/rfc9457
/// </summary>
public static class Problems
{
    public static IServiceCollection AddProblems(this IServiceCollection services)
    {
        services.AddProblemDetails(o => o.CustomizeProblemDetails = ctx =>
        {
            var problem = ctx.ProblemDetails;
            problem.Instance ??= ctx.HttpContext.Request.Path;
            problem.Extensions.Remove("traceId");
            problem.Extensions["request_id"] = ctx.HttpContext.TraceIdentifier;
            if (!problem.Extensions.ContainsKey("code"))
            {
                problem.Extensions["code"] = Code(problem.Status ?? ctx.HttpContext.Response.StatusCode);
            }
        });
        services.AddExceptionHandler<ApiExceptionHandler>();
        return services;
    }

    public static string Code(int status)
    {
        var name = Enum.IsDefined(typeof(HttpStatusCode), status) ? ((HttpStatusCode)status).ToString() : "error";
        var chars = new List<char>();
        foreach (var c in name)
        {
            if (char.IsUpper(c) && chars.Count > 0)
            {
                chars.Add('_');
            }
            chars.Add(char.ToLowerInvariant(c));
        }
        return new string([.. chars]);
    }
}

/// <summary>Writes an ApiException as its problem; anything else as a 500 without its message.</summary>
public sealed partial class ApiExceptionHandler(IProblemDetailsService problems, ILogger<ApiExceptionHandler> logger) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(httpContext);
        var problem = new ProblemDetails();
        if (exception is ApiException api)
        {
            problem.Status = api.Status;
            problem.Detail = api.Message;
            problem.Extensions["code"] = api.Code;
        }
        else if (exception is BadHttpRequestException bad)
        {
            problem.Status = bad.StatusCode;
            problem.Detail = "The request could not be read.";
        }
        else
        {
            LogUnhandled(logger, exception);
            problem.Status = StatusCodes.Status500InternalServerError;
            problem.Detail = "Something went wrong on our side.";
        }
        httpContext.Response.StatusCode = problem.Status.Value;
        return await problems.TryWriteAsync(new ProblemDetailsContext { HttpContext = httpContext, ProblemDetails = problem, Exception = exception });
    }

    [LoggerMessage(Level = LogLevel.Error, Message = "Unhandled error")]
    static partial void LogUnhandled(ILogger logger, Exception exception);
}
