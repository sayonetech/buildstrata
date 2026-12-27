# API errors as RFC 9457 problem details (application/problem+json), with an error `code` and the `request_id`:
#
#   {"type": "about:blank", "title": "Not Found", "status": 404, "detail": "Couldn't find Booking with 'id'=9",
#    "instance": "/api/v1/bookings/9", "code": "not_found", "request_id": "..."}
#
# Raise, and a handler below answers. Document each `code` your API returns in docs/.
# https://www.rfc-editor.org/rfc/rfc9457
module ProblemDetails
  extend ActiveSupport::Concern

  CONTENT_TYPE = "application/problem+json".freeze

  included do
    # Handlers are tried from the last one up, so the catch-all comes first.
    rescue_from StandardError, with: :server_error
    rescue_from ActiveRecord::RecordNotFound do |error|
      render_problem(:not_found, error.message, "not_found")
    end
    rescue_from ActionController::ParameterMissing, ActionController::BadRequest do |error|
      render_problem(:bad_request, error.message, "bad_request")
    end
    rescue_from ActiveRecord::RecordInvalid do |error|
      render_problem(:unprocessable_content, "The request has invalid fields.", "invalid", errors: error.record.errors.to_hash)
    end
    rescue_from ActionController::TooManyRequests do
      render_problem(:too_many_requests, "Too many requests. Try again later.", "rate_limited")
    end
  end

  private

  def render_problem(status, detail, code, **extra)
    number = Rack::Utils.status_code(status)
    body = {
      type: "about:blank",
      title: Rack::Utils::HTTP_STATUS_CODES.fetch(number),
      status: number,
      detail: detail,
      instance: request.path,
      code: code,
      request_id: request.request_id,
      **extra
    }
    render json: body, status: number, content_type: CONTENT_TYPE
  end

  # An error no handler expected: logged with its trace, answered without one. In development it is raised, so the
  # error page shows the trace.
  def server_error(error)
    raise error if Rails.env.development?

    Rails.logger.error("unhandled error in #{request.path}: #{error.class}: #{error.message}")
    Rails.error.report(error, handled: true)
    render_problem(:internal_server_error, "The server could not complete the request.", "server_error")
  end
end
