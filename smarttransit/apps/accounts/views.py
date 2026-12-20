from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from .forms import EmailAuthenticationForm, PassengerRegistrationForm
from .permissions import Capability, capability_required


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm


@never_cache
@require_http_methods(["GET", "POST"])
def register(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if next_url and not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = ""

    if request.user.is_authenticated:
        return redirect(next_url or reverse("dashboard:passenger-home"))

    form = PassengerRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect(next_url or reverse("dashboard:passenger-home"))

    return render(request, "accounts/register.html", {"form": form, "next": next_url})


@never_cache
@require_safe
@capability_required(Capability.VIEW_OWN_PROFILE)
def profile(request):
    # Identity comes from the session only; never accept a target user ID.
    return render(request, "passenger/profile.html", {"profile_user": request.user, "is_demo_data": False})
