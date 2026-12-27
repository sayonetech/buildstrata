namespace Api.Infrastructure;

/// <summary>
/// Settings come from the environment (and appsettings*.json). In development `.env` is read too; a variable set in
/// the environment wins over it. Tests read no `.env`: they run in the Testing environment.
/// </summary>
public static class DotEnv
{
    public static void AddDotEnv(this WebApplicationBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);
        if (!builder.Environment.IsDevelopment())
        {
            return;
        }
        var path = Path.Combine(builder.Environment.ContentRootPath, ".env");
        if (!File.Exists(path))
        {
            path = Path.Combine(Directory.GetCurrentDirectory(), ".env");
        }
        if (File.Exists(path))
        {
            builder.Configuration.AddInMemoryCollection(Parse(File.ReadAllLines(path)));
        }
    }

    /// <summary>`NAME=value` lines; blank lines, comments and names already in the environment are left out.</summary>
    public static Dictionary<string, string?> Parse(IEnumerable<string> lines)
    {
        ArgumentNullException.ThrowIfNull(lines);
        var values = new Dictionary<string, string?>(StringComparer.OrdinalIgnoreCase);
        foreach (var raw in lines)
        {
            var line = raw.Trim();
            if (line.Length == 0 || line.StartsWith('#'))
            {
                continue;
            }
            var eq = line.IndexOf('=', StringComparison.Ordinal);
            if (eq <= 0)
            {
                continue;
            }
            var name = line[..eq].Trim();
            var value = line[(eq + 1)..].Trim().Trim('"', '\'');
            if (Environment.GetEnvironmentVariable(name) is null)
            {
                values[name] = value;
            }
        }
        return values;
    }
}
