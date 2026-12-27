# Cross-origin requests (CORS) from the web apps listed in CORS_ORIGINS, comma-separated
# (http://localhost:5173,https://app.example.com). Unset: no other origin may call the API from a browser.
# https://github.com/cyu/rack-cors
Rails.application.config.middleware.insert_before 0, Rack::Cors do
  allow do
    # Read per request, so the development .env (config/initializers/dotenv.rb) applies however the files sort.
    origins { |source, _env| ENV.fetch("CORS_ORIGINS", "").split(",").map(&:strip).include?(source) }
    resource "/api/*",
      headers: :any,
      expose: [ "X-Request-Id" ],
      methods: [ :get, :post, :put, :patch, :delete, :options, :head ]
  end
end
