from django.db import IntegrityError, transaction
from django.test import TestCase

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
