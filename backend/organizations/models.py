from django.db import models
from accounts.models import Provider

class Organization(models.Model):
    """
    Represents ORGANIZATION relation
    """
    orgName = models.CharField(max_length=255)
    phoneNumber = models.CharField(max_length=20)
    referralForm = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.orgName}"

class OrganizationAddress(models.Model):
    """
    Represents ORGANIZATION_ADDRESS relation with a N:1 relationship with ORGANIZATION
    """
    address = models.CharField(max_length=255)
    organization = models.ForeignKey(Organization,
                                     on_delete=models.CASCADE, related_name="addresses")

    class Meta:
        """
        Added constraints where each 'address' is a part of its primary key 
        (uniqueness for org. address)
        """
        constraints = [
            models.UniqueConstraint(fields=["organization", "address"],
                                    name="unique_address_per_organization")
        ]

class WorksFor(models.Model):
    """
    Represents WORKS_FOR relation for the provider to organization N:M relationship
    """
    organization = models.ForeignKey(Organization,
                                     on_delete=models.CASCADE, related_name="employees")
    provider = models.ForeignKey(Provider,
                                 on_delete=models.CASCADE, related_name="workplaces")

    class Meta:
        """
        Added constraints where each 'provider' matches with an 'organization' once
        """
        constraints = [
            models.UniqueConstraint(fields=["organization", "provider"],
                                    name="provider_to_organization")
        ]

    def __str__(self):
        return f"{self.organization} {self.provider}"