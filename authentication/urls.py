"""URL configurations for authentication"""

from django.urls import path, re_path
from mitol.apigateway.views import ApiGatewayLogoutView

from authentication.views import (
    AccountActionCompleteView,
    AccountActionStartView,
    CustomLoginView,
)

urlpatterns = [
    re_path(r"^logout/?$", ApiGatewayLogoutView.as_view(), name="logout"),
    re_path(r"^login/?$", CustomLoginView.as_view(), name="login"),
    path(
        "account/action/start/<slug:action>/",
        AccountActionStartView.as_view(),
        name="account-action-start",
    ),
    path(
        "account/action/complete",
        AccountActionCompleteView.as_view(),
        name="account-action-complete",
    ),
]
