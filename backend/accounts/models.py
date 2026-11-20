from django.db import models
from django.contrib.auth.models import AbstractUser

# database tables for user profiles and associated relations
# primary keys are automatically generated as 'id'

# User superclass
class User(AbstractUser):
    """
    Represents the USER relation
    """
    # firstName, lastName, password in default AbstractUser

    middleInitial = models.CharField(max_length=1, blank=True)
    phoneNumber = models.CharField(max_length=20)
    email = models.EmailField(unique=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

# Patient subclass
class Patient(models.Model):
    """
    Represents the PATIENT relation with a one-to-one relationship with its superclass USER
    """
    healthcareNumber = models.CharField(max_length=9, unique=True)
    dob = models.DateField()
    address = models.CharField(max_length=255, blank=True)

    user = models.OneToOneField(User, on_delete=models.CASCADE,
                                primary_key=True, related_name="patient")

    def __str__(self):
        return f"{self.user} {self.healthcareNumber}"

class EmergencyContact(models.Model):
    """
    Represents EMERGENCY_CONTACT relation with a N:1 relationship with PATIENT
    """
    phoneNumber = models.CharField(max_length=20)
    firstName = models.CharField(max_length=50)
    middleInitial = models.CharField(max_length=1, blank=True)
    lastName = models.CharField(max_length=50)
    relationship = models.CharField(max_length=255)

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="contacts")

    class Meta:
        """
        Added constraints where 'phoneNumber' is a part of its primary key (uniqueness per contact)
        """
        constraints = [
            models.UniqueConstraint(
                fields=["patient", "phoneNumber"], name="unique_contact_per_patient")
        ]
  
class Insurance(models.Model):
    """
    Represents INSURANCE relation with a N:1 relationship to PATIENT
    """
    policyContract = models.CharField(max_length=255)
    plan = models.CharField(max_length=255)
    status = models.CharField(max_length=255)

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='insurances')

class Allergy(models.Model):
    """
    Represents ALLERGY relation as a N:1 relationship to PATIENT
    """
    allergen = models.CharField(max_length=255)
    severity = models.CharField(max_length=255)

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='allergens')

    class Meta:
        """
        Constraints added to treat 'allergen' as part of its primary key (uniqueness per allergy)
        """
        constraints = [
            models.UniqueConstraint(fields=["patient", "allergen"],
                                    name="unique_allergy_per_patient")
        ]


# Provider subclass
class Provider(models.Model):
    """
    Represents the PROVIDER relation with a 1:1 relationship with its superclass USER
    """
    type = models.CharField(max_length=99)
    licenceNo = models.CharField(max_length=50)

    user = models.OneToOneField(User, on_delete=models.CASCADE,
                                primary_key=True, related_name='provider')

    def __str__(self):
        return f"{self.user} {self.licenceNo}"

class ProviderSpecialty(models.Model):
    """
    Represents the PROVIDER_SPECIALTY relation with a N:1 relationshipp with PROVIDER
    """
    specialty = models.CharField(max_length=99)

    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name="specialties")

    class Meta:
        """
        Added constraints where each 'specialty' is a part of its primary key 
        (uniqueness for specialty)
        """
        constraints = [
            models.UniqueConstraint(fields=["provider", "specialty"], 
                                    name="unique_specialty_per_provider")
        ]


# System admin subclass
class SystemAdmin(models.Model):
    """
    Represents the SYSTEM_ADMIN relation with a 1:1 relationship with its superclass USER
    """
    accessLevel = models.CharField(max_length=9)

    user = models.OneToOneField(User, on_delete=models.CASCADE,
                                primary_key=True, related_name="system_admin")

    def __str__(self):
        return f"{self.user} {self.accessLevel}"
