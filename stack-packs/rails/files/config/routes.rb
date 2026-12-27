# Routes. No trailing slashes: /healthz, /readyz, /api/v1/...
# https://guides.rubyonrails.org/routing.html
Rails.application.routes.draw do
  # Probes for load balancers, Docker and Kubernetes: /healthz (the process answers), /readyz (it can serve).
  get "healthz" => "health#show"
  get "readyz" => "health#ready"

  # Version 1 of the API, described in openapi.yaml. Add each resource here: resources :bookings
  namespace :api do
    namespace :v1 do
      get "schema" => "docs#schema"
      get "docs" => "docs#show"
    end
  end
end
