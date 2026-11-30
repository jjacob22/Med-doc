from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import Patient, Provider, User
from .models import (
    Consent,
    Diagnosis,
    LabResult,
    MedicalHistoryEntry,
    MedicationHistory,
)


class EntryConstraintTests(TestCase):
    """Verify medical-entry constraints and patient-owned cascade behavior."""

    def setUp(self):
        self.patient_user = User.objects.create_user(
            username="patient",
            email="patient@example.test",
            password="test-password",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="123456789",
            dob=date(1990, 1, 1),
        )
        self.provider_user = User.objects.create_user(
            username="provider",
            email="provider@example.test",
            password="test-password",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Physician",
            licenceNo="LIC-001",
        )

    def test_consent_end_date_cannot_precede_start_date(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Consent.objects.create(
                patient=self.patient,
                provider=self.provider,
                startDate=date(2025, 2, 1),
                endDate=date(2025, 1, 31),
                confirmationMethod="Online",
            )

    def test_consent_status_must_be_a_supported_choice(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Consent.objects.create(
                patient=self.patient,
                provider=self.provider,
                startDate=date(2025, 1, 1),
                status="pending",
                confirmationMethod="Online",
            )

    def test_medical_entry_type_must_be_a_supported_choice(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            MedicalHistoryEntry.objects.create(
                patient=self.patient,
                title="Invalid type",
                entryType="unknown",
            )

    def test_medication_end_date_cannot_precede_start_date(self):
        entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Medication",
            entryType=MedicalHistoryEntry.EntryType.MEDICATION,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            MedicationHistory.objects.create(
                medicalHistoryEntry=entry,
                medicationName="Test medication",
                prescriptionDosage="10 mg",
                startDate=date(2025, 2, 1),
                endDate=date(2025, 1, 31),
                frequency="Daily",
            )

    def test_medical_history_subtype_is_one_to_one(self):
        entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Diagnosis",
            entryType=MedicalHistoryEntry.EntryType.DIAGNOSIS,
        )
        Diagnosis.objects.create(
            medicalHistoryEntry=entry,
            diagnosisCode="A00",
            description="First diagnosis",
            diagnosisDate=date(2025, 1, 1),
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Diagnosis.objects.create(
                medicalHistoryEntry=entry,
                diagnosisCode="B00",
                description="Duplicate subtype",
                diagnosisDate=date(2025, 1, 2),
            )

    def test_lab_result_type_must_be_a_supported_choice(self):
        entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Lab",
            entryType=MedicalHistoryEntry.EntryType.LABRESULT,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            LabResult.objects.create(
                medicalHistoryEntry=entry,
                testDate=date(2025, 1, 1),
                testName="Test",
                labType="unknown",
            )

    def test_deleting_patient_cascades_to_history_and_consent(self):
        entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Diagnosis",
            entryType=MedicalHistoryEntry.EntryType.DIAGNOSIS,
        )
        Diagnosis.objects.create(
            medicalHistoryEntry=entry,
            diagnosisCode="A00",
            description="Test diagnosis",
            diagnosisDate=date(2025, 1, 1),
        )
        consent = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=date(2025, 1, 1),
            confirmationMethod="Online",
        )
        patient_user_id = self.patient_user.pk

        self.patient.delete()

        self.assertFalse(MedicalHistoryEntry.objects.filter(pk=entry.pk).exists())
        self.assertFalse(Diagnosis.objects.filter(pk=entry.pk).exists())
        self.assertFalse(Consent.objects.filter(pk=consent.pk).exists())
        self.assertTrue(User.objects.filter(pk=patient_user_id).exists())
