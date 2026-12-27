# The API description and its reference page, on only when API_DOCS_ENABLED is true (the default in development and
# tests, not in production):
#   GET /api/v1/schema  openapi.yaml as written (?format=json for JSON)
#   GET /api/v1/docs    Scalar's API reference over it
# openapi.yaml is written by hand (spec-first); the contract tests check the app against it (test/test_helper.rb).
module Api
  module V1
    class DocsController < BaseController
      SCHEMA = Rails.root.join("openapi.yaml")
      # Scalar's API reference (MIT), pinned. integrity is the file's SHA-384: the browser refuses a changed file.
      # To update: change the version, then take the new hash from
      # https://data.jsdelivr.com/v1/packages/npm/@scalar/api-reference@<version>?structure=flat (as sha256-...), or run
      # curl -sL <url> | openssl dgst -sha384 -binary | openssl base64 -A
      PAGE = <<~HTML.freeze
        <!doctype html>
        <html lang="en">
          <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>API reference</title>
          </head>
          <body>
            <script id="api-reference" data-url="/api/v1/schema?format=json"></script>
            <script
              src="https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.89.0/dist/browser/standalone.js"
              integrity="sha384-xe2T/vWpnA8/GyHv6E94/qAF/Ajwj9UzVI2Q5fRon0voFzu5RRIIc+3+XDsFp5zB"
              crossorigin="anonymous"></script>
          </body>
        </html>
      HTML

      before_action :require_docs_enabled

      def schema
        if params[:format] == "json"
          render json: YAML.safe_load_file(SCHEMA)
        else
          send_file SCHEMA, type: "application/yaml", disposition: "inline"
        end
      end

      def show
        # a constant: no user input reaches it
        render html: PAGE.html_safe # nosemgrep: ruby.rails.security.audit.xss.avoid-html-safe.avoid-html-safe
      end

      private

      def require_docs_enabled
        enabled = ENV.fetch("API_DOCS_ENABLED") { Rails.env.local?.to_s } == "true"
        render_problem(:not_found, "Not found.", "not_found") unless enabled
      end
    end
  end
end
