require "test_helper"

# The rate limit through the real wiring: a controller that inherits Api::V1::BaseController, as every /api/v1
# controller does, counted in a memory store (the test environment's :null_store never limits).
class RateLimitTest < ActionDispatch::IntegrationTest
  class PingController < Api::V1::BaseController
    def show
      render json: { pong: true }
    end
  end

  test "the API is rate limited per client and the probes are not" do
    limit = ENV.fetch("RATE_LIMIT_PER_MINUTE", 300).to_i # what BaseController read
    memory = ActiveSupport::Cache::MemoryStore.new
    with_routing do |set|
      set.draw do
        get "test/ping" => "rate_limit_test/ping#show"
        get "healthz" => "health#show"
        get "readyz" => "health#ready"
      end
      replacing(Api::V1::BaseController.cache_store, :increment, memory.method(:increment)) do
        statuses = Array.new(limit) { get("/test/ping") && response.status }
        assert_equal [ 200 ], statuses.uniq
        get "/test/ping"
        assert_response :too_many_requests
        assert_equal "rate_limited", response.parsed_body["code"]
        3.times do # the probes are never limited
          get "/healthz"
          assert_response :success
          get "/readyz"
          assert_not_equal 429, response.status
        end
      end
    end
  end
end
