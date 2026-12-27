# Probes. /healthz says the process answers and checks nothing else, so a slow database never restarts the app.
# /readyz says it can serve: the database answers, the cache works and every migration is applied; 503 when one fails.
class HealthController < ApplicationController
  CHECKS = {
    "database" => :database,
    "cache" => :cache,
    "migrations" => :migrations
  }.freeze

  def show
    render json: { status: "ok" }
  end

  def ready
    checks = CHECKS.to_h { |name, check| [ name, run_check(name, check) ] }
    ready = checks.values.all?("ok")
    render json: { status: ready ? "ok" : "unavailable", checks: checks }, status: ready ? :ok : :service_unavailable
  end

  private

  def run_check(name, check)
    send(check)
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
