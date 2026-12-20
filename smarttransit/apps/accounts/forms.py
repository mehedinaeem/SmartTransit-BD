from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserChangeForm, UserCreationForm

from .models import User


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "username"}),
    )


class AccountCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("email", "name", "phone", "role")


class AccountChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = ("email", "name", "phone", "role", "is_active")


class PassengerRegistrationForm(UserCreationForm):
    name = forms.CharField(
        label="Full name",
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "Your full name"}),
    )
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "you@example.com"}),
    )
    phone = forms.CharField(
        label="Phone (optional)",
        max_length=32,
        required=False,
        widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "placeholder": "+880 1XXX-XXXXXX"}),
    )

    class Meta:
        model = User
        fields = ("name", "email", "phone")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.PASSENGER
        if commit:
            user.save()
        return user
