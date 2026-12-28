using System.Data.Common;

namespace Api.Infrastructure;

public enum DatabaseKind
{
    Sqlite,
    Postgres,
    MySql,
    SqlServer,
}

/// <summary>
/// DATABASE_URL (and REDIS_URL) in URL form, turned into the connection strings the .NET drivers read. Each gets time
/// limits, so a database that hangs fails a request instead of holding it: 5 seconds to connect, 30 per command.
/// </summary>
public static class DatabaseUrl
{
    public const int ConnectTimeoutSeconds = 5;
    public const int CommandTimeoutSeconds = 30;

    public static (DatabaseKind Kind, string Connection) Parse(string url)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(url);
        var scheme = url.Split("://", 2)[0].ToUpperInvariant();
        return scheme switch
        {
            "POSTGRES" or "POSTGRESQL" => (DatabaseKind.Postgres, FromUri(url, 5432, "Host", "Username", PostgresTls, PostgresTimeouts)),
            "MYSQL" => (DatabaseKind.MySql, FromUri(url, 3306, "Server", "User ID", MySqlTls, MySqlTimeouts)),
            "SQLSERVER" => (DatabaseKind.SqlServer, SqlServer(url)),
            "SQLITE" => (DatabaseKind.Sqlite, $"Data Source={url.Split("://", 2)[1]}"),
            _ => (Guess(url), url),
        };
    }

    /// <summary>The TLS options a URL's query may carry (sslmode, sslrootcert), as each driver names them.</summary>
    sealed record Tls(string ModeKey, IReadOnlyDictionary<string, string> Modes, string RootKey);

    static readonly Tls PostgresTls = new("SSL Mode", new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
    {
        ["disable"] = "Disable",
        ["allow"] = "Allow",
        ["prefer"] = "Prefer",
        ["require"] = "Require",
        ["verify-ca"] = "VerifyCA",
        ["verify-full"] = "VerifyFull",
    }, "Root Certificate");

    static readonly Tls MySqlTls = new("SslMode", new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
    {
        ["disable"] = "None",
        ["disabled"] = "None",
        ["prefer"] = "Preferred",
        ["preferred"] = "Preferred",
        ["require"] = "Required",
        ["required"] = "Required",
        ["verify-ca"] = "VerifyCA",
        ["verify_ca"] = "VerifyCA",
        ["verify-full"] = "VerifyFull",
        ["verify_identity"] = "VerifyFull",
    }, "SslCa");

    /// <summary>The connect and command time limits, as each driver names them.</summary>
    sealed record Timeouts(string ConnectKey, string CommandKey);

    static readonly Timeouts PostgresTimeouts = new("Timeout", "Command Timeout");
    static readonly Timeouts MySqlTimeouts = new("Connection Timeout", "Default Command Timeout");
    static readonly Timeouts SqlServerTimeouts = new("Connect Timeout", "Command Timeout");

    static void AddTimeouts(DbConnectionStringBuilder b, Timeouts names)
    {
        b[names.ConnectKey] = ConnectTimeoutSeconds;
        b[names.CommandKey] = CommandTimeoutSeconds;
    }

    static string FromUri(string url, int defaultPort, string hostKey, string userKey, Tls tls, Timeouts timeouts)
    {
        var uri = new Uri(url);
        var b = new DbConnectionStringBuilder
        {
            [hostKey] = uri.Host,
            ["Port"] = uri.IsDefaultPort || uri.Port < 0 ? defaultPort : uri.Port,
            ["Database"] = Uri.UnescapeDataString(uri.AbsolutePath.TrimStart('/')),
        };
        AddTimeouts(b, timeouts);
        var info = uri.UserInfo.Split(':', 2);
        if (info[0].Length > 0)
        {
            b[userKey] = Uri.UnescapeDataString(info[0]);
        }
        if (info.Length == 2)
        {
            b["Password"] = Uri.UnescapeDataString(info[1]);
        }
        // A TLS option is never dropped (that would silently downgrade the connection); anything else is refused.
        foreach (var pair in uri.Query.TrimStart('?').Split('&', StringSplitOptions.RemoveEmptyEntries))
        {
            var kv = pair.Split('=', 2);
            var key = Uri.UnescapeDataString(kv[0]).ToUpperInvariant();
            var value = kv.Length == 2 ? Uri.UnescapeDataString(kv[1]) : string.Empty;
            if (key == "SSLMODE" && tls.Modes.TryGetValue(value, out var mode))
            {
                b[tls.ModeKey] = mode;
            }
            else if (key == "SSLROOTCERT" && value.Length > 0)
            {
                b[tls.RootKey] = value;
            }
            else
            {
                throw new ArgumentException(
                    $"DATABASE_URL has an option this app does not read: {kv[0]}={value}. Use sslmode "
                    + $"({string.Join(", ", tls.Modes.Keys)}) or sslrootcert, or give an ADO.NET connection string.",
                    nameof(url));
            }
        }
        return b.ConnectionString;
    }

    /// <summary>
    /// sqlserver://host:1433;database=name;user=sa;password=... (the URL form of data/env-vars). The server's
    /// certificate is checked, except on this machine (localhost, 127.0.0.1, ::1: the dev container's self-signed
    /// one) or when the URL says trustServerCertificate=true itself.
    /// </summary>
    static string SqlServer(string url)
    {
        var parts = url.Split("://", 2)[1].Split(';', StringSplitOptions.RemoveEmptyEntries);
        var server = parts[0];
        var host = server.StartsWith('[') ? server[1..server.IndexOf(']', StringComparison.Ordinal)] : server.Split(':')[0];
        var b = new DbConnectionStringBuilder { ["Server"] = server.Replace(':', ',') };
        AddTimeouts(b, SqlServerTimeouts); // the URL may set its own
        if (host is "localhost" or "127.0.0.1" or "::1")
        {
            b["TrustServerCertificate"] = true;
        }
        foreach (var part in parts.Skip(1))
        {
            var kv = part.Split('=', 2);
            var key = kv[0].Trim().ToUpperInvariant() switch
            {
                "USER" or "USERNAME" => "User ID",
                var other => other,
            };
            b[key] = kv.Length == 2 ? kv[1] : string.Empty;
        }
        return b.ConnectionString;
    }

    static DatabaseKind Guess(string connection) =>
        connection.Contains("Data Source=", StringComparison.OrdinalIgnoreCase) && connection.Contains(".db", StringComparison.OrdinalIgnoreCase)
            ? DatabaseKind.Sqlite
            : connection.Contains("Host=", StringComparison.OrdinalIgnoreCase) ? DatabaseKind.Postgres : DatabaseKind.SqlServer;

    /// <summary>redis://[:password@]host:6379/0 as StackExchange.Redis options (host:port,defaultDatabase=0,...).</summary>
    public static string Redis(string url)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(url);
        if (!url.Contains("://", StringComparison.Ordinal))
        {
            return url;
        }
        var uri = new Uri(url);
        var options = new List<string> { $"{uri.Host}:{(uri.Port > 0 ? uri.Port : 6379)}", "abortConnect=false" };
        var db = uri.AbsolutePath.Trim('/');
        if (db.Length > 0)
        {
            options.Add($"defaultDatabase={db}");
        }
        var info = uri.UserInfo.Split(':', 2);
        if (info.Length == 2 && info[1].Length > 0)
        {
            options.Add($"password={Uri.UnescapeDataString(info[1])}");
        }
        if (info[0].Length > 0)
        {
            options.Add($"user={Uri.UnescapeDataString(info[0])}");
        }
        if (uri.Scheme == "rediss")
        {
            options.Add("ssl=true");
        }
        return string.Join(',', options);
    }
}
