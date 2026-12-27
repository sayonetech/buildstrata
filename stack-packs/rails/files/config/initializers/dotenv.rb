# Development only: the app folder's .env (copied from .env.example), read into the environment. A variable already
# set wins. Tests never read it (they use config/database.yml's test database), and servers get their environment
# from the platform. Each line is NAME=value; blank lines and lines starting with # are skipped.
#
# The other initializers that read the environment run after this one (they sort after it, or read it per request);
# config/puma.rb and config/database.yml are read later still.
if Rails.env.development?
  env_file = Rails.root.join(".env")
  if env_file.exist?
    env_file.each_line do |line|
      name, separator, value = line.strip.partition("=")
      next if separator.empty? || name.start_with?("#") || !name.match?(/\A[A-Za-z_][A-Za-z0-9_]*\z/)

      value = value.strip
      value = value[1..-2] if value.length >= 2 && value[0] == value[-1] && %w[" '].include?(value[0])
      ENV[name] ||= value
    end
  end
end
