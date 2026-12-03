"""Domain services for consent lifecycle management and clinical record operations."""

import os

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import AccessTo, Consent, Imaging, LabResult, MedicalHistoryEntry, WritesTo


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
