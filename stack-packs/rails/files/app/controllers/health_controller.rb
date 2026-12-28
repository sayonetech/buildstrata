# Probes. /healthz says the process answers and checks nothing else, so a slow database never restarts the app.
# /readyz says it can serve: the database answers, the cache works and every migration is applied; 503 when one fails.
# A check still running after CHECK_TIMEOUT seconds (for all the checks together) is reported as "timeout", so a
# database that hangs gives 503 in that time instead of no answer.
class HealthController < ApplicationController
  CHECKS = {
    "database" => :database,
    "cache" => :cache,
    "migrations" => :migrations
  }.freeze
  CHECK_TIMEOUT = 3

  # The checks run side by side on threads of their own. A check still running from an earlier call (a database that
  # hangs) is waited on again, not started again: a probe every few seconds never piles up threads.
  RUNNING = {} # rubocop:disable Style/MutableConstant
  LOCK = Mutex.new

  def self.check_timeout = CHECK_TIMEOUT

  def show
    render json: { status: "ok" }
  end

  def ready
    threads = CHECKS.to_h { |name, check| [ name, start(name, check) ] }
    deadline = Process.clock_gettime(Process::CLOCK_MONOTONIC) + self.class.check_timeout
    # Lets code load in other threads while this one waits (development reloads code).
    checks = ActiveSupport::Dependencies.interlock.permit_concurrent_loads do
      threads.to_h { |name, thread| [ name, outcome(name, thread, deadline) ] }
    end
    ready = checks.values.all?("ok")
    render json: { status: ready ? "ok" : "unavailable", checks: checks }, status: ready ? :ok : :service_unavailable
  end

  private

  def start(name, check)
    LOCK.synchronize do
      running = RUNNING[name]
      return running if running&.alive?

      RUNNING[name] = Thread.new do
        Thread.current.report_on_exception = false # outcome reports it
        Rails.application.executor.wrap { send(check) }
      end
    end
  end

  def outcome(name, thread, deadline)
    left = deadline - Process.clock_gettime(Process::CLOCK_MONOTONIC)
    return thread.value if thread.join([ left, 0 ].max)

    Rails.logger.warn("readiness check #{name} took over #{self.class.check_timeout}s")
    "timeout"
  rescue StandardError => e # a probe reports every failure, whatever it is
    Rails.logger.warn("readiness check #{name} failed: #{e.class}: #{e.message}")
    "error"
  end

  def database
    ActiveRecord::Base.connection_pool.with_connection { |connection| connection.select_value("SELECT 1") }
    "ok"
  end

  # Only a store that keeps values: the test environment's :null_store has nothing to check.
  def cache
    return "ok" if Rails.cache.is_a?(ActiveSupport::Cache::NullStore)

    Rails.cache.write("readyz", "1", expires_in: 5.seconds)
    Rails.cache.read("readyz") == "1" ? "ok" : "no value read back"
  end

  def migrations
    pending = ActiveRecord::Base.connection_pool.migration_context.open.pending_migrations.size
    pending.zero? ? "ok" : "#{pending} pending"
  end
end
