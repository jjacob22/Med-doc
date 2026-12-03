from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from entries.models import Consent, Diagnosis, MedicalHistoryEntry

from .models import (
    Allergy,
    EmergencyContact,
    Insurance,
    Patient,
    Provider,
    ProviderSpecialty,
    SystemAdmin,
    User,
)


class AccountConstraintTests(TestCase):
    """Verify account/profile uniqueness and the schema's cascade relationships."""

    def create_user(self, username, email):
        return User.objects.create_user(
            username=username,
            email=email,
            password="test-password",
            phoneNumber="403-555-0000",
        )

    def create_patient(self, username, email, healthcare_number):
        user = self.create_user(username, email)
        return Patient.objects.create(
            user=user,
            healthcareNumber=healthcare_number,
            dob="1990-01-01",
            address="Test address",
        )

    def test_user_email_must_be_unique(self):
        self.create_user("first", "same@example.test")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_user("second", "same@example.test")

    def test_user_username_must_be_unique(self):
        self.create_user("same-username", "first@example.test")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_user("same-username", "second@example.test")

    def test_create_patient_profile(self):
        patient = self.create_patient("patient", "patient@example.test", "123456789")

        self.assertEqual(patient.user.patient, patient)

    def test_patient_profile_user_is_one_to_one(self):
        user = self.create_user("patient", "patient@example.test")
        Patient.objects.create(
            user=user,
            healthcareNumber="123456789",
            dob="1990-01-01",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Patient.objects.create(
                user=user,
                healthcareNumber="987654321",
                dob="1991-01-01",
            )

    def test_provider_and_system_admin_profiles_are_one_to_one(self):
        provider_user = self.create_user("provider", "provider@example.test")
        Provider.objects.create(
            user=provider_user,
            type="Physician",
            licenceNo="LIC-001",
        )
        admin_user = self.create_user("admin", "admin@example.test")
        SystemAdmin.objects.create(user=admin_user, accessLevel="standard")

        with self.assertRaises(IntegrityError), transaction.atomic():
            Provider.objects.create(
                user=provider_user,
                type="Specialist",
                licenceNo="LIC-002",
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            SystemAdmin.objects.create(user=admin_user, accessLevel="standard")

    def test_patient_healthcare_number_must_be_unique(self):
        self.create_patient("first", "first@example.test", "123456789")
        second_user = self.create_user("second", "second@example.test")

        with self.assertRaises(IntegrityError), transaction.atomic():
            Patient.objects.create(
                user=second_user,
                healthcareNumber="123456789",
                dob="1990-01-01",
                address="Another address",
            )

    def test_patient_contact_and_allergen_composite_keys_are_unique(self):
        patient = self.create_patient("patient", "patient@example.test", "123456789")
        EmergencyContact.objects.create(
            patient=patient,
            phoneNumber="403-555-0001",
            firstName="Test",
            lastName="Contact",
            relationship="Friend",
        )
        Allergy.objects.create(patient=patient, allergen="Peanuts", severity="Moderate")

        with self.assertRaises(IntegrityError), transaction.atomic():
            EmergencyContact.objects.create(
                patient=patient,
                phoneNumber="403-555-0001",
                firstName="Duplicate",
                lastName="Contact",
                relationship="Friend",
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Allergy.objects.create(
                patient=patient,
                allergen="Peanuts",
                severity="Severe",
            )

    def test_provider_specialty_must_be_unique_per_provider(self):
        user = self.create_user("provider", "provider@example.test")
        provider = Provider.objects.create(
            user=user,
            type="Physician",
            licenceNo="LIC-001",
        )
        ProviderSpecialty.objects.create(provider=provider, specialty="Primary Care")

        with self.assertRaises(IntegrityError), transaction.atomic():
            ProviderSpecialty.objects.create(
                provider=provider,
                specialty="Primary Care",
            )

    def test_deleting_user_cascades_to_patient_and_patient_children(self):
        patient = self.create_patient("patient", "patient@example.test", "123456789")
        EmergencyContact.objects.create(
            patient=patient,
            phoneNumber="403-555-0001",
            firstName="Test",
            lastName="Contact",
            relationship="Friend",
        )
        Allergy.objects.create(patient=patient, allergen="Peanuts", severity="Moderate")
        Insurance.objects.create(
            patient=patient,
            policyContract="POLICY-001",
            plan="Test plan",
            status="Active",
        )
        user_id = patient.user_id

        User.objects.get(pk=user_id).delete()

        self.assertFalse(Patient.objects.filter(pk=user_id).exists())
        self.assertFalse(EmergencyContact.objects.filter(patient_id=user_id).exists())
        self.assertFalse(Allergy.objects.filter(patient_id=user_id).exists())
        self.assertFalse(Insurance.objects.filter(patient_id=user_id).exists())

    def test_deleting_provider_and_system_admin_users_cascades_to_profiles(self):
        provider_user = self.create_user("provider", "provider@example.test")
        provider = Provider.objects.create(
            user=provider_user,
            type="Physician",
            licenceNo="LIC-001",
        )
        specialty = ProviderSpecialty.objects.create(
            provider=provider,
            specialty="Primary Care",
        )
        admin_user = self.create_user("admin", "admin@example.test")
        SystemAdmin.objects.create(user=admin_user, accessLevel="standard")

        provider_user.delete()
        admin_user.delete()

        self.assertFalse(Provider.objects.filter(pk=provider.pk).exists())
        self.assertFalse(ProviderSpecialty.objects.filter(pk=specialty.pk).exists())
        self.assertFalse(SystemAdmin.objects.filter(user_id=admin_user.pk).exists())


class RBACAndConsentPermissionTests(TestCase):
    """Verify server-side role guards and active-consent enforcement across views."""

    def setUp(self):
        self.today = timezone.localdate()
        self.password = "test-password-123"

        self.patient_user = User.objects.create_user(
            username="rbac-patient",
            email="rbac-patient@example.test",
            password=self.password,
            phoneNumber="403-555-1001",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="323456789",
            dob=date(1992, 5, 10),
            address="123 Test St",
        )

        self.other_patient_user = User.objects.create_user(
            username="rbac-other-patient",
            email="rbac-other-patient@example.test",
            password=self.password,
            phoneNumber="403-555-1002",
        )
        self.other_patient = Patient.objects.create(
            user=self.other_patient_user,
            healthcareNumber="423456789",
            dob=date(1988, 3, 15),
            address="456 Test St",
        )

        self.provider_user = User.objects.create_user(
            username="rbac-provider",
            email="rbac-provider@example.test",
            password=self.password,
            phoneNumber="403-555-2001",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Physician",
            licenceNo="LIC-RBAC-1",
        )

        self.entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Annual Checkup Diagnosis",
            entryType=MedicalHistoryEntry.EntryType.DIAGNOSIS,
        )
        Diagnosis.objects.create(
            medicalHistoryEntry=self.entry,
            diagnosisCode="J00",
            description="Mild cold",
            diagnosisDate=self.today,
        )

    def test_patient_required_routes_block_providers_and_allow_patients(self):
        patient_urls = [
            reverse("accounts:settingsPatient"),
            reverse("accounts:addAllergy"),
            reverse("accounts:medicalHistory"),
        ]

        self.client.force_login(self.provider_user)
        for url in patient_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403, f"Expected 403 for provider on {url}")

        self.client.force_login(self.patient_user)
        for url in patient_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Expected 200 for patient on {url}")

    def test_patient_cannot_view_another_patients_medical_entry(self):
        self.client.force_login(self.other_patient_user)
        response = self.client.get(reverse("accounts:medicalEntry", args=[self.entry.pk]))
        self.assertEqual(response.status_code, 403)

    def test_provider_required_routes_block_patients_and_allow_providers(self):
        provider_urls = [
            reverse("accounts:viewPatients"),
            reverse("accounts:settingsProvider"),
            reverse("accounts:addSpecialty"),
        ]

        self.client.force_login(self.patient_user)
        for url in provider_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403, f"Expected 403 for patient on {url}")

        self.client.force_login(self.provider_user)
        for url in provider_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Expected 200 for provider on {url}")

    def test_active_consent_required_routes_enforce_role_consent_and_auto_expiry(self):
        consent_urls = [
            reverse("accounts:viewPatient", args=[self.patient.pk]),
            reverse("accounts:addDiagnosis", args=[self.patient.pk]),
            reverse("accounts:medicalEntryProvider", args=[self.entry.pk]),
            reverse("accounts:editDiagnosis", args=[self.entry.pk]),
        ]

        # Patient role blocked
        self.client.force_login(self.patient_user)
        for url in consent_urls:
            self.assertEqual(self.client.get(url).status_code, 403)

        # Provider with no consent blocked
        self.client.force_login(self.provider_user)
        for url in consent_urls:
            self.assertEqual(self.client.get(url).status_code, 403)

        # Provider with overdue consent blocked and DB row marked expired
        overdue = Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today - timedelta(days=10),
            endDate=self.today - timedelta(days=1),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        for url in consent_urls:
            self.assertEqual(self.client.get(url).status_code, 403)
        overdue.refresh_from_db()
        self.assertEqual(overdue.status, Consent.Status.EXPIRED)

        # Provider with active consent allowed
        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today,
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )
        for url in consent_urls:
            self.assertEqual(self.client.get(url).status_code, 200)

