# Logs. LOG_LEVEL sets the level (debug, info, warn, error). With LOG_FORMAT=json every line is one JSON object with
# the request id, and each request is one line (lograge): {"time":...,"level":"INFO","request_id":...,"method":"GET",
# "path":"/healthz","status":200,"duration":1.2}. Personal fields are masked before they reach the log
# (config/initializers/filter_parameter_logging.rb): log ids, not names or emails.
Rails.logger.level = ENV["LOG_LEVEL"].downcase.to_sym if ENV["LOG_LEVEL"].present?

if ENV["LOG_FORMAT"] == "json"
  # One JSON object per line. A Hash message (lograge's request line) is merged in; anything else is `message`.
  class JsonLogFormatter < Logger::Formatter
    include ActiveSupport::TaggedLogging::Formatter

    def call(severity, time, _progname, message)
      line = { time: time.utc.iso8601(3), level: severity }
      line[:request_id] = current_tags.first if current_tags.any?
      line.merge!(message.is_a?(Hash) ? message : { message: message.is_a?(String) ? message : message.inspect })
      "#{line.to_json}\n"
    end
  end

  Rails.application.configure do
    config.colorize_logging = false # no terminal colour codes inside JSON strings
    config.log_tags = [ :request_id ]
    config.lograge.enabled = true
    config.lograge.formatter = Lograge::Formatters::Raw.new
    config.lograge.custom_options = ->(event) { { request_id: event.payload[:request_id] } }
  end
  ActiveSupport::LogSubscriber.colorize_logging = false
  Rails.logger.formatter = JsonLogFormatter.new
end
