import os
from django.shortcuts import render, HttpResponse, redirect, get_object_or_404
from django.http import Http404, HttpResponseForbidden
from django.contrib import messages
from django.contrib.auth import login, authenticate
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db import transaction
from django.contrib.auth.decorators import login_required

from organizations.models import Organization, WorksFor
from .models import User, Patient, Provider, EmergencyContact, Allergy, Insurance, ProviderSpecialty
from .permissions import (
    active_consent_required,
    patient_required,
    provider_required,
    resolve_patient_from_allergy_pk,
    resolve_patient_from_entry_pk,
)
from entries.models import Consent, MedicalHistoryEntry, WritesTo, Diagnosis, ClinicalNote, MedicationHistory, AccessTo, LabResult, Imaging, TextResult
from entries.services import (
    add_patient_allergy,
    create_consent_request,
    create_imaging_entry,
    create_referral_request,
    delete_patient_allergy,
    expire_stale_consents,
    get_active_consents,
    get_imaging_content_type,
    has_active_consent,
    update_imaging_entry,
    update_patient_allergy,
)
from .forms import SignupForm, EmergencyContactForm, AllergyForm, InsuranceForm, ConsentForm, ConsentRequestForm, PatientForm, UserForm, ProviderSpecialtyForm, ProviderForm, ReferralRequestForm, MedicalHistoryEntryForm, MedicationHistoryForm, DiagnosisForm, ClinicalNoteForm, WritesToForm, LabResultForm, ImagingForm, TextResultForm


# Create your views here.
# endpoints: login/, signup/, home/ (contains user profile), settings/, logout/

def signup(request):
    """Signup View with custom sign up form"""
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            # auto login user after signing up
            login(request, form.save())
            return redirect("/")
    else:
        form = SignupForm()

    return render(request, "accounts/signup.html", {"form": form})


@login_required
def home(request):
    if request.user.is_authenticated:
        user = request.user

        if Patient.objects.filter(user=user):
            consentList = get_active_consents(patient=user.patient).select_related("provider__user")
            
            return render(request, "accounts/patient-home.html", {"user": user, "consent": consentList})
        elif Provider.objects.filter(user=user):
            return render(request, "accounts/provider-home.html", {"user": user})
        else:
            return render(request, "accounts/home.html", {})
    else:
        return render(request, "accounts/home.html", {})

@login_required
def viewProvider(request, pk):
    provider = get_object_or_404(Provider, pk=pk)
    return render(request, "accounts/providerView.html", {"provider": provider})

@patient_required
def medicalHistory(request):
    patient = request.user.patient
    q = request.GET.get("q", "").strip()
    entry_type = request.GET.get("type", "").strip()
    sort = request.GET.get("sort", "desc").strip().lower()

    entries = MedicalHistoryEntry.objects.filter(patient=patient)
    if q:
        entries = entries.filter(
            Q(title__icontains=q)
            | Q(diagnosis__diagnosisCode__icontains=q)
            | Q(diagnosis__description__icontains=q)
            | Q(medication__medicationName__icontains=q)
            | Q(clinical_note__noteType__icontains=q)
            | Q(clinical_note__description__icontains=q)
            | Q(lab_result__testName__icontains=q)
            | Q(lab_result__text_result__rawText__icontains=q)
        ).distinct()

    type_map = {
        "diagnosis": MedicalHistoryEntry.EntryType.DIAGNOSIS,
        "medication": MedicalHistoryEntry.EntryType.MEDICATION,
        "note": MedicalHistoryEntry.EntryType.CLINICALNOTE,
        "clinicalNote": MedicalHistoryEntry.EntryType.CLINICALNOTE,
        "lab": MedicalHistoryEntry.EntryType.LABRESULT,
        "labResult": MedicalHistoryEntry.EntryType.LABRESULT,
    }
    mapped_type = type_map.get(entry_type)
    if mapped_type:
        entries = entries.filter(entryType=mapped_type)

    if sort == "asc":
        entries = entries.order_by("createdAt", "pk")
        selected_sort = "asc"
    else:
        entries = entries.order_by("-createdAt", "-pk")
        selected_sort = "desc"

    return render(
        request,
        "accounts/medicalHistory.html",
        {
            "patient": patient,
            "entries": entries,
            "query": q,
            "selected_type": entry_type,
            "selected_sort": selected_sort,
        },
    )

@patient_required
def medicalEntry(request, pk):
    entry = get_object_or_404(MedicalHistoryEntry, pk=pk)
    if entry.patient_id != request.user.patient.pk:
        return HttpResponseForbidden("You do not have permission to view this medical record.")
    entryType = entry.entryType

    audit_log = WritesTo.objects.filter(medicalHistory=pk)

    if entryType == "diagnosis":
        return render(request, "accounts/diagnosisView.html", {"entry": entry, "audit_log": audit_log})
    elif entryType == "clinicalNote":
        return render(request, "accounts/clinicalView.html", {"entry": entry, "audit_log": audit_log})
    elif entryType == "medication":
        return render(request, "accounts/medicationView.html", {"entry": entry, "audit_log": audit_log})
    elif entryType == "labResult":
        if entry.lab_result.labType == "imaging":
            is_pdf = entry.lab_result.imaging_result.imageData.name.lower().endswith(".pdf")
            return render(request, "accounts/labImageView.html", {"entry": entry, "audit_log": audit_log, "is_pdf": is_pdf})
        elif entry.lab_result.labType == "text":
            return render(request, "accounts/labTextView.html", {"entry": entry, "audit_log": audit_log})
    else:
        return redirect("/medical-history/")


@patient_required
def settingsPatient(request):
    user = request.user
    expire_stale_consents(patient=user.patient)
    consentList = Consent.objects.filter(patient=user.patient).select_related("provider__user")

    # all providers 
    q = request.GET.get("q", "").strip()
    providersList = Provider.objects.exclude(pk__in=consentList.values("provider")).select_related("user").prefetch_related("specialties")
    if q:
        providersList = providersList.filter(
            Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q)
            | Q(type__icontains=q)
            | Q(licenceNo__icontains=q)
            | Q(specialties__specialty__icontains=q)
        ).distinct()
    return render(request, "accounts/settings.html", {"user": user, "consent": consentList, "providers": providersList, "query": q})


@patient_required
def providerDirectory(request):
    """Allow patients to search all registered providers by name, type, licence, or specialty."""
    q = request.GET.get("q", "").strip()
    providers = Provider.objects.select_related("user").prefetch_related("specialties")
    if q:
        providers = providers.filter(
            Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q)
            | Q(type__icontains=q)
            | Q(licenceNo__icontains=q)
            | Q(specialties__specialty__icontains=q)
        ).distinct()

    active_provider_ids = set(
        get_active_consents(patient=request.user.patient).values_list("provider_id", flat=True)
    )
    return render(
        request,
        "accounts/providerDirectory.html",
        {
            "providers": providers,
            "query": q,
            "active_provider_ids": active_provider_ids,
        },
    )


@patient_required
@transaction.atomic
def editPatientProfile(request):
    user = request.user
    patient = user.patient

    if request.method == "POST":
        patientForm = PatientForm(request.POST, instance=patient)
        userForm = UserForm(request.POST, instance=user)

        if patientForm.is_valid() and userForm.is_valid():
            patientForm.save()
            userForm.save()
            return redirect("/settings/")
    else:
        patientForm = PatientForm(instance=patient)
        userForm = UserForm(instance=user)
    return render(request, "accounts/patientForm.html", {"patientForm": patientForm, "userForm": userForm})

# provider functions
@provider_required
def viewPatients(request):
    """View entire list of patients"""
    provider = request.user.provider
    q = request.GET.get("q", "").strip()
    patientList = get_active_consents(provider=provider).select_related("patient__user")
    if q:
        patientList = patientList.filter(
            Q(patient__healthcareNumber__icontains=q)
            | Q(patient__user__first_name__icontains=q)
            | Q(patient__user__last_name__icontains=q)
            | Q(patient__user__email__icontains=q)
        )
    return render(request, "accounts/patientList.html", {"provider": provider, "patientList": patientList, "query": q})

@active_consent_required
def viewPatient(request, pk):
    """View one patient profile"""
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, "accounts/patientView.html", {"patient": patient})

@provider_required
def settingsProvider(request):
    user = request.user
    return render(request, "accounts/settings-provider.html", {"user": user})

@provider_required
@transaction.atomic
def editProviderProfile(request):
    user = request.user
    provider = user.provider

    if request.method == "POST":
        providerForm = ProviderForm(request.POST, instance=provider)
        userForm = UserForm(request.POST, instance=user)

        if providerForm.is_valid() and userForm.is_valid():
            providerForm.save()
            userForm.save()
            return redirect("/settings-provider/")
    else:
        providerForm = ProviderForm(instance=provider)
        userForm = UserForm(instance=user)
    return render(request, "accounts/providerForm.html", {"providerForm": providerForm, "userForm": userForm})
    
@active_consent_required(patient_resolver=resolve_patient_from_entry_pk)
def medicalEntryProvider(request, pk):
    entry = get_object_or_404(MedicalHistoryEntry, pk=pk)
    entryType = entry.entryType

    audit_log = WritesTo.objects.filter(medicalHistory=pk)

    if entryType == "diagnosis":
        return render(request, "accounts/providerDiagnosisView.html", {"entry": entry, "audit_log": audit_log})
    elif entryType == "clinicalNote":
        return render(request, "accounts/providerClinicalView.html", {"entry": entry, "audit_log": audit_log})
    elif entryType == "medication":
        return render(request, "accounts/providerMedicationView.html", {"entry": entry, "audit_log": audit_log})
    elif entryType == "labResult":
        if entry.lab_result.labType == "imaging":
            is_pdf = entry.lab_result.imaging_result.imageData.name.lower().endswith(".pdf")
            return render(request, "accounts/providerLabImageView.html", {"entry": entry, "audit_log": audit_log, "is_pdf": is_pdf})
        elif entry.lab_result.labType == "text":
            return render(request, "accounts/providerLabTextView.html", {"entry": entry, "audit_log": audit_log})
    else:
        return redirect("/medical-history/")

# CRUD for Emergency Contacts
@patient_required
def addContact(request):
    if request.method == "POST":
        form = EmergencyContactForm(request.POST)

        if form.is_valid():
            contact = form.save(commit=False)
            contact.patient = request.user.patient
            contact.save()
            return redirect("/")
    else:
        form = EmergencyContactForm()
    return render(request, "accounts/emergencyContactForm.html", {"form": form})

@patient_required
def editContact(request, pk):
    contact = get_object_or_404(EmergencyContact, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        form = EmergencyContactForm(request.POST, instance=contact)

        if form.is_valid():
            form.save()
            return redirect("/")
    else:
        form = EmergencyContactForm(instance=contact)
    return render(request, "accounts/emergencyContactForm.html", {"form": form})


@patient_required
def deleteContact(request, pk):
    contact = get_object_or_404(EmergencyContact, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        contact.delete()
        return redirect("/")
    else:
        return render(request, "accounts/confirmDelete.html", {})


# CRUD for allergy
@patient_required
def addAllergy(request):
    if request.method == "POST":
        form = AllergyForm(request.POST)

        if form.is_valid():
            allergy = form.save(commit=False)
            allergy.patient = request.user.patient
            allergy.save()
            return redirect("/")
    else:
        form = AllergyForm()
    return render(request, "accounts/allergyForm.html", {"form": form})


@patient_required
def editAllergy(request, pk):
    allergy = get_object_or_404(Allergy, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        form = AllergyForm(request.POST, instance=allergy)

        if form.is_valid():
            form.save()
            return redirect("/")
    else:
        form = AllergyForm(instance=allergy)
    return render(request, "accounts/allergyForm.html", {"form": form})


@patient_required
def deleteAllergy(request, pk):
    allergy = get_object_or_404(Allergy, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        allergy.delete()
        return redirect("/")
    else:
        return render(request, "accounts/confirmDelete.html", {})


# CRUD for Insurance
@patient_required
def addInsurance(request):
    if request.method == "POST":
        form = InsuranceForm(request.POST)

        if form.is_valid():
            insurance = form.save(commit=False)
            insurance.patient = request.user.patient
            insurance.save()
            return redirect("/")
    else:
        form = InsuranceForm()
    return render(request, "accounts/insuranceForm.html", {"form": form})

@patient_required
def editInsurance(request, pk):
    insurance = get_object_or_404(Insurance, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        form = InsuranceForm(request.POST, instance=insurance)

        if form.is_valid():
            form.save()
            return redirect("/")
    else:
        form = InsuranceForm(instance=insurance)
    return render(request, "accounts/insuranceForm.html", {"form": form})


@patient_required
def deleteInsurance(request, pk):
    insurance = get_object_or_404(Insurance, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        insurance.delete()
        return redirect("/")
    else:
        return render(request, "accounts/confirmDelete.html", {})


# consent CRUD
@patient_required
def grantConsent(request, pk):
    patient = request.user.patient
    provider = get_object_or_404(Provider, pk=pk)

    Consent.objects.create(patient=patient, provider=provider, startDate=timezone.localdate(), status="active", confirmationMethod="Online")

    return redirect("/settings/")

    
@patient_required
def editConsent(request, pk):
    consent = get_object_or_404(Consent, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        form = ConsentForm(request.POST, instance=consent)

        if form.is_valid():
            form.save()
            return redirect("/settings/")
    else:
        form = ConsentForm(instance=consent)
    return render(request, "accounts/consentForm.html", {"form": form})

@patient_required
def revokeConsent(request, pk):
    consent = get_object_or_404(Consent, pk=pk, patient=request.user.patient)

    if request.method == "POST":
        consent.status = "revoked"
        consent.save()
        return redirect("/settings/")
    else:
        return render(request, "accounts/confirmRevoke.html", {"provider": consent.provider})

# CRUD for Provider Specialty
@provider_required
def addSpecialty(request):
    if request.method == "POST":
        form = ProviderSpecialtyForm(request.POST)

        if form.is_valid():
            specialty = form.save(commit=False)
            specialty.provider = request.user.provider
            specialty.save()
            return redirect("/")
    else:
        form = ProviderSpecialtyForm()
    return render(request, "accounts/providerSpecialtyForm.html", {"form": form})

@provider_required
def editSpecialty(request, pk):
    specialty = get_object_or_404(ProviderSpecialty, pk=pk, provider=request.user.provider)

    if request.method == "POST":
        form = ProviderSpecialtyForm(request.POST, instance=specialty)

        if form.is_valid():
            form.save()
            return redirect("/")
    else:
        form = ProviderSpecialtyForm(instance=specialty)
    return render(request, "accounts/providerSpecialtyForm.html", {"form": form})

@provider_required
def deleteSpecialty(request, pk):
    specialty = get_object_or_404(ProviderSpecialty, pk=pk, provider=request.user.provider)

    if request.method == "POST":
        specialty.delete()
        return redirect("/")
    else:
        return render(request, "accounts/confirmDelete.html", {})


# clinical note CRUD
@active_consent_required
@transaction.atomic
def addClinicalNote(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = ClinicalNoteForm(request.POST)
        medicalForm = MedicalHistoryEntryForm(request.POST)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            note = form.save(commit=False)
            medicalEntry = medicalForm.save(commit=False)

            note.medicalHistoryEntry = medicalEntry

            medicalEntry.patient_id = pk
            medicalEntry.entryType = "clinicalNote"
            medicalEntry.save()

            note.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = medicalEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=note.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:viewPatient", pk=pk)
    else:
        form = ClinicalNoteForm()
        medicalForm = MedicalHistoryEntryForm()
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerClinicalNoteForm.html", {"form": form, "medicalForm": medicalForm, "writesToForm": writesToForm, "patient": patient})


@active_consent_required(patient_resolver=resolve_patient_from_entry_pk)
@transaction.atomic
def editClinicalNote(request, pk):
    
    note = get_object_or_404(ClinicalNote, pk=pk)

    if request.method == "POST":
        form = ClinicalNoteForm(request.POST, instance=note)
        medicalForm = MedicalHistoryEntryForm(request.POST, instance=note.medicalHistoryEntry)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            form.save()
            medicalForm.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = note.medicalHistoryEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=note.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:medicalEntryProvider", pk=note.pk)
    else:
        form = ClinicalNoteForm(instance=note)
        medicalForm = MedicalHistoryEntryForm(instance=note.medicalHistoryEntry)
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerClinicalNoteForm.html", {"form": form, "medicalForm": medicalForm, "writesToForm": writesToForm, "note": note})

# CRUD for Diagnosis
@active_consent_required
@transaction.atomic
def addDiagnosis(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = DiagnosisForm(request.POST)
        medicalForm = MedicalHistoryEntryForm(request.POST)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            diagnosis = form.save(commit=False)
            medicalEntry = medicalForm.save(commit=False)

            diagnosis.medicalHistoryEntry = medicalEntry

            medicalEntry.patient_id = pk
            medicalEntry.entryType = "diagnosis"
            medicalEntry.save()

            diagnosis.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = medicalEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=diagnosis.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:viewPatient", pk=pk)
    else:
        form = DiagnosisForm()
        medicalForm = MedicalHistoryEntryForm()
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerDiagnosisForm.html", {"form": form, "medicalForm": medicalForm, "writesToForm": writesToForm, "patient": patient})


@active_consent_required(patient_resolver=resolve_patient_from_entry_pk)
@transaction.atomic
def editDiagnosis(request, pk):
    
    diagnosis = get_object_or_404(Diagnosis, pk=pk)

    if request.method == "POST":
        form = DiagnosisForm(request.POST, instance=diagnosis)
        medicalForm = MedicalHistoryEntryForm(request.POST, instance=diagnosis.medicalHistoryEntry)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            form.save()
            medicalForm.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = diagnosis.medicalHistoryEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=diagnosis.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:medicalEntryProvider", pk=diagnosis.pk)
    else:
        form = DiagnosisForm(instance=diagnosis)
        medicalForm = MedicalHistoryEntryForm(instance=diagnosis.medicalHistoryEntry)
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerDiagnosisForm.html", {"form": form, "medicalForm": medicalForm, "writesToForm": writesToForm, "diagnosis": diagnosis})

# CRUD for Diagnosis
@active_consent_required
@transaction.atomic
def addMedication(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = MedicationHistoryForm(request.POST)
        medicalForm = MedicalHistoryEntryForm(request.POST)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            medication = form.save(commit=False)
            medicalEntry = medicalForm.save(commit=False)

            medication.medicalHistoryEntry = medicalEntry

            medicalEntry.patient_id = pk
            medicalEntry.entryType = "medication"
            medicalEntry.save()

            medication.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = medicalEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=medication.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:viewPatient", pk=pk)
    else:
        form = MedicationHistoryForm()
        medicalForm = MedicalHistoryEntryForm()
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerMedicationForm.html", {"form": form, "medicalForm": medicalForm, "writesToForm": writesToForm, "patient": patient})


@active_consent_required(patient_resolver=resolve_patient_from_entry_pk)
@transaction.atomic
def editMedication(request, pk):
    
    medication = get_object_or_404(MedicationHistory, pk=pk)

    if request.method == "POST":
        form = MedicationHistoryForm(request.POST, instance=medication)
        medicalForm = MedicalHistoryEntryForm(request.POST, instance=medication.medicalHistoryEntry)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            form.save()
            medicalForm.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = medication.medicalHistoryEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=medication.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:medicalEntryProvider", pk=medication.pk)
    else:
        form = MedicationHistoryForm(instance=medication)
        medicalForm = MedicalHistoryEntryForm(instance=medication.medicalHistoryEntry)
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerMedicationForm.html", {"form": form, "medicalForm": medicalForm, "writesToForm": writesToForm, "medication": medication})

# CRUD for Lab Results
@active_consent_required
def addImaging(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = LabResultForm(request.POST)
        imageForm = ImagingForm(request.POST, request.FILES)
        medicalForm = MedicalHistoryEntryForm(request.POST)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid() and imageForm.is_valid():
            create_imaging_entry(
                patient=patient,
                provider=request.user.provider,
                medical_entry=medicalForm.save(commit=False),
                lab_result=form.save(commit=False),
                imaging=imageForm.save(commit=False),
                writes_to=writesToForm.save(commit=False),
            )
            return redirect("accounts:viewPatient", pk=pk)
    else:
        form = LabResultForm()
        imageForm = ImagingForm()
        medicalForm = MedicalHistoryEntryForm()
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerImagingForm.html", {"form": form, "imageForm": imageForm, "medicalForm": medicalForm, "writesToForm": writesToForm, "patient": patient})

@active_consent_required(patient_resolver=resolve_patient_from_entry_pk)
def editImaging(request, pk):
    
    image = get_object_or_404(Imaging, pk=pk)

    if request.method == "POST":
        form = LabResultForm(request.POST, instance=image.labResult)
        imageForm = ImagingForm(request.POST, request.FILES, instance=image)
        medicalForm = MedicalHistoryEntryForm(request.POST, instance=image.labResult.medicalHistoryEntry)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid() and imageForm.is_valid():
            update_imaging_entry(
                provider=request.user.provider,
                medical_form=medicalForm,
                lab_form=form,
                imaging_form=imageForm,
                writes_to=writesToForm.save(commit=False),
            )
            return redirect("accounts:medicalEntryProvider", pk=image.labResult.pk)
    else:
        form = LabResultForm(instance=image.labResult)
        imageForm = ImagingForm(instance=image)
        medicalForm = MedicalHistoryEntryForm(instance=image.labResult.medicalHistoryEntry)
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerImagingForm.html", {"form": form, "imageForm": imageForm, "medicalForm": medicalForm, "writesToForm": writesToForm, "image": image})


@login_required
def openImagingFile(request, pk):
    """Stream an imaging attachment inline only to its owning patient or consented provider."""
    imaging = get_object_or_404(
        Imaging.objects.select_related("labResult__medicalHistoryEntry__patient"),
        pk=pk,
    )
    entry = imaging.labResult.medicalHistoryEntry

    is_owning_patient = hasattr(request.user, "patient") and entry.patient_id == request.user.patient.pk
    is_consented_provider = hasattr(request.user, "provider") and has_active_consent(
        request.user.provider,
        entry.patient,
    )
    if not (is_owning_patient or is_consented_provider):
        return HttpResponseForbidden("You do not have permission to open this imaging file.")

    if not imaging.imageData or not imaging.imageData.storage.exists(imaging.imageData.name):
        raise Http404("Imaging file not found.")

    with imaging.imageData.open("rb") as imaging_file:
        response = HttpResponse(
            imaging_file.read(),
            content_type=get_imaging_content_type(imaging),
        )
    filename = os.path.basename(imaging.imageData.name)
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


@active_consent_required
@transaction.atomic
def addLabText(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = LabResultForm(request.POST)
        textForm = TextResultForm(request.POST, request.FILES)
        medicalForm = MedicalHistoryEntryForm(request.POST)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid():
            lab = form.save(commit=False)
            medicalEntry = medicalForm.save(commit=False)
            text = textForm.save(commit=False)

            lab.medicalHistoryEntry = medicalEntry

            medicalEntry.patient_id = pk
            medicalEntry.entryType = "labResult"
            medicalEntry.save()

            lab.labType = "text"
            lab.save()

            text.labResult = lab
            text.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = medicalEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=lab.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:viewPatient", pk=pk)
    else:
        form = LabResultForm()
        textForm = TextResultForm()
        medicalForm = MedicalHistoryEntryForm()
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerLabTextForm.html", {"form": form, "textForm": textForm, "medicalForm": medicalForm, "writesToForm": writesToForm, "patient": patient})


@active_consent_required(patient_resolver=resolve_patient_from_entry_pk)
@transaction.atomic
def editLabText(request, pk):
    
    text = get_object_or_404(TextResult, pk=pk)

    if request.method == "POST":
        form = LabResultForm(request.POST, instance=text.labResult)
        textForm = TextResultForm(request.POST, instance=text)
        medicalForm = MedicalHistoryEntryForm(request.POST, instance=text.labResult.medicalHistoryEntry)
        writesToForm = WritesToForm(request.POST)

        if form.is_valid() and medicalForm.is_valid() and writesToForm.is_valid() and textForm.is_valid():
            form.save()
            textForm.save()
            medicalForm.save()

            writes = writesToForm.save(commit=False)
            writes.provider = request.user.provider
            writes.medicalHistory = text.labResult.medicalHistoryEntry
            writes.save()

            log = AccessTo.objects.create(medicalHistory=text.labResult.medicalHistoryEntry, provider=request.user.provider)

            return redirect("accounts:medicalEntryProvider", pk=text.labResult.pk)
    else:
        form = LabResultForm(instance=text.labResult)
        textForm = TextResultForm(instance=text)
        medicalForm = MedicalHistoryEntryForm(instance=text.labResult.medicalHistoryEntry)
        writesToForm = WritesToForm()
    
    return render(request, "accounts/providerLabTextForm.html", {"form": form, "textForm": textForm, "medicalForm": medicalForm, "writesToForm": writesToForm, "text": text})


@provider_required
def searchPatients(request):
    """Allow providers to search patients by PHN, name, or email and see consent status."""
    q = request.GET.get("q", "").strip()
    patients = Patient.objects.select_related("user").order_by("user__last_name", "user__first_name")
    if q:
        patients = patients.filter(
            Q(healthcareNumber__icontains=q)
            | Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q)
            | Q(user__email__icontains=q)
        )
    consented_patient_ids = set(
        get_active_consents(provider=request.user.provider).values_list("patient_id", flat=True)
    )
    return render(
        request,
        "accounts/providerPatientSearch.html",
        {
            "patients": patients,
            "query": q,
            "consented_patient_ids": consented_patient_ids,
        },
    )


@provider_required
def requestConsent(request, pk):
    """Allow a provider to email a consent request to a patient."""
    patient = get_object_or_404(Patient.objects.select_related("user"), pk=pk)
    if request.method == "POST":
        form = ConsentRequestForm(request.POST)
        if form.is_valid():
            sent, feedback = create_consent_request(
                provider=request.user.provider,
                patient=patient,
                reason=form.cleaned_data["reason"],
                requested_end_date=form.cleaned_data.get("requested_end_date"),
            )
            if sent:
                messages.success(request, feedback)
            else:
                messages.info(request, feedback)
            return redirect("accounts:searchPatients")
    else:
        form = ConsentRequestForm()

    return render(
        request,
        "accounts/providerConsentRequestForm.html",
        {"form": form, "patient": patient},
    )


@active_consent_required
def requestReferral(request, pk):
    """Allow a consented provider to submit a referral request for a patient."""
    patient = get_object_or_404(Patient.objects.select_related("user"), pk=pk)
    if request.method == "POST":
        form = ReferralRequestForm(request.POST)
        if form.is_valid():
            create_referral_request(
                patient=patient,
                provider=request.user.provider,
                referred_provider=form.cleaned_data["referred_provider"],
                specialty=form.cleaned_data["specialty"],
                urgency=form.cleaned_data["urgency"],
                reason=form.cleaned_data["reason"],
            )
            return redirect("accounts:viewPatient", pk=pk)
    else:
        form = ReferralRequestForm()

    return render(
        request,
        "accounts/providerReferralForm.html",
        {"form": form, "patient": patient},
    )


@active_consent_required
def providerAddAllergy(request, pk):
    """Allow a consented provider to add a patient allergy with audit logging."""
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = AllergyForm(request.POST)
        if form.is_valid():
            try:
                add_patient_allergy(
                    patient=patient,
                    provider=request.user.provider,
                    allergen=form.cleaned_data["allergen"],
                    severity=form.cleaned_data["severity"],
                )
                return redirect("accounts:viewPatient", pk=pk)
            except IntegrityError:
                form.add_error("allergen", "This allergy is already recorded for this patient.")
    else:
        form = AllergyForm()

    return render(
        request,
        "accounts/providerAllergyForm.html",
        {"form": form, "patient": patient},
    )


@active_consent_required(patient_resolver=resolve_patient_from_allergy_pk)
def providerEditAllergy(request, pk):
    """Allow a consented provider to edit a patient allergy with audit logging."""
    allergy = get_object_or_404(Allergy.objects.select_related("patient"), pk=pk)
    if request.method == "POST":
        form = AllergyForm(request.POST, instance=allergy)
        if form.is_valid():
            try:
                update_patient_allergy(
                    allergy=allergy,
                    provider=request.user.provider,
                    allergen=form.cleaned_data["allergen"],
                    severity=form.cleaned_data["severity"],
                )
                return redirect("accounts:viewPatient", pk=allergy.patient_id)
            except IntegrityError:
                form.add_error("allergen", "This allergy is already recorded for this patient.")
    else:
        form = AllergyForm(instance=allergy)

    return render(
        request,
        "accounts/providerAllergyForm.html",
        {"form": form, "patient": allergy.patient, "allergy": allergy},
    )


@active_consent_required(patient_resolver=resolve_patient_from_allergy_pk)
def providerDeleteAllergy(request, pk):
    """Allow a consented provider to delete a patient allergy with audit logging."""
    allergy = get_object_or_404(Allergy.objects.select_related("patient"), pk=pk)
    patient_id = allergy.patient_id
    if request.method == "POST":
        delete_patient_allergy(allergy=allergy, provider=request.user.provider)
        return redirect("accounts:viewPatient", pk=patient_id)

    return render(
        request,
        "accounts/providerConfirmDeleteAllergy.html",
        {"allergy": allergy, "patient": allergy.patient},
    )

@login_required
def viewOrganization(request, pk):
    organization = get_object_or_404(Organization, pk=pk)

    return render(request, "accounts/organizationView.html", {
        "organization": organization
    })

@login_required
def viewOrganizations(request):
    q = request.GET.get("q", "").strip()
    organizations = Organization.objects.all()

    if q:
        organizations = organizations.filter(
            Q(orgName__icontains=q)
            | Q(phoneNumber__icontains=q)
            | Q(employees__provider__user__first_name__icontains=q)
            | Q(employees__provider__user__last_name__icontains=q)
        ).distinct()
    return render(request, "accounts/organizationList.html", {
        "organizations": organizations,
        "query": q
    })

@login_required
def providerViewOrganization(request, pk):
    """View specific Organization"""
    organization = get_object_or_404(Organization, pk=pk)

    return render(request, "accounts/providerOrganizationView.html", {
        "organization": organization
    })

@login_required
def providerViewOrganizations(request):
    """View entire list of Organizations"""
    q = request.GET.get("q", "").strip()
    organizations = Organization.objects.all()
    provider = request.user.provider
    myOrgs = WorksFor.objects.filter(provider=provider).values_list("organization_id", flat=True)

    if q:
        organizations = organizations.filter(
            Q(orgName__icontains=q)
            | Q(phoneNumber__icontains=q)
            | Q(employees__provider__user__first_name__icontains=q)
            | Q(employees__provider__user__last_name__icontains=q)
        ).distinct()
    return render(request, "accounts/providerOrganizationList.html", {
        "organizations": organizations,
        "query": q,
        "myOrgs": myOrgs
    })

@login_required
@provider_required
def leaveOrganization(request, pk):
    member = get_object_or_404(WorksFor, pk=pk, provider=request.user.provider)

    if request.method == "POST":
        member.delete()
        return redirect("/")
    else:
        return render(request, "accounts/confirmDelete.html", {})

@login_required
@provider_required
def addOrganization(request, pk):
    if request.method == "POST":
        provider = request.user.provider
        organization = get_object_or_404(Organization, pk=pk)
        WorksFor.objects.create(provider=provider, organization=organization)

    return redirect("/provider-view-organizations/")
