# The parent of every /api/v1 controller: problem+json errors (ProblemDetails) and a rate limit per client address.
module Api
  module V1
    class BaseController < ApplicationController
      include ProblemDetails

      # Counted in Rails.cache, so per process unless the cache is shared (Redis). The test environment's null
      # store never limits. RATE_LIMIT_PER_MINUTE changes it.
      rate_limit to: ENV.fetch("RATE_LIMIT_PER_MINUTE", 300).to_i, within: 1.minute
    end
  end
end
