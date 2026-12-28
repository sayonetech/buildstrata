#!/bin/sh
# Run by the nginx image before it starts (/docker-entrypoint.d): stops the container with a plain message when the
# backend's address is missing, instead of nginx's "unknown api_proxy_target variable" (#106).
if [ -z "${API_PROXY_TARGET:-}" ]; then
  echo "API_PROXY_TARGET is not set: set it to the backend's origin, such as http://backend:8000 or https://api.example.com" >&2
  exit 1
fi
# proxy_pass with a variable sends the request URI as it is only when the value has no path: refuse a path or a
# trailing slash rather than forward /api/... to the wrong place.
origin=yes
case $API_PROXY_TARGET in
  http://?* | https://?*) ;;
  *) origin=no ;;
esac
case $API_PROXY_TARGET in
  *://*[/?#]*) origin=no ;;
esac
if [ "$origin" = yes ]; then
  exit 0
fi
echo "API_PROXY_TARGET must be an origin with no path, query or trailing slash, such as http://backend:8000 (got: $API_PROXY_TARGET)" >&2
exit 1
