from types import SimpleNamespace

from django.contrib.auth.views import LoginView
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.dashboard.access import display_user_info, frontend_view

from .forms import EmailAuthenticationForm
from .permissions import Capability


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm


@never_cache
@require_safe
@frontend_view(Capability.VIEW_OWN_PROFILE)
def profile(request):
    if request.user.is_authenticated:
        profile_user = request.user
        is_demo_data = False
    else:
        info = display_user_info(request)
        profile_user = SimpleNamespace(
            name=info["name"],
            email=info["email"],
            phone=info["phone"],
            get_role_display=lambda: "Passenger (Preview)",
            created_at=timezone.now(),
        )
        is_demo_data = True
    return render(
        request,
        "passenger/profile.html",
        {"profile_user": profile_user, "is_demo_data": is_demo_data},
    )
