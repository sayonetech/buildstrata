# frozen_string_literal: true

# In development Rails answers only localhost and IP addresses (a 403 "Blocked hosts" page for any other name). A web
# app's /api proxy sends the backend its own Host, as every web pack does: `backend` from a web app in this repo's
# Compose, from the web repo's Compose when the web app has its own repo. Production lists its hosts in
# config/environments/production.rb.
Rails.application.config.hosts << "backend" if Rails.env.development?
