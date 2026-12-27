from django.urls import path

from apps.common.views import healthz, readyz

# Probes for load balancers, Docker and Kubernetes: /healthz (the process answers), /readyz (it can serve).
urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("readyz", readyz, name="readyz"),
]
