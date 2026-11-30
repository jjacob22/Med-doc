from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import (
    Allergy,
    EmergencyContact,
    Insurance,
    Patient,
    Provider,
    ProviderSpecialty,
    SystemAdmin,
    User,
)
from entries.models import (
    AccessTo,
    ClinicalNote,
    Consent,
    Diagnosis,
    Imaging,
    LabResult,
    MedicalHistoryEntry,
    MedicationHistory,
    TextResult,
    WritesTo,
)
from organizations.models import Organization, OrganizationAddress, WorksFor


# Intentionally disposable credentials for local demos; never reuse in production.
DEMO_PASSWORD = "MedDocDemo2026!"
SAMPLE_IMAGE_NAME = "Xray_share.jpg"


class Command(BaseCommand):
    help = "Create idempotent demo users and records for local development."

    def handle(self, *args, **options):
        """Create a small, repeatable dataset without changing existing passwords."""
        image_path = Path(settings.MEDIA_ROOT) / SAMPLE_IMAGE_NAME
        # Fail before creating rows if the sample upload would otherwise be broken.
        if not image_path.is_file():
            raise CommandError(f"Required sample image is missing: {image_path}")

        # These remain regular application accounts; only an explicit Django staff
        # account is allowed to access the separate /admin/ site.
        patient_user = self.get_user(
            "patient@meddoc.test", "Avery", "Patient", "P", "403-555-0101"
        )
        second_patient_user = self.get_user(
            "patient2@meddoc.test", "Jordan", "Patient", "Q", "403-555-0102"
        )
        provider_user = self.get_user(
            "provider@meddoc.test", "Morgan", "Provider", "R", "403-555-0201"
        )
        second_provider_user = self.get_user(
            "provider2@meddoc.test", "Casey", "Provider", "S", "403-555-0202"
        )
        admin_user = self.get_user(
            "system-admin@meddoc.test", "Taylor", "Admin", "T", "403-555-0301"
        )

        patient, _ = Patient.objects.get_or_create(
            user=patient_user,
            defaults={
                "healthcareNumber": "900000001",
                "dob": date(1988, 4, 12),
                "address": "100 Demo Avenue, Calgary, AB",
            },
        )
        second_patient, _ = Patient.objects.get_or_create(
            user=second_patient_user,
            defaults={
                "healthcareNumber": "900000002",
                "dob": date(1992, 9, 3),
                "address": "200 Sample Street, Calgary, AB",
            },
        )
        provider, _ = Provider.objects.get_or_create(
            user=provider_user,
            defaults={"type": "Family Physician", "licenceNo": "DEMO-P-001"},
        )
        second_provider, _ = Provider.objects.get_or_create(
            user=second_provider_user,
            defaults={"type": "Radiologist", "licenceNo": "DEMO-P-002"},
        )
        SystemAdmin.objects.get_or_create(
            user=admin_user,
            defaults={"accessLevel": "standard"},
        )

        # Seed the organization graph through its existing uniqueness constraints.
        organization, _ = Organization.objects.get_or_create(
            orgName="Med-doc Demo Clinic",
            defaults={
                "phoneNumber": "403-555-0400",
                "referralForm": "demo-referral.pdf",
            },
        )
        OrganizationAddress.objects.get_or_create(
            organization=organization,
            address="300 Example Road, Calgary, AB",
        )
        WorksFor.objects.get_or_create(organization=organization, provider=provider)
        WorksFor.objects.get_or_create(organization=organization, provider=second_provider)
        ProviderSpecialty.objects.get_or_create(
            provider=provider, specialty="Primary Care"
        )
        ProviderSpecialty.objects.get_or_create(
            provider=second_provider, specialty="Diagnostic Imaging"
        )

        EmergencyContact.objects.get_or_create(
            patient=patient,
            phoneNumber="403-555-0199",
            defaults={
                "firstName": "Riley",
                "middleInitial": "",
                "lastName": "Contact",
                "relationship": "Sibling",
            },
        )
        Allergy.objects.get_or_create(
            patient=patient,
            allergen="Penicillin",
            defaults={"severity": "Moderate"},
        )
        Insurance.objects.get_or_create(
            patient=patient,
            policyContract="DEMO-POLICY-001",
            defaults={"plan": "Demo Health Plan", "status": "Active"},
        )

        # Keep examples of each consent state so the UI can be exercised.
        Consent.objects.get_or_create(
            patient=patient,
            provider=provider,
            status=Consent.Status.ACTIVE,
            startDate=date(2025, 1, 1),
            defaults={
                "endDate": None,
                "confirmationMethod": "Online (demo)",
            },
        )
        Consent.objects.get_or_create(
            patient=patient,
            provider=second_provider,
            status=Consent.Status.EXPIRED,
            startDate=date(2024, 1, 1),
            defaults={
                "endDate": date(2024, 12, 31),
                "confirmationMethod": "Online (demo)",
            },
        )
        Consent.objects.get_or_create(
            patient=second_patient,
            provider=provider,
            status=Consent.Status.REVOKED,
            startDate=date(2025, 1, 1),
            defaults={
                "endDate": date(2025, 6, 30),
                "confirmationMethod": "Online (demo)",
            },
        )

        # Seed one row for every medical-history subtype shown by the provider UI.
        diagnosis_entry = self.get_entry(
            patient, "Demo: seasonal allergies", MedicalHistoryEntry.EntryType.DIAGNOSIS
        )
        Diagnosis.objects.get_or_create(
            medicalHistoryEntry=diagnosis_entry,
            defaults={
                "diagnosisCode": "J30.2",
                "description": "Seasonal allergic rhinitis (demo record).",
                "diagnosisDate": date(2025, 2, 10),
            },
        )

        note_entry = self.get_entry(
            patient, "Demo: annual check-up", MedicalHistoryEntry.EntryType.CLINICALNOTE
        )
        ClinicalNote.objects.get_or_create(
            medicalHistoryEntry=note_entry,
            defaults={
                "date": date(2025, 2, 10),
                "noteType": "Follow-up",
                "description": "Routine follow-up; no urgent concerns reported (demo).",
            },
        )

        medication_entry = self.get_entry(
            patient, "Demo: medication", MedicalHistoryEntry.EntryType.MEDICATION
        )
        MedicationHistory.objects.get_or_create(
            medicalHistoryEntry=medication_entry,
            defaults={
                "medicationName": "Demo medication",
                "prescriptionDosage": "10 mg",
                "startDate": date(2025, 2, 10),
                "endDate": None,
                "frequency": "Once daily",
            },
        )

        text_entry = self.get_entry(
            patient, "Demo: blood test", MedicalHistoryEntry.EntryType.LABRESULT
        )
        text_lab, _ = LabResult.objects.get_or_create(
            medicalHistoryEntry=text_entry,
            defaults={
                "testDate": date(2025, 2, 8),
                "testName": "Complete blood count (demo)",
                "resultDate": date(2025, 2, 9),
                "labType": LabResult.LabType.TEXT,
            },
        )
        TextResult.objects.get_or_create(
            labResult=text_lab,
            defaults={"rawText": "Demo result: within reference range."},
        )

        imaging_entry = self.get_entry(
            patient, "Demo: chest imaging", MedicalHistoryEntry.EntryType.LABRESULT
        )
        imaging_lab, _ = LabResult.objects.get_or_create(
            medicalHistoryEntry=imaging_entry,
            defaults={
                "testDate": date(2025, 2, 6),
                "testName": "Chest X-ray (demo)",
                "resultDate": date(2025, 2, 7),
                "labType": LabResult.LabType.IMAGING,
            },
        )
        Imaging.objects.get_or_create(
            labResult=imaging_lab,
            defaults={"imageData": SAMPLE_IMAGE_NAME},
        )

        for entry in (diagnosis_entry, note_entry, medication_entry, text_entry, imaging_entry):
            WritesTo.objects.get_or_create(
                medicalHistory=entry,
                provider=provider,
                changesMade="Created demo record",
            )
            AccessTo.objects.get_or_create(medicalHistory=entry, provider=provider)

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write(
            "Demo accounts use username=email and the shared password "
            f"{DEMO_PASSWORD!r}. This is for local development only."
        )
        self.stdout.write(
            f"Active sample consent: {patient_user.email} -> {provider_user.email}"
        )

    @staticmethod
    def get_user(email, first_name, last_name, middle_initial, phone_number):
        """Create a regular app account; this intentionally does not grant staff access."""
        user, created = User.objects.get_or_create(
            username=email,
            defaults={
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "middleInitial": middle_initial,
                "phoneNumber": phone_number,
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
        return user

    @staticmethod
    def get_entry(patient, title, entry_type):
        """Reuse stable patient/title/type keys so repeated runs do not duplicate entries."""
        entry, _ = MedicalHistoryEntry.objects.get_or_create(
            patient=patient,
            title=title,
            entryType=entry_type,
        )
        return entry
