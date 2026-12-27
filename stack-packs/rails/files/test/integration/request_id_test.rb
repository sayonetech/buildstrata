require "test_helper"

# Rails' ActionDispatch::RequestId: X-Request-Id in and out, in the log tags and in problem details.
class RequestIdTest < ActionDispatch::IntegrationTest
  test "a valid incoming request id is kept" do
    get "/healthz", headers: { "X-Request-Id" => "edge-1234" }
    assert_equal "edge-1234", response.headers["X-Request-Id"]
  end

  test "a request without one gets a new id" do
    get "/healthz"
    assert_match(/\A[0-9a-f-]{36}\z/, response.headers["X-Request-Id"])
  end
end
