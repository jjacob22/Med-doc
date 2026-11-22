from django.contrib.auth import login, authenticate
from django.contrib.auth.forms import UserCreationForm
from django import forms
from .models import User, Patient, Provider

class SignupForm(UserCreationForm):
    ROLE_CHOICES = [("patient", "Patient"), ("provider", "Healthcare provider")]
    role = forms.ChoiceField(choices=ROLE_CHOICES, widget=forms.RadioSelect,
                             initial="patient")

    # patient only fields
    healthcareNumber = forms.CharField(max_length=9)
    dob = forms.DateField()
    address = forms.CharField(max_length=255)

    # provider only fields
    type = forms.CharField(max_length=99)
    licenceNo = forms.CharField(max_length=50)

    class Meta:
        model = User         
        fields = ["email", "first_name", "middleInitial", "last_name", "phoneNumber"]

    def save(self, commit=True):
        pass

