"""Centralized RBAC and active-consent view decorators for the accounts app."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404

from entries.models import MedicalHistoryEntry
from entries.services import has_active_consent

from .models import Allergy, Patient


def resolve_patient_from_pk(request, *args, pk=None, **kwargs) -> Patient:
    """Resolve the target patient directly from a route's ``pk`` parameter.

    Used by patient-scoped provider endpoints so consent verification operates
    on a verified ``Patient`` record or raises 404 when absent.
    """
    return get_object_or_404(Patient, pk=pk)


def resolve_patient_from_entry_pk(request, *args, pk=None, **kwargs) -> Patient:
    """Resolve the owning patient from a medical history entry or subtype ``pk``.

    Because clinical subtypes share ``MedicalHistoryEntry.pk`` via 1:1 primary-key
    inheritance, this lets entry and subtype edit views enforce consent uniformly.
    """
    entry = get_object_or_404(
        MedicalHistoryEntry.objects.select_related("patient"),
        pk=pk,
    )
    return entry.patient


def resolve_patient_from_allergy_pk(request, *args, pk=None, **kwargs) -> Patient:
    """Resolve the owning patient from an ``Allergy`` record's ``pk``.

    Allows provider allergy edit and delete routes to reuse ``@active_consent_required``
    without duplicating consent lookups inside views.
    """
    allergy = get_object_or_404(
        Allergy.objects.select_related("patient"),
        pk=pk,
    )
    return allergy.patient


def patient_required(view_func):
    """Restrict access to authenticated users with a ``Patient`` profile.

    Prevents providers or admins from reaching patient-only routes and raising
    unhandled ``RelatedObjectDoesNotExist`` errors instead of HTTP 403.
    """
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not hasattr(request.user, "patient"):
            return HttpResponseForbidden("Patient access required.")
        return view_func(request, *args, **kwargs)

    return _wrapped


def provider_required(view_func):
    """Restrict access to authenticated users with a ``Provider`` profile.

    Prevents patients or admins from reaching provider-only routes and raising
    unhandled ``RelatedObjectDoesNotExist`` errors instead of HTTP 403.
    """
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not hasattr(request.user, "provider"):
            return HttpResponseForbidden("Provider access required.")
        return view_func(request, *args, **kwargs)

    return _wrapped


def active_consent_required(
    view_func=None,
    *,
    patient_resolver=resolve_patient_from_pk,
):
    """Enforce provider identity and active patient consent before view execution.

    Centralizes privacy enforcement across patient-chart and clinical-record
    endpoints, relying on ``has_active_consent`` to auto-expire stale grants.
    """
    def decorator(func):
        @provider_required
        @wraps(func)
        def _wrapped(request, *args, **kwargs):
            patient = patient_resolver(request, *args, **kwargs)
            if not has_active_consent(request.user.provider, patient):
                return HttpResponseForbidden("Active patient consent required.")
            return func(request, *args, **kwargs)

        return _wrapped

    if view_func is not None:
        return decorator(view_func)
    return decorator
