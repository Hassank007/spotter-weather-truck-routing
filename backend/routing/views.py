import logging

from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .planner import PlanError, TripRequest, plan_trip
from .serializers import TripRequestSerializer
from .services import geocode
from .services.http import UpstreamError

logger = logging.getLogger(__name__)


class PlanTripView(APIView):
    """POST a trip; returns 3 scored routes, checkpoints and the 0-48 h corridor heatmap."""

    throttle_scope = "plan"

    def post(self, request):
        serializer = TripRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        trip = TripRequest(
            origin=(d["origin"]["lat"], d["origin"]["lon"]),
            origin_label=d["origin"]["label"],
            destination=(d["destination"]["lat"], d["destination"]["lon"]),
            destination_label=d["destination"]["label"],
            departure_local=d["departure"],
            load_lb=d["load_lb"],
            interval_mi=int(d["interval_mi"]),
        )
        try:
            return Response(plan_trip(trip))
        except PlanError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except UpstreamError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


class GeocodeView(APIView):
    """GET ?q=... -> up to 6 matching places (autocomplete)."""

    throttle_scope = "geocode"

    def get(self, request):
        q = request.query_params.get("q", "").strip()
        if len(q) < 3:
            return Response({"results": []})
        try:
            return Response({"results": geocode.search(q)})
        except UpstreamError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


class HealthView(APIView):
    throttle_classes = []

    def get(self, request):
        return Response({"status": "ok"})


class FrontendView(TemplateView):
    """Serves the built React single-page app."""

    template_name = "index.html"
