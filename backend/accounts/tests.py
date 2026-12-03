import tempfile
from datetime import date, timedelta

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from entries.models import AccessTo, ClinicalNote, Consent, Diagnosis, Imaging, LabResult, MedicalHistoryEntry, MedicationHistory, TextResult, WritesTo

from .forms import ImagingForm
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


class ImagingUploadAndAccessTests(TestCase):
    """Verify PDF/PNG/JPEG upload validation, atomic persistence, and viewer RBAC."""

    def setUp(self):
        self.today = timezone.localdate()
        self.patient_user = User.objects.create_user(
            username="img-patient",
            email="img-patient@example.test",
            password="test-password",
            phoneNumber="403-555-3001",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="523456789",
            dob=date(1991, 2, 2),
            address="100 Main St",
        )
        self.other_patient_user = User.objects.create_user(
            username="img-other-patient",
            email="img-other-patient@example.test",
            password="test-password",
            phoneNumber="403-555-3002",
        )
        self.other_patient = Patient.objects.create(
            user=self.other_patient_user,
            healthcareNumber="623456789",
            dob=date(1993, 4, 4),
            address="200 Main St",
        )
        self.provider_user = User.objects.create_user(
            username="img-provider",
            email="img-provider@example.test",
            password="test-password",
            phoneNumber="403-555-4001",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Radiologist",
            licenceNo="LIC-IMG-1",
        )
        self.unconsented_provider_user = User.objects.create_user(
            username="img-other-provider",
            email="img-other-provider@example.test",
            password="test-password",
            phoneNumber="403-555-4002",
        )
        self.unconsented_provider = Provider.objects.create(
            user=self.unconsented_provider_user,
            type="Physician",
            licenceNo="LIC-IMG-2",
        )
        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today,
            endDate=self.today + timedelta(days=5),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )

    def test_imaging_form_accepts_pdf_png_jpeg_and_rejects_unsupported(self):
        valid_files = [
            SimpleUploadedFile("scan.pdf", b"%PDF-1.4\n%fake", content_type="application/pdf"),
            SimpleUploadedFile("scan.png", b"\x89PNG\r\n\x1a\nfake", content_type="image/png"),
            SimpleUploadedFile("scan.jpeg", b"\xff\xd8\xff\xe0fake", content_type="image/jpeg"),
        ]
        for uploaded in valid_files:
            form = ImagingForm(data={}, files={"imageData": uploaded})
            self.assertTrue(form.is_valid(), form.errors)

        invalid_files = [
            SimpleUploadedFile("notes.txt", b"plain text", content_type="text/plain"),
            SimpleUploadedFile("spoof.jpg", b"not really a jpeg", content_type="image/jpeg"),
        ]
        for uploaded in invalid_files:
            form = ImagingForm(data={}, files={"imageData": uploaded})
            self.assertFalse(form.is_valid())
            self.assertIn("imageData", form.errors)

    def test_add_imaging_and_authorized_file_viewer(self):
        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                self.client.force_login(self.provider_user)
                pdf_file = SimpleUploadedFile(
                    "chest_xray.pdf",
                    b"%PDF-1.4\n%test-pdf",
                    content_type="application/pdf",
                )
                response = self.client.post(
                    reverse("accounts:addImaging", args=[self.patient.pk]),
                    data={
                        "title": "Chest X-Ray",
                        "testName": "Chest X-Ray PA",
                        "testDate": self.today.isoformat(),
                        "changesMade": "Uploaded chest x-ray PDF",
                        "imageData": pdf_file,
                    },
                )
                self.assertEqual(response.status_code, 302)

                imaging = Imaging.objects.get()
                self.assertEqual(imaging.labResult.labType, LabResult.LabType.IMAGING)
                self.assertTrue(
                    WritesTo.objects.filter(
                        medicalHistory=imaging.labResult.medicalHistoryEntry,
                        provider=self.provider,
                    ).exists()
                )
                self.assertTrue(
                    AccessTo.objects.filter(
                        medicalHistory=imaging.labResult.medicalHistoryEntry,
                        provider=self.provider,
                    ).exists()
                )

                open_url = reverse("accounts:openImagingFile", args=[imaging.pk])

                # Consented provider -> 200 PDF
                provider_open = self.client.get(open_url)
                self.assertEqual(provider_open.status_code, 200)
                self.assertEqual(provider_open["Content-Type"], "application/pdf")
                self.assertTrue(provider_open.content.startswith(b"%PDF-1.4"))

                # Owning patient -> 200 PDF
                self.client.force_login(self.patient_user)
                patient_open = self.client.get(open_url)
                self.assertEqual(patient_open.status_code, 200)
                self.assertEqual(patient_open["Content-Type"], "application/pdf")
                self.assertTrue(patient_open.content.startswith(b"%PDF-1.4"))

                # Other patient -> 403
                self.client.force_login(self.other_patient_user)
                self.assertEqual(self.client.get(open_url).status_code, 403)

                # Unconsented provider -> 403
                self.client.force_login(self.unconsented_provider_user)
                self.assertEqual(self.client.get(open_url).status_code, 403)


class PatientSearchAndFilterTests(TestCase):
    """Verify medical history search/type-filter/date-sort and provider directory search."""

    def setUp(self):
        self.today = timezone.localdate()
        self.patient_user = User.objects.create_user(
            username="search-patient",
            email="search-patient@example.test",
            password="test-password",
            phoneNumber="403-555-5001",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="723456789",
            dob=date(1990, 6, 15),
            address="123 Search Rd",
        )
        self.cardio_user = User.objects.create_user(
            username="cardio-doc",
            email="cardio@example.test",
            password="test-password",
            first_name="Alice",
            last_name="Heart",
            phoneNumber="403-555-6001",
        )
        self.cardio = Provider.objects.create(
            user=self.cardio_user,
            type="Specialist",
            licenceNo="LIC-CARDIO-1",
        )
        ProviderSpecialty.objects.create(provider=self.cardio, specialty="Cardiology")

        self.gp_user = User.objects.create_user(
            username="gp-doc",
            email="gp@example.test",
            password="test-password",
            first_name="Bob",
            last_name="Family",
            phoneNumber="403-555-6002",
        )
        self.gp = Provider.objects.create(
            user=self.gp_user,
            type="Physician",
            licenceNo="LIC-GP-2",
        )
        ProviderSpecialty.objects.create(provider=self.gp, specialty="Family Medicine")

        # Create one entry of each type with distinct createdAt dates
        self.diag_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Hypertension Check",
            entryType=MedicalHistoryEntry.EntryType.DIAGNOSIS,
        )
        Diagnosis.objects.create(
            medicalHistoryEntry=self.diag_entry,
            diagnosisCode="I10",
            description="Essential hypertension",
            diagnosisDate=self.today - timedelta(days=30),
        )
        MedicalHistoryEntry.objects.filter(pk=self.diag_entry.pk).update(
            createdAt=self.today - timedelta(days=30)
        )

        self.med_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="BP Prescription",
            entryType=MedicalHistoryEntry.EntryType.MEDICATION,
        )
        MedicationHistory.objects.create(
            medicalHistoryEntry=self.med_entry,
            medicationName="Lisinopril",
            prescriptionDosage="10 mg",
            startDate=self.today - timedelta(days=20),
            frequency="Daily",
        )
        MedicalHistoryEntry.objects.filter(pk=self.med_entry.pk).update(
            createdAt=self.today - timedelta(days=20)
        )

        self.note_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Follow-up Visit",
            entryType=MedicalHistoryEntry.EntryType.CLINICALNOTE,
        )
        ClinicalNote.objects.create(
            medicalHistoryEntry=self.note_entry,
            date=self.today - timedelta(days=10),
            noteType="Progress",
            description="Blood pressure improving",
        )
        MedicalHistoryEntry.objects.filter(pk=self.note_entry.pk).update(
            createdAt=self.today - timedelta(days=10)
        )

        self.lab_entry = MedicalHistoryEntry.objects.create(
            patient=self.patient,
            title="Lipid Panel",
            entryType=MedicalHistoryEntry.EntryType.LABRESULT,
        )
        lab = LabResult.objects.create(
            medicalHistoryEntry=self.lab_entry,
            testDate=self.today - timedelta(days=5),
            testName="Cholesterol Screen",
            labType=LabResult.LabType.TEXT,
        )
        TextResult.objects.create(labResult=lab, rawText="LDL normal")
        MedicalHistoryEntry.objects.filter(pk=self.lab_entry.pk).update(
            createdAt=self.today - timedelta(days=5)
        )

    def test_medical_history_search_filter_and_sort(self):
        self.client.force_login(self.patient_user)
        url = reverse("accounts:medicalHistory")

        # Default desc order (newest first)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            [e.pk for e in resp.context["entries"]],
            [self.lab_entry.pk, self.note_entry.pk, self.med_entry.pk, self.diag_entry.pk],
        )

        # Asc order (oldest first)
        resp_asc = self.client.get(url, {"sort": "asc"})
        self.assertEqual(
            [e.pk for e in resp_asc.context["entries"]],
            [self.diag_entry.pk, self.med_entry.pk, self.note_entry.pk, self.lab_entry.pk],
        )

        # Type filtering for all four categories
        for param, expected_pk in [
            ("diagnosis", self.diag_entry.pk),
            ("medication", self.med_entry.pk),
            ("note", self.note_entry.pk),
            ("lab", self.lab_entry.pk),
        ]:
            resp_type = self.client.get(url, {"type": param})
            self.assertEqual([e.pk for e in resp_type.context["entries"]], [expected_pk])

        # Search across subtype fields (medicationName)
        resp_q = self.client.get(url, {"q": "Lisinopril"})
        self.assertEqual([e.pk for e in resp_q.context["entries"]], [self.med_entry.pk])

    def test_provider_directory_search_and_rbac(self):
        url = reverse("accounts:providerDirectory")

        # Provider is blocked (403)
        self.client.force_login(self.gp_user)
        self.assertEqual(self.client.get(url).status_code, 403)

        # Patient can search by name, type, and specialty
        self.client.force_login(self.patient_user)
        resp_all = self.client.get(url)
        self.assertEqual(resp_all.status_code, 200)
        self.assertEqual(resp_all.context["providers"].count(), 2)

        resp_spec = self.client.get(url, {"q": "Cardiology"})
        self.assertEqual(list(resp_spec.context["providers"]), [self.cardio])

        resp_name = self.client.get(url, {"q": "Family"})
        self.assertEqual(list(resp_name.context["providers"]), [self.gp])


class ProviderWorkflowAndAllergyTests(TestCase):
    """Verify provider patient search, consent/referral requests, and audited allergy CRUD."""

    def setUp(self):
        self.today = timezone.localdate()
        self.patient_user = User.objects.create_user(
            username="pw-patient",
            email="pw-patient@example.test",
            password="test-password",
            first_name="Jane",
            last_name="Doe",
            phoneNumber="403-555-7001",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="923456789",
            dob=date(1994, 8, 20),
            address="789 Provider Way",
        )
        self.provider_user = User.objects.create_user(
            username="pw-provider",
            email="pw-provider@example.test",
            password="test-password",
            first_name="Dr",
            last_name="Smith",
            phoneNumber="403-555-8001",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Physician",
            licenceNo="LIC-PW-1",
        )
        self.unconsented_provider_user = User.objects.create_user(
            username="pw-other-provider",
            email="pw-other-provider@example.test",
            password="test-password",
            first_name="Dr",
            last_name="Other",
            phoneNumber="403-555-8002",
        )
        self.unconsented_provider = Provider.objects.create(
            user=self.unconsented_provider_user,
            type="Specialist",
            licenceNo="LIC-PW-2",
        )

    def test_search_patients_and_request_consent_rbac_and_email(self):
        search_url = reverse("accounts:searchPatients")
        consent_req_url = reverse("accounts:requestConsent", args=[self.patient.pk])

        # Patient blocked -> 403
        self.client.force_login(self.patient_user)
        self.assertEqual(self.client.get(search_url).status_code, 403)
        self.assertEqual(self.client.get(consent_req_url).status_code, 403)

        # Provider allowed -> 200 and search by PHN works
        self.client.force_login(self.provider_user)
        resp_search = self.client.get(search_url, {"q": "923456789"})
        self.assertEqual(resp_search.status_code, 200)
        self.assertEqual(list(resp_search.context["patients"]), [self.patient])

        self.assertEqual(self.client.get(consent_req_url).status_code, 200)
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            resp_post = self.client.post(
                consent_req_url,
                data={
                    "reason": "Need chart access for consultation",
                    "requested_end_date": (self.today + timedelta(days=14)).isoformat(),
                },
            )
            self.assertEqual(resp_post.status_code, 302)
            self.assertEqual(len(mail.outbox), 1)
            self.assertEqual(mail.outbox[0].to, [self.patient_user.email])

    def test_referral_and_allergy_crud_require_active_consent_and_write_audit_logs(self):
        referral_url = reverse("accounts:requestReferral", args=[self.patient.pk])
        add_allergy_url = reverse("accounts:providerAddAllergy", args=[self.patient.pk])

        # Unconsented provider blocked -> 403
        self.client.force_login(self.unconsented_provider_user)
        self.assertEqual(self.client.get(referral_url).status_code, 403)
        self.assertEqual(self.client.get(add_allergy_url).status_code, 403)

        # Patient blocked -> 403
        self.client.force_login(self.patient_user)
        self.assertEqual(self.client.get(referral_url).status_code, 403)
        self.assertEqual(self.client.get(add_allergy_url).status_code, 403)

        # Grant consent to self.provider
        Consent.objects.create(
            patient=self.patient,
            provider=self.provider,
            startDate=self.today,
            endDate=self.today + timedelta(days=10),
            status=Consent.Status.ACTIVE,
            confirmationMethod="Online",
        )

        self.client.force_login(self.provider_user)

        # Referral request GET -> 200, POST -> creates clinical note + WritesTo
        self.assertEqual(self.client.get(referral_url).status_code, 200)
        resp_ref = self.client.post(
            referral_url,
            data={
                "referred_provider": self.unconsented_provider.pk,
                "specialty": "Cardiology",
                "urgency": "urgent",
                "reason": "Evaluate chest discomfort",
            },
        )
        self.assertEqual(resp_ref.status_code, 302)
        self.assertTrue(
            WritesTo.objects.filter(
                provider=self.provider,
                changesMade__icontains="Cardiology",
            ).exists()
        )

        # Provider add allergy GET -> 200, POST -> creates Allergy + WritesTo
        self.assertEqual(self.client.get(add_allergy_url).status_code, 200)
        resp_add = self.client.post(
            add_allergy_url,
            data={"allergen": "Sulfa", "severity": "High"},
        )
        self.assertEqual(resp_add.status_code, 302)
        allergy = Allergy.objects.get(patient=self.patient, allergen="Sulfa")

        edit_allergy_url = reverse("accounts:providerEditAllergy", args=[allergy.pk])
        delete_allergy_url = reverse("accounts:providerDeleteAllergy", args=[allergy.pk])

        # Unconsented provider & patient blocked on allergy edit/delete -> 403
        self.client.force_login(self.unconsented_provider_user)
        self.assertEqual(self.client.get(edit_allergy_url).status_code, 403)
        self.assertEqual(self.client.get(delete_allergy_url).status_code, 403)

        self.client.force_login(self.patient_user)
        self.assertEqual(self.client.get(edit_allergy_url).status_code, 403)
        self.assertEqual(self.client.get(delete_allergy_url).status_code, 403)

        # Consented provider edit & delete -> 200 GET, 302 POST, WritesTo logged
        self.client.force_login(self.provider_user)
        self.assertEqual(self.client.get(edit_allergy_url).status_code, 200)
        resp_edit = self.client.post(
            edit_allergy_url,
            data={"allergen": "Sulfonamides", "severity": "Severe"},
        )
        self.assertEqual(resp_edit.status_code, 302)
        allergy.refresh_from_db()
        self.assertEqual(allergy.allergen, "Sulfonamides")

        self.assertEqual(self.client.get(delete_allergy_url).status_code, 200)
        resp_del = self.client.post(delete_allergy_url)
        self.assertEqual(resp_del.status_code, 302)
        self.assertFalse(Allergy.objects.filter(pk=allergy.pk).exists())
        self.assertTrue(
            WritesTo.objects.filter(
                provider=self.provider,
                changesMade__icontains="Deleted allergy: Sulfonamides",
            ).exists()
        )




