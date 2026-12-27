class ApplicationController < ActionController::API
  private

  # The request id in lograge's request line (config/initializers/logging.rb).
  def append_info_to_payload(payload)
    super
    payload[:request_id] = request.request_id
  end
end
