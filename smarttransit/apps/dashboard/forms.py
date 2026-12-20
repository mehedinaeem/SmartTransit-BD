from django import forms


class DestinationSearchForm(forms.Form):
    q = forms.CharField(
        label="Where do you want to go?", max_length=100, required=False, strip=True,
        error_messages={"max_length": "Use 100 characters or fewer for your search."},
        widget=forms.TextInput(attrs={
            "type": "search", "id": "destination-search", "class": "destination-input",
            "placeholder": "Where do you want to go?", "autocomplete": "off",
            "aria-controls": "nearby-bus-results",
        }),
    )
