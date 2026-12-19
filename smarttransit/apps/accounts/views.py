from django.contrib.auth.views import LoginView
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .forms import EmailAuthenticationForm
from .permissions import Capability, capability_required


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm


@never_cache
@require_safe
@capability_required(Capability.VIEW_OWN_PROFILE)
def profile(request):
    # Identity comes from the session only; never accept a target user ID.
    return render(request, "passenger/profile.html", {"profile_user": request.user})
