"""Domain services for consent lifecycle management and clinical record operations."""

import os

from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import Allergy

from .models import AccessTo, ClinicalNote, Consent, Imaging, LabResult, MedicalHistoryEntry, WritesTo


def expire_stale_consents(*, patient=None, provider=None, today=None) -> int:
    """Persist expired status on overdue active consents so DB state stays accurate.

    Without updating stale rows before evaluation, expired authorizations remain
    marked ``active`` in PostgreSQL when queried directly or shown in patient settings.
    """
    effective_date = today or timezone.localdate()
    stale_consents = Consent.objects.filter(
        status=Consent.Status.ACTIVE,
        endDate__isnull=False,
        endDate__lt=effective_date,
    )
    if patient is not None:
        stale_consents = stale_consents.filter(patient=patient)
    if provider is not None:
        stale_consents = stale_consents.filter(provider=provider)
    return stale_consents.update(status=Consent.Status.EXPIRED)


def get_active_consents(*, patient=None, provider=None, today=None):
    """Return active consents after expiring overdue grants for the requested scope.

    Centralizes date-window and status evaluation so views never duplicate or
    drift on active-consent filtering rules.
    """
    effective_date = today or timezone.localdate()
    expire_stale_consents(patient=patient, provider=provider, today=effective_date)

    queryset = Consent.objects.filter(
        status=Consent.Status.ACTIVE,
        startDate__lte=effective_date,
    ).filter(Q(endDate__isnull=True) | Q(endDate__gte=effective_date))

    if patient is not None:
        queryset = queryset.filter(patient=patient)
    if provider is not None:
        queryset = queryset.filter(provider=provider)
    return queryset


def has_active_consent(provider, patient, *, today=None) -> bool:
    """Check whether a provider currently holds an active consent for a patient.

    Used by authorization decorators to gate clinical record access against
    automatically expired consent state.
    """
    return get_active_consents(
        patient=patient,
        provider=provider,
        today=today,
    ).exists()


def get_imaging_content_type(imaging: Imaging) -> str:
    """Resolve the HTTP Content-Type for a stored imaging attachment by extension."""
    ext = os.path.splitext(imaging.imageData.name or "")[1].lower()
    content_types = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }
    return content_types.get(ext, "application/octet-stream")


@transaction.atomic
def create_imaging_entry(*, patient, provider, medical_entry, lab_result, imaging, writes_to) -> Imaging:
    """Persist a new imaging lab result and its audit records in one atomic transaction."""
    medical_entry.patient = patient
    medical_entry.entryType = MedicalHistoryEntry.EntryType.LABRESULT
    medical_entry.save()

    lab_result.medicalHistoryEntry = medical_entry
    lab_result.labType = LabResult.LabType.IMAGING
    lab_result.save()

    imaging.labResult = lab_result
    imaging.save()

    writes_to.provider = provider
    writes_to.medicalHistory = medical_entry
    writes_to.save()

    AccessTo.objects.create(medicalHistory=medical_entry, provider=provider)
    return imaging


@transaction.atomic
def update_imaging_entry(*, provider, medical_form, lab_form, imaging_form, writes_to) -> Imaging:
    """Update an existing imaging lab result and record audit entries atomically."""
    lab_result = lab_form.save()
    imaging = imaging_form.save()
    medical_entry = medical_form.save()

    writes_to.provider = provider
    writes_to.medicalHistory = medical_entry
    writes_to.save()

    AccessTo.objects.create(medicalHistory=medical_entry, provider=provider)
    return imaging


def create_consent_request(*, provider, patient, reason: str, requested_end_date=None) -> tuple[bool, str]:
    """Notify a patient of a provider's consent request unless active consent exists."""
    if has_active_consent(provider, patient):
        return False, "Active consent already exists for this patient."

    end_date_text = (
        f"Requested access until: {requested_end_date.isoformat()}\n"
        if requested_end_date
        else "Requested access duration: Open-ended\n"
    )
    send_mail(
        subject="Med-doc Consent Request",
        message=(
            f"Provider {provider.user} ({provider.type}, Licence {provider.licenceNo}) "
            f"is requesting consent to access your medical records.\n"
            f"{end_date_text}"
            f"Reason: {reason}\n"
            "Please review and grant consent in your Med-doc settings."
        ),
        from_email=None,
        recipient_list=[patient.user.email],
        fail_silently=True,
    )
    return True, "Consent request sent to patient."


@transaction.atomic
def create_referral_request(
    *,
    patient,
    provider,
    referred_provider,
    specialty: str,
    urgency: str,
    reason: str,
) -> MedicalHistoryEntry:
    """Create a referral request clinical note and its audit trail atomically."""
    entry = MedicalHistoryEntry.objects.create(
        patient=patient,
        title=f"Referral Request: {specialty}"[:255],
        entryType=MedicalHistoryEntry.EntryType.CLINICALNOTE,
    )
    ClinicalNote.objects.create(
        medicalHistoryEntry=entry,
        date=timezone.localdate(),
        noteType="Referral Request",
        description=(
            f"Referred To: {referred_provider.user} ({referred_provider.type}, "
            f"Licence {referred_provider.licenceNo})\n"
            f"Specialty: {specialty}\n"
            f"Urgency: {urgency.upper()}\n"
            f"Reason: {reason}"
        ),
    )
    WritesTo.objects.create(
        medicalHistory=entry,
        provider=provider,
        changesMade=f"Requested {urgency} referral to {referred_provider} ({specialty})"[:255],
    )
    AccessTo.objects.create(medicalHistory=entry, provider=provider)
    return entry


def _log_allergy_write(*, patient, provider, changes_made: str) -> MedicalHistoryEntry:
    """Record a clinical audit entry whenever a provider mutates a patient's allergies."""
    entry = MedicalHistoryEntry.objects.create(
        patient=patient,
        title="Allergy Record Update",
        entryType=MedicalHistoryEntry.EntryType.CLINICALNOTE,
    )
    ClinicalNote.objects.create(
        medicalHistoryEntry=entry,
        date=timezone.localdate(),
        noteType="Allergy Update",
        description=changes_made,
    )
    WritesTo.objects.create(
        medicalHistory=entry,
        provider=provider,
        changesMade=changes_made[:255],
    )
    AccessTo.objects.create(medicalHistory=entry, provider=provider)
    return entry


@transaction.atomic
def add_patient_allergy(*, patient, provider, allergen: str, severity: str) -> Allergy:
    """Add an allergy for a consented patient and record the write in ``WritesTo``."""
    allergy = Allergy.objects.create(
        patient=patient,
        allergen=allergen,
        severity=severity,
    )
    _log_allergy_write(
        patient=patient,
        provider=provider,
        changes_made=f"Added allergy: {allergen} ({severity})",
    )
    return allergy


@transaction.atomic
def update_patient_allergy(*, allergy: Allergy, provider, allergen: str, severity: str) -> Allergy:
    """Update a patient's allergy and record the modification in ``WritesTo``."""
    old_allergen = allergy.allergen
    old_severity = allergy.severity
    allergy.allergen = allergen
    allergy.severity = severity
    allergy.save()
    _log_allergy_write(
        patient=allergy.patient,
        provider=provider,
        changes_made=f"Updated allergy: {old_allergen} ({old_severity}) -> {allergen} ({severity})",
    )
    return allergy


@transaction.atomic
def delete_patient_allergy(*, allergy: Allergy, provider) -> None:
    """Delete a patient's allergy and record the removal in ``WritesTo``."""
    patient = allergy.patient
    allergen = allergy.allergen
    severity = allergy.severity
    allergy.delete()
    _log_allergy_write(
        patient=patient,
        provider=provider,
        changes_made=f"Deleted allergy: {allergen} ({severity})",
    )
