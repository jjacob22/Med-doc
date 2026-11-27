"""
Custom User Creation Form to handle Signups with the model schemas
django db transactions for atomic updates to the database
    - ensures User/Patient or User/Provider have the user profile data
"""
from django.contrib.auth.forms import UserCreationForm
from django import forms
from django.db import transaction
from .models import User, Patient, Provider, Allergy, Insurance, EmergencyContact, ProviderSpecialty
from entries.models import Consent, ClinicalNote, Diagnosis, MedicationHistory, MedicalHistoryEntry, WritesTo, LabResult, Imaging, TextResult


class SignupForm(UserCreationForm):
    """Custom sign up form with role specific fields"""
    ROLE_CHOICES = [("patient", "Patient"), ("provider", "Healthcare provider")]
    role = forms.ChoiceField(choices=ROLE_CHOICES, widget=forms.RadioSelect,
                             initial="patient")

    # Patient-Only fields
    healthcareNumber = forms.CharField(max_length=9, required=False)
    dob = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    address = forms.CharField(max_length=255, required=False)

    # Provider-Only fields
    type = forms.CharField(max_length=99, required=False)
    licenceNo = forms.CharField(max_length=50, required=False)

    class Meta(UserCreationForm.Meta):
        """User superclass fields"""
        model = User
        fields = ["email", "first_name", "middleInitial", "last_name", "phoneNumber"]

    def clean(self):
        """Modified clean function to check role (patient vs provider) specific fields are filled"""
        cleanData = super().clean()
        role = cleanData.get("role")

        requiredFields = {
            "patient": ["healthcareNumber", "dob", "address"],
            "provider": ["type", "licenceNo"],
        }

        if role == "patient":
            for field in requiredFields["patient"]:
                if not cleanData.get(field):
                    self.add_error(field, "This field is required")
        elif role == "provider":
            for field in requiredFields["provider"]:
                if not cleanData.get(field):
                    self.add_error(field, "This field is required")

        return cleanData
    

    def clean_healthcareNumber(self):
        """Rejects healthcare numbers that are not unqiue"""
        healthcareNumber = self.cleaned_data.get("healthcareNumber")

        if (healthcareNumber and Patient.objects.filter(healthcareNumber=healthcareNumber).exists()):
            raise forms.ValidationError("Healthcare Number is already registered")

        return healthcareNumber


    def clean_licenceNo(self):
        """Rejects licence no that are not unique"""
        licenceNo = self.cleaned_data.get("licenceNo")

        if (licenceNo and Provider.objects.filter(licenceNo=licenceNo).exists()):
            raise forms.ValidationError("Licence No. is already registered")

        return licenceNo


    def clean_email(self):
        """Rejects non-unique emails case-insensitive"""
        email = self.cleaned_data.get("email")

        if (email and User.objects.filter(email__iexact=email).exists()):
            raise forms.ValidationError("Email is already registered")

        return email

        
    @transaction.atomic  
    def save(self, commit=True):
        """Saves User and Patient/Provider row at the same time"""
        user = super().save(commit=False)
        user.username = user.email
        user.save()
        data = self.cleaned_data

        if data["role"] == "patient":
            Patient.objects.create(
                user=user,
                healthcareNumber=data["healthcareNumber"],
                dob=data["dob"],
                address=data["address"],
            )
        elif data["role"] == "provider":
            Provider.objects.create(
                user=user,
                type=data["type"],
                licenceNo=data["licenceNo"],
            )

        return user


class EmergencyContactForm(forms.ModelForm):
    class Meta:
        model = EmergencyContact
        fields = ["firstName", "middleInitial", "lastName", "phoneNumber", "relationship"]

class AllergyForm(forms.ModelForm):
    class Meta:
        model = Allergy
        fields = ["allergen", "severity"]

class InsuranceForm(forms.ModelForm):
    class Meta:
        model = Insurance
        fields = ["policyContract", "plan", "status"]

class ConsentForm(forms.ModelForm):
    class Meta:
        model = Consent
        fields = ["startDate", "endDate", "status"]

class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = ["healthcareNumber", "dob", "address"]
        widgets = {"dob": forms.DateInput(attrs={"type": "date"})}

class UserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "middleInitial", "last_name", "phoneNumber"]

class ProviderSpecialtyForm(forms.ModelForm):
    class Meta:
        model = ProviderSpecialty
        fields = ["specialty"]

class ProviderForm(forms.ModelForm):
    class Meta:
        model = Provider
        fields = ["type"]


class MedicalHistoryEntryForm(forms.ModelForm):
    class Meta:
        model = MedicalHistoryEntry
        fields = ["title"]

class WritesToForm(forms.ModelForm):
    class Meta:
        model = WritesTo
        fields = ["changesMade"]

class DiagnosisForm(forms.ModelForm):
    class Meta:
        model = Diagnosis
        fields = ["diagnosisCode", "description", "diagnosisDate"]
        widgets = {"diagnosisDate": forms.DateInput(attrs={"type": "date"})}

class ClinicalNoteForm(forms.ModelForm):
    class Meta:
        model = ClinicalNote
        fields = ["date", "noteType", "description"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

class MedicationHistoryForm(forms.ModelForm):
    class Meta:
        model = MedicationHistory
        fields = ["medicationName", "prescriptionDosage", "startDate", "endDate", "frequency"]
        widgets = {"startDate": forms.DateInput(attrs={"type": "date"}), "endDate": forms.DateInput(attrs={"type": "date"})}

class LabResultForm(forms.ModelForm):
    class Meta:
        model = LabResult
        fields = ["testDate", "testName", "resultDate"]
        widgets = {"testDate": forms.DateInput(attrs={"type": "date"}), "resultDate": forms.DateInput(attrs={"type": "date"})}

class ImagingForm(forms.ModelForm):
    class Meta:
        model = Imaging
        fields = ["imageData"]

class TextResultForm(forms.ModelForm):
    class Meta:
        model = TextResult
        fields = ["rawText"]