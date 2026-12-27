"""Views that fail on purpose, for test_problem_details.py."""

from django.urls import path
from rest_framework import serializers
from rest_framework.exceptions import NotFound, Throttled
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class Thing(serializers.Serializer[dict[str, object]]):
    name = serializers.CharField()


class Failing(APIView):
    permission_classes = (AllowAny,)

    def get(self, request: Request, kind: str) -> Response:
        if kind == "missing":
            raise NotFound("No such thing.")
        if kind == "throttled":
            raise Throttled(wait=30)
        if kind == "invalid":
            Thing(data={}).is_valid(raise_exception=True)
        raise RuntimeError("boom")


class Private(APIView):
    def get(self, request: Request) -> Response:
        return Response({})


urlpatterns = [
    path("fail/<str:kind>", Failing.as_view()),
    path("private", Private.as_view()),
]
