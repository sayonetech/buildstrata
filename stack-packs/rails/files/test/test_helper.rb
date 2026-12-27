# Adapted from the Rails application template, Copyright (c) David Heinemeier Hansson (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
ENV["RAILS_ENV"] ||= "test"

# Coverage (`make coverage` and CI set COVERAGE): started before the app loads, with the settings in .simplecov.
if ENV["COVERAGE"]
  require "simplecov"
  SimpleCov.start
end

# The tests never use the development database. DATABASE_URL (Compose sets it) names the development one, so the
# tests take the database of the same name plus "_test" on that server; TEST_DATABASE_URL picks another outright.
# Without either, config/database.yml says which database the tests use. The first run creates it.
if ENV["TEST_DATABASE_URL"].present?
  ENV["DATABASE_URL"] = ENV["TEST_DATABASE_URL"]
elsif ENV["DATABASE_URL"].present?
  require "uri"
  url = URI.parse(ENV["DATABASE_URL"])
  if url.path.length > 1 && !url.path.end_with?("_test")
    url.path += "_test"
    ENV["DATABASE_URL"] = url.to_s
  end
end
require_relative "../config/environment"

begin
  ActiveRecord::Base.connection_pool.with_connection(&:verify!)
rescue ActiveRecord::NoDatabaseError
  ActiveRecord::Tasks::DatabaseTasks.create(ActiveRecord::Base.connection_db_config)
rescue ActiveRecord::ConnectionNotEstablished => e
  abort <<~MESSAGE
    The tests need PostgreSQL, and none answered (#{e.message.lines.first&.strip}).
    Start the Compose database with `make services` (it listens on localhost:5432), or set TEST_DATABASE_URL to
    a database the tests may wipe.
  MESSAGE
end
require "rails/test_help"
require "openapi_first"

# Contract tests: every request an integration test makes, and its response, is checked against openapi.yaml, and
# the run reports which operations and responses no test reached (coverage/openapi_coverage.html). CI fails below 100%.
OpenapiFirst::Test.setup do |test|
  test.register(Rails.root.join("openapi.yaml").to_s)
  test.report_coverage = ENV["CI"].present? ? true : :warn
  # Not part of the API description: the description itself, its docs page, and routes a test draws for itself.
  test.ignore_request_error do |request|
    request.unknown? && request.path.match?(%r{\A/(api/v1/(schema|docs)|test/)})
  end
end
OpenapiFirst::Test.observe(Rails.application)

module ActiveSupport
  class TestCase
    # Run tests in parallel with specified workers
    parallelize(workers: :number_of_processors)

    # Setup all fixtures in test/fixtures/*.yml for all tests in alphabetical order.
    fixtures :all

    # Add more helper methods to be used by all tests here...

    # Replaces `object.name` while the block runs (Minitest 6 has no `stub`). A callable `value` is called with the
    # method's arguments; anything else is returned as it is.
    def replacing(object, name, value)
      own = object.singleton_class.instance_methods(false).include?(name)
      original = object.singleton_class.instance_method(name) if own
      object.define_singleton_method(name) { |*args, **options, &block| value.respond_to?(:call) ? value.call(*args, **options, &block) : value }
      yield
    ensure
      object.singleton_class.remove_method(name) if object.singleton_class.method_defined?(name, false)
      object.define_singleton_method(name, original) if own
    end
  end
end
