from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import Provider, User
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
