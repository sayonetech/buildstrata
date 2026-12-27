# Adapted from the Rails application template, Copyright (c) David Heinemeier Hansson (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
# Puma, the app server: `bin/dev` in development, the Docker image in production. https://puma.io/puma/Puma/DSL.html
#
# Threads per process (RAILS_MAX_THREADS, also the database pool size in config/database.yml). WEB_CONCURRENCY sets the
# number of processes; one is the default.
threads_count = ENV.fetch("RAILS_MAX_THREADS", 3)
threads threads_count, threads_count

# The port, from PORT (the development .env is read before this file).
port ENV.fetch("PORT", 8000)

# Allow puma to be restarted by `bin/rails restart` command.
plugin :tmp_restart

# The PID file only when asked for. Development defaults to tmp/pids/server.pid (Rails, not Puma).
pidfile ENV["PIDFILE"] if ENV["PIDFILE"]
