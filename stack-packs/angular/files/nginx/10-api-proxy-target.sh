#!/bin/sh
# Run by the nginx image before it starts (/docker-entrypoint.d): stops the container with a plain message when the
# backend's address is missing, instead of nginx's "unknown api_proxy_target variable" (#106).
if [ -z "${API_PROXY_TARGET:-}" ]; then
  echo "API_PROXY_TARGET is not set: set it to the backend's origin, such as http://backend:8000 or https://api.example.com" >&2
  exit 1
fi
