"""Infrastructure endpoints only; no transport domain behavior."""
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthResponseSerializer(serializers.Serializer):
    django = serializers.ChoiceField(choices=["ok"], read_only=True)


@method_decorator(never_cache, name="dispatch")
class HealthView(APIView):
    """Django liveness only; this does not probe external infrastructure."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]
    http_method_names = ["get", "head", "options"]

    @extend_schema(
        operation_id="health_read",
        responses={200: HealthResponseSerializer},
        tags=["Infrastructure"],
        auth=[],
    )
    def get(self, request):
        return Response({"django": "ok"})
