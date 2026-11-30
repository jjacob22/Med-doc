from django.db import models
from accounts.models import Patient, Provider

class Consent(models.Model):
    """
    Represents CONSENT relation between a patient and provider
    """
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"
    
    startDate = models.DateField()
    endDate = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=255, choices=Status.choices, default=Status.ACTIVE)
    confirmationMethod = models.CharField(max_length=255)

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='patient_consent')
    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name='provider_consent')

    class Meta:
        # Enforce consent validity in the database, not only in application forms.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(endDate__isnull=True) | models.Q(endDate__gte=models.F("startDate")),
                name="consent_end_date_on_or_after_start",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "revoked", "expired"]),
                name="consent_status_is_valid",
            ),
        ]

    def __str__(self):
        return f"{self.patient} gives {self.provider} consent"

    
class MedicalHistoryEntry(models.Model):
    """
    Represents MEDICAL_HISTORY_ENTRY relation, a weak N:1 relationship to PATIENT
    """
    class EntryType(models.TextChoices):
        DIAGNOSIS = "diagnosis", "Diagnosis"
        LABRESULT = "labResult", "Lab Result"
        CLINICALNOTE = "clinicalNote", "Clinical Note"
        MEDICATION = "medication", "Medication"

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE,
                                    related_name="medical_history")
    title = models.CharField(max_length=255, blank=True)
    entryType = models.CharField(max_length=30, choices=EntryType.choices, null=True)
    createdAt = models.DateField(auto_now_add=True)

    class Meta:
        # Choices are enforced by forms unless a matching database check is added.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(entryType__isnull=True)
                | models.Q(entryType__in=["diagnosis", "labResult", "clinicalNote", "medication"]),
                name="medical_entry_type_is_valid",
            ),
        ]

    def __str__(self):
        return f"{self.patient} {self.title} {self.entryType} {self.createdAt}"


# Subclasses of MEDICAL_HISTORY_ENTRY
class Diagnosis(models.Model):
    diagnosisCode = models.CharField(max_length=20)
    description = models.TextField()
    diagnosisDate = models.DateField()

    medicalHistoryEntry = models.OneToOneField(MedicalHistoryEntry, on_delete=models.CASCADE, primary_key=True,
                                            related_name="diagnosis")

    def __str__(self):
        return f"{self.diagnosisCode}"

class MedicationHistory(models.Model):
    medicationName = models.CharField(max_length=255)
    prescriptionDosage = models.CharField(max_length=50)
    startDate = models.DateField()
    endDate = models.DateField(null=True, blank=True)
    frequency = models.CharField(max_length=50)

    medicalHistoryEntry = models.OneToOneField(MedicalHistoryEntry, on_delete=models.CASCADE, primary_key=True,
                                            related_name="medication")

    class Meta:
        # An open-ended prescription has no end date; otherwise it cannot end before it starts.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(endDate__isnull=True) | models.Q(endDate__gte=models.F("startDate")),
                name="medication_end_date_on_or_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.medicationName}"

class ClinicalNote(models.Model):
    date = models.DateField()
    noteType = models.CharField(max_length=30)
    description = models.TextField()

    medicalHistoryEntry = models.OneToOneField(MedicalHistoryEntry, on_delete=models.CASCADE, primary_key=True,
                                            related_name="clinical_note")

    def __str__(self):
        return f"{self.noteType} {self.date}"

class LabResult(models.Model):
    class LabType(models.TextChoices):
            IMAGING = "imaging", "Imaging Result"
            TEXT = "text", "Text Result"

    testDate = models.DateField()
    testName = models.CharField(max_length=255)
    resultDate = models.DateField(null=True, blank=True)
    labType = models.CharField(max_length=30, choices=LabType.choices, null=True)

    medicalHistoryEntry = models.OneToOneField(MedicalHistoryEntry, on_delete=models.CASCADE, primary_key=True,
                                            related_name="lab_result")

    class Meta:
        # Keep the database constraint aligned with the two supported lab-result subtypes.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(labType__isnull=True)
                | models.Q(labType__in=["imaging", "text"]),
                name="lab_result_type_is_valid",
            ),
        ]

    def __str__(self):
        return f"{self.testName} {self.testDate}"

# Subclasses of LAB_RESULT
class Imaging(models.Model):
    imageData = models.FileField()

    labResult = models.OneToOneField(LabResult, on_delete=models.CASCADE,
                                primary_key=True, related_name="imaging_result")

class TextResult(models.Model):
    rawText = models.TextField()

    labResult = models.OneToOneField(LabResult, on_delete=models.CASCADE,
                                primary_key=True, related_name="text_result")


# Many-to-many relationships regarding medical history entries and providers
class AccessTo(models.Model):
    medicalHistory = models.ForeignKey(MedicalHistoryEntry, on_delete=models.CASCADE,
                                        related_name="medical_history_access")
    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name="provider_access")


class WritesTo(models.Model):
    medicalHistory = models.ForeignKey(MedicalHistoryEntry, on_delete=models.CASCADE,
                                        related_name="write_audits")
    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name="entry_writes")

    changesMade = models.CharField(max_length=255)
    timestamp = models.DateTimeField(auto_now_add=True)
