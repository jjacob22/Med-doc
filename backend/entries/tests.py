from datetime import date, timedelta

from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Allergy, Patient, Provider, User
from .models import (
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
from .services import (
    add_patient_allergy,
    create_consent_request,
    create_referral_request,
    delete_patient_allergy,
    expire_stale_consents,
    get_active_consents,
    get_imaging_content_type,
    has_active_consent,
    update_patient_allergy,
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

    def test_deleting_entry_cascades_to_each_medical_history_subtype(self):
        diagnosis_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Diagnosis",
            entryType=MedicalHistoryEntry.EntryType.DIAGNOSIS,
        )
        diagnosis = Diagnosis.objects.create(
            medicalHistoryEntry=diagnosis_entry,
            diagnosisCode="A00",
            description="Test diagnosis",
            diagnosisDate=date(2025, 1, 1),
        )

        note_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Clinical note",
            entryType=MedicalHistoryEntry.EntryType.CLINICALNOTE,
        )
        note = ClinicalNote.objects.create(
            medicalHistoryEntry=note_entry,
            date=date(2025, 1, 1),
            noteType="Visit",
            description="Test note",
        )

        medication_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Medication",
            entryType=MedicalHistoryEntry.EntryType.MEDICATION,
        )
        medication = MedicationHistory.objects.create(
            medicalHistoryEntry=medication_entry,
            medicationName="Test medication",
            prescriptionDosage="10 mg",
            startDate=date(2025, 1, 1),
            frequency="Daily",
        )

        text_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Text lab",
            entryType=MedicalHistoryEntry.EntryType.LABRESULT,
        )
        text_lab = LabResult.objects.create(
            medicalHistoryEntry=text_entry,
            testDate=date(2025, 1, 1),
            testName="Text test",
            labType=LabResult.LabType.TEXT,
        )
        text_result = TextResult.objects.create(labResult=text_lab, rawText="Test result")

        image_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Image lab",
            entryType=MedicalHistoryEntry.EntryType.LABRESULT,
        )
        image_lab = LabResult.objects.create(
            medicalHistoryEntry=image_entry,
            testDate=date(2025, 1, 1),
            testName="Image test",
            labType=LabResult.LabType.IMAGING,
        )
        image_result = Imaging.objects.create(
            labResult=image_lab,
            imageData="test-image.jpg",
        )

        AccessTo.objects.create(medicalHistory=diagnosis_entry, provider=self.provider)
        WritesTo.objects.create(
            medicalHistory=diagnosis_entry,
            provider=self.provider,
            changesMade="Created test record",
        )
        entries = (
            diagnosis_entry,
            note_entry,
            medication_entry,
            text_entry,
            image_entry,
        )

        for entry in entries:
            entry.delete()

        self.assertFalse(Diagnosis.objects.filter(pk=diagnosis.pk).exists())
        self.assertFalse(ClinicalNote.objects.filter(pk=note.pk).exists())
        self.assertFalse(MedicationHistory.objects.filter(pk=medication.pk).exists())
        self.assertFalse(LabResult.objects.filter(pk__in=[text_lab.pk, image_lab.pk]).exists())
        self.assertFalse(TextResult.objects.filter(pk=text_result.pk).exists())
        self.assertFalse(Imaging.objects.filter(pk=image_result.pk).exists())
        self.assertFalse(AccessTo.objects.filter(medicalHistory=diagnosis_entry.pk).exists())
        self.assertFalse(WritesTo.objects.filter(medicalHistory=diagnosis_entry.pk).exists())

    def test_deleting_provider_cascades_to_consent_and_audit_rows(self):
        entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Diagnosis",
            entryType=MedicalHistoryEntry.EntryType.DIAGNOSIS,
        )
        consent = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=date(2025, 1, 1),
            confirmationMethod="Online",
        )
        access = AccessTo.objects.create(medicalHistory=entry, provider=self.provider)
        write = WritesTo.objects.create(
            medicalHistory=entry,
            provider=self.provider,
            changesMade="Created test record",
        )
        provider_id = self.provider.pk

        self.provider_user.delete()

        self.assertFalse(Consent.objects.filter(pk=consent.pk).exists())
        self.assertFalse(AccessTo.objects.filter(pk=access.pk).exists())
        self.assertFalse(WritesTo.objects.filter(pk=write.pk).exists())
        self.assertFalse(Provider.objects.filter(pk=provider_id).exists())


class ConsentServiceTests(TestCase):
    """Verify automatic DB-level consent expiration and active-consent evaluation."""

    def setUp(self):
        self.today = timezone.localdate()
        self.patient_user = User.objects.create_user(
            username="consent-patient",
            email="consent-patient@example.test",
            password="test-password",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="223456789",
            dob=date(1990, 1, 1),
        )
        self.provider_user = User.objects.create_user(
            username="consent-provider",
            email="consent-provider@example.test",
            password="test-password",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Physician",
            licenceNo="LIC-CONSENT-1",
        )

    def test_expire_stale_consents_updates_only_overdue_active_rows(self):
        overdue = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=10),
            endDate=self.today - timedelta(days=1),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        open_ended = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=5),
            endDate=None,
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        current = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=5),
            endDate=self.today,
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        revoked = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=10),
            endDate=self.today - timedelta(days=2),
            status=Consent.Status.REVOKED,
            confirmationMethod="Online",
        )

        updated = expire_stale_consents(patient=self.patient, today=self.today)

        self.assertEqual(updated, 1)
        overdue.refresh_from_db()
        open_ended.refresh_from_db()
        current.refresh_from_db()
        revoked.refresh_from_db()
        self.assertEqual(overdue.status, Consent.Status.EXPIRED)
        self.assertEqual(open_ended.status, Consent.Status.ACTIVE)
        self.assertEqual(current.status, Consent.Status.ACTIVE)
        self.assertEqual(revoked.status, Consent.Status.REVOKED)

    def test_has_active_consent_respects_dates_revocation_and_auto_expiry(self):
        overdue = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=10),
            endDate=self.today - timedelta(days=1),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        self.assertFalse(has_active_consent(self.provider, self.patient, today=self.today))
        overdue.refresh_from_db()
        self.assertEqual(overdue.status, Consent.Status.EXPIRED)

        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today + timedelta(days=1),
            endDate=self.today + timedelta(days=10),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        self.assertFalse(has_active_consent(self.provider, self.patient, today=self.today))

        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=1),
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.REVOKED,
            confirmationMethod="Online",
        )
        self.assertFalse(has_active_consent(self.provider, self.patient, today=self.today))

        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today,
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        self.assertTrue(has_active_consent(self.provider, self.patient, today=self.today))

    def test_get_active_consents_auto_expires_and_filters_by_scope(self):
        overdue = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=10),
            endDate=self.today - timedelta(days=1),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today + timedelta(days=1),
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=2),
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.REVOKED,
            confirmationMethod="Online",
        )
        valid = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today,
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )

        provider_consents = list(get_active_consents(provider=self.provider, today=self.today))
        patient_consents = list(get_active_consents(patient=self.patient, today=self.today))

        self.assertEqual(provider_consents, [valid])
        self.assertEqual(patient_consents, [valid])
        overdue.refresh_from_db()
        self.assertEqual(overdue.status, Consent.Status.EXPIRED)


class ProviderWorkflowServiceTests(TestCase):
    """Verify consent requests, referral requests, and audited allergy services."""

    def setUp(self):
        self.today = timezone.localdate()
        self.patient_user = User.objects.create_user(
            username="svc-patient",
            email="svc-patient@example.test",
            password="test-password",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="823456789",
            dob=date(1992, 7, 7),
        )
        self.provider_user = User.objects.create_user(
            username="svc-provider",
            email="svc-provider@example.test",
            password="test-password",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Physician",
            licenceNo="LIC-SVC-1",
        )
        self.specialist_user = User.objects.create_user(
            username="svc-specialist",
            email="svc-specialist@example.test",
            password="test-password",
        )
        self.specialist = Provider.objects.create(
            user=self.specialist_user,
            type="Specialist",
            licenceNo="LIC-SVC-2",
        )

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_create_consent_request_sends_email_and_skips_if_active(self):
        sent, _ = create_consent_request(
            provider=self.provider,
            patient=self.patient,
            reason="Need to review lab history",
            requested_end_date=self.today + timedelta(days=30),
        )
        self.assertTrue(sent)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.patient_user.email])

        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today,
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        sent_again, _ = create_consent_request(
            provider=self.provider,
            patient=self.patient,
            reason="Duplicate",
        )
        self.assertFalse(sent_again)
        self.assertEqual(len(mail.outbox), 1)

    def test_create_referral_request_and_allergy_crud_audit_trail(self):
        entry = create_referral_request(
            patient=self.patient,
            provider=self.provider,
            referred_provider=self.specialist,
            specialty="Cardiology",
            urgency="urgent",
            reason="Persistent palpitations",
        )
        self.assertEqual(entry.entryType, MedicalHistoryEntry.EntryType.CLINICALNOTE)
        self.assertEqual(entry.clinical_note.noteType, "Referral Request")
        self.assertTrue(WritesTo.objects.filter(medicalHistory=entry, provider=self.provider).exists())
        self.assertTrue(AccessTo.objects.filter(medicalHistory=entry, provider=self.provider).exists())

        allergy = add_patient_allergy(
            patient=self.patient,
            provider=self.provider,
            allergen="Penicillin",
            severity="Severe",
        )
        self.assertEqual(Allergy.objects.count(), 1)
        self.assertTrue(WritesTo.objects.filter(provider=self.provider, changesMade__icontains="Penicillin").exists())

        update_patient_allergy(
            allergy=allergy,
            provider=self.provider,
            allergen="Amoxicillin",
            severity="Moderate",
        )
        allergy.refresh_from_db()
        self.assertEqual(allergy.allergen, "Amoxicillin")
        self.assertTrue(WritesTo.objects.filter(provider=self.provider, changesMade__icontains="Amoxicillin").exists())

        delete_patient_allergy(allergy=allergy, provider=self.provider)
        self.assertEqual(Allergy.objects.count(), 0)
        self.assertTrue(WritesTo.objects.filter(provider=self.provider, changesMade__icontains="Deleted allergy").exists())

    def test_get_imaging_content_type_maps_supported_extensions(self):
        entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Imaging CT",
            entryType=MedicalHistoryEntry.EntryType.LABRESULT,
        )
        lab = LabResult.objects.create(
            medicalHistoryEntry=entry,
            testDate=self.today,
            testName="CT",
            labType=LabResult.LabType.IMAGING,
        )
        cases = [
            ("scan.pdf", "application/pdf"),
            ("scan.png", "image/png"),
            ("scan.jpg", "image/jpeg"),
            ("scan.JPEG", "image/jpeg"),
            ("scan.bin", "application/octet-stream"),
        ]
        for filename, expected_mime in cases:
            imaging = Imaging(labResult=lab, imageData=filename)
            self.assertEqual(get_imaging_content_type(imaging), expected_mime)

    def test_allergy_crud_services_each_create_writes_to_and_access_to_audits(self):
        initial_writes = WritesTo.objects.count()
        initial_access = AccessTo.objects.count()

        allergy = add_patient_allergy(
            patient=self.patient,
            provider=self.provider,
            allergen="Latex",
            severity="High",
        )
        self.assertEqual(WritesTo.objects.count(), initial_writes + 1)
        self.assertEqual(AccessTo.objects.count(), initial_access + 1)

        update_patient_allergy(
            allergy=allergy,
            provider=self.provider,
            allergen="Natural Rubber Latex",
            severity="Severe",
        )
        self.assertEqual(WritesTo.objects.count(), initial_writes + 2)
        self.assertEqual(AccessTo.objects.count(), initial_access + 2)

        delete_patient_allergy(allergy=allergy, provider=self.provider)
        self.assertEqual(WritesTo.objects.count(), initial_writes + 3)
        self.assertEqual(AccessTo.objects.count(), initial_access + 3)
        self.assertEqual(
            ClinicalNote.objects.filter(
                medicalHistoryEntry__patient=self.patient,
                noteType="Allergy Update",
            ).count(),
            3,
        )


