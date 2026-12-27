require "test_helper"

class ProblemDetailsTest < ActionDispatch::IntegrationTest
  class Thing
    include ActiveModel::Validations
    attr_accessor :name
    validates :name, presence: true
  end

  # A controller that fails in every way the handlers know.
  class FailingController < Api::V1::BaseController
    def show
      case params[:id]
      when "missing" then raise ActiveRecord::RecordNotFound, "Couldn't find Thing"
      when "bad" then params.require(:thing)
      when "invalid" then raise ActiveRecord::RecordInvalid, Thing.new.tap(&:validate)
      when "busy" then raise ActionController::TooManyRequests
      else raise "boom"
      end
    end
  end

  def problem_for(id)
    with_routing do |set|
      set.draw { get "test/problems/:id" => "problem_details_test/failing#show" }
      get "/test/problems/#{id}", headers: { "X-Request-Id" => "req-#{id}" }
      assert_equal "application/problem+json", response.media_type
      body = response.parsed_body
      assert_equal response.status, body["status"]
      assert_equal "/test/problems/#{id}", body["instance"]
      assert_equal "req-#{id}", body["request_id"]
      body
    end
  end

  test "not found" do
    assert_equal [ 404, "not_found", "Not Found" ], problem_for("missing").values_at("status", "code", "title")
  end

  test "a missing parameter" do
    assert_equal [ 400, "bad_request" ], problem_for("bad").values_at("status", "code")
  end

  test "invalid fields" do
    body = problem_for("invalid")
    assert_equal [ 422, "invalid" ], body.values_at("status", "code")
    assert_equal({ "name" => [ "can't be blank" ] }, body["errors"])
  end

  test "rate limited" do
    assert_equal [ 429, "rate_limited" ], problem_for("busy").values_at("status", "code")
  end

  test "an unexpected error hides its details" do
    body = problem_for("boom")
    assert_equal [ 500, "server_error" ], body.values_at("status", "code")
    assert_not_includes body["detail"], "boom"
  end
end
