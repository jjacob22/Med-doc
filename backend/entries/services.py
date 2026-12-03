"""Domain services for consent lifecycle management and active-consent queries."""

from django.db.models import Q
from django.utils import timezone

from .models import Consent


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
