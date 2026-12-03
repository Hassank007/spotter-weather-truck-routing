from django.urls import path, re_path

from routing.views import FrontendView, GeocodeView, HealthView, PlanTripView

urlpatterns = [
    path("api/plan/", PlanTripView.as_view(), name="plan"),
    path("api/geocode/", GeocodeView.as_view(), name="geocode"),
    path("api/health/", HealthView.as_view(), name="health"),
    # Everything else is the React app.
    re_path(r"^(?!api/|static/).*$", FrontendView.as_view(), name="frontend"),
]
