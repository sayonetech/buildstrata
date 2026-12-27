# The probes stay plain HTTP and out of the request log in production: a load balancer or Docker's HEALTHCHECK calls
# them inside the network, where config.force_ssl would answer with a redirect to HTTPS.
Rails.application.configure do
  config.ssl_options = { redirect: { exclude: ->(request) { request.path.in?(%w[/healthz /readyz]) } } }
  config.silence_healthcheck_path = "/healthz"
end
