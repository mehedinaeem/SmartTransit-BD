from django import forms
from .models import Booking


class BookingSelectionForm(forms.Form):
    trip_id = forms.IntegerField(min_value=1)
    seat_id = forms.IntegerField(min_value=1)


class PassengerInformationForm(forms.Form):
    passenger_name = forms.CharField(label='Name', max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'name'}))
    phone = forms.RegexField(r'^\+?[0-9][0-9 ()-]{5,30}[0-9]$', max_length=32,
        widget=forms.TextInput(attrs={'class': 'form-control', 'type': 'tel', 'autocomplete': 'tel'}))
    email = forms.EmailField(label='Email (optional)', required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}))


class PrototypePaymentForm(forms.Form):
    payment_method = forms.ChoiceField(label='Payment method', choices=Booking.PaymentMethod.choices,
        widget=forms.RadioSelect)
