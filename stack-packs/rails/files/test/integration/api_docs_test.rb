require "test_helper"

class ApiDocsTest < ActionDispatch::IntegrationTest
  test "openapi.yaml is a valid OpenAPI 3.1 description" do
    description = OpenapiFirst.load(Rails.root.join("openapi.yaml").to_s)
    assert description.paths.any?
    assert_match(/\A3\.1\./, YAML.safe_load_file(Rails.root.join("openapi.yaml"))["openapi"])
  end

  test "the schema is served as written, and as JSON" do
    get "/api/v1/schema"
    assert_response :success
    assert_equal "application/yaml", response.media_type
    assert_equal Rails.root.join("openapi.yaml").read, response.body

    get "/api/v1/schema", params: { format: "json" }
    assert_response :success
    assert_match(/\A3\.1\./, response.parsed_body["openapi"])
  end

  test "the docs page loads the pinned Scalar with its hash" do
    get "/api/v1/docs"
    assert_response :success
    assert_includes response.body, 'data-url="/api/v1/schema?format=json"'
    assert_includes response.body, "@scalar/api-reference@1.89.0/"
    assert_includes response.body, 'integrity="sha384-'
  end

  test "schema and docs are off unless enabled" do
    enabled, ENV["API_DOCS_ENABLED"] = ENV["API_DOCS_ENABLED"], "false"
    [ "/api/v1/schema", "/api/v1/docs" ].each do |path|
      get path
      assert_response :not_found
      assert_equal "application/problem+json", response.media_type
    end
  ensure
    ENV["API_DOCS_ENABLED"] = enabled
  end
end
