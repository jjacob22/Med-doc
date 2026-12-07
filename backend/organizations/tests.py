from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import Patient, Provider, SystemAdmin, User
from .models import Organization, OrganizationAddress, WorksFor


class OrganizationRelationshipTests(TestCase):
    """Verify organization relationship uniqueness and deletion behavior."""

    def setUp(self):
        self.organization = Organization.objects.create(
            orgName="Test Clinic",
            phoneNumber="403-555-0100",
        )
        user = User.objects.create_user(
            username="provider",
            email="provider@example.test",
            password="test-password",
        )
        self.provider = Provider.objects.create(
            user=user,
            type="Physician",
            licenceNo="LIC-001",
        )

    def test_organization_address_must_be_unique_per_organization(self):
        OrganizationAddress.objects.create(
            organization=self.organization,
            address="1 Test Street",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            OrganizationAddress.objects.create(
                organization=self.organization,
                address="1 Test Street",
            )

    def test_provider_can_only_have_one_link_to_same_organization(self):
        WorksFor.objects.create(
            organization=self.organization,
            provider=self.provider,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            WorksFor.objects.create(
                organization=self.organization,
                provider=self.provider,
            )

    def test_deleting_organization_cascades_to_addresses_and_employment_links(self):
        address = OrganizationAddress.objects.create(
            organization=self.organization,
            address="1 Test Street",
        )
        employment = WorksFor.objects.create(
            organization=self.organization,
            provider=self.provider,
        )
        organization_id = self.organization.pk

        self.organization.delete()

        self.assertFalse(
            OrganizationAddress.objects.filter(pk=address.pk).exists()
        )
        self.assertFalse(WorksFor.objects.filter(pk=employment.pk).exists())
        self.assertFalse(Organization.objects.filter(pk=organization_id).exists())

    def test_deleting_provider_cascades_to_employment_links(self):
        employment = WorksFor.objects.create(
            organization=self.organization,
            provider=self.provider,
        )

        self.provider.user.delete()

        self.assertFalse(WorksFor.objects.filter(pk=employment.pk).exists())


class OrganizationViewRBACTests(TestCase):
    """Verify HTTP status codes and role guards across patient and provider organization routes."""

    def setUp(self):
        self.organization = Organization.objects.create(
            orgName="Riverdale Clinic",
            phoneNumber="403-555-0200",
        )
        self.other_organization = Organization.objects.create(
            orgName="Mountain View Hospital",
            phoneNumber="403-555-0300",
        )

        self.patient_user = User.objects.create_user(
            username="org-patient",
            email="org-patient@example.test",
            password="test-password",
            phoneNumber="403-555-1001",
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            healthcareNumber="111222333",
            dob=date(1990, 1, 1),
            address="100 Patient Way",
        )

        self.provider_user = User.objects.create_user(
            username="org-provider",
            email="org-provider@example.test",
            password="test-password",
            first_name="Alex",
            last_name="Rivera",
            phoneNumber="403-555-2001",
        )
        self.provider = Provider.objects.create(
            user=self.provider_user,
            type="Physician",
            licenceNo="LIC-ORG-1",
        )

        self.admin_user = User.objects.create_user(
            username="org-admin",
            email="org-admin@example.test",
            password="test-password",
            phoneNumber="403-555-3001",
        )
        SystemAdmin.objects.create(user=self.admin_user, accessLevel="standard")

    def test_patient_organization_routes_allow_patients_and_block_other_roles(self):
        list_url = reverse("accounts:viewOrganizations")
        detail_url = reverse("accounts:viewOrganization", args=[self.organization.pk])

        for actor in (self.provider_user, self.admin_user):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(list_url).status_code, 403)
            self.assertEqual(self.client.get(detail_url).status_code, 403)

        self.client.force_login(self.patient_user)
        resp_list = self.client.get(list_url)
        self.assertEqual(resp_list.status_code, 200)
        self.assertEqual(resp_list.context["organizations"].count(), 2)

        resp_search = self.client.get(list_url, {"q": "Riverdale"})
        self.assertEqual(resp_search.status_code, 200)
        self.assertEqual(list(resp_search.context["organizations"]), [self.organization])

        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_provider_organization_routes_allow_providers_and_block_other_roles(self):
        list_url = reverse("accounts:providerViewOrganizations")
        detail_url = reverse("accounts:providerViewOrganization", args=[self.organization.pk])

        for actor in (self.patient_user, self.admin_user):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(list_url).status_code, 403)
            self.assertEqual(self.client.get(detail_url).status_code, 403)

        self.client.force_login(self.provider_user)
        resp_list = self.client.get(list_url)
        self.assertEqual(resp_list.status_code, 200)
        self.assertEqual(resp_list.context["organizations"].count(), 2)

        resp_search = self.client.get(list_url, {"q": "Mountain"})
        self.assertEqual(resp_search.status_code, 200)
        self.assertEqual(list(resp_search.context["organizations"]), [self.other_organization])

        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_provider_add_and_leave_organization_rbac_and_persistence(self):
        add_url = reverse("accounts:addOrganization", args=[self.organization.pk])

        for actor in (self.patient_user, self.admin_user):
            self.client.force_login(actor)
            self.assertEqual(self.client.post(add_url).status_code, 403)
        self.assertFalse(
            WorksFor.objects.filter(provider=self.provider, organization=self.organization).exists()
        )

        self.client.force_login(self.provider_user)
        resp_add = self.client.post(add_url)
        self.assertEqual(resp_add.status_code, 302)
        membership = WorksFor.objects.get(provider=self.provider, organization=self.organization)

        leave_url = reverse("accounts:leaveOrganization", args=[membership.pk])

        for actor in (self.patient_user, self.admin_user):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(leave_url).status_code, 403)
            self.assertEqual(self.client.post(leave_url).status_code, 403)
        self.assertTrue(WorksFor.objects.filter(pk=membership.pk).exists())

        self.client.force_login(self.provider_user)
        self.assertEqual(self.client.get(leave_url).status_code, 200)
        resp_leave = self.client.post(leave_url)
        self.assertEqual(resp_leave.status_code, 302)
        self.assertFalse(WorksFor.objects.filter(pk=membership.pk).exists())
