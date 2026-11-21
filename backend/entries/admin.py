from django.contrib import admin
from .models import Consent, MedicalHistoryEntry, Diagnosis, MedicationHistory, ClinicalNote, LabResult, Imaging, TextResult, AccessTo, WritesTo

class ConsentAdmin(admin.ModelAdmin):
    list_display = ('patient', 'provider', 'startDate', 'status')

class MedicalHistoryEntryAdmin(admin.ModelAdmin):
    list_display = ('id', 'patient', 'entryType','title', 'createdAt')

class DiagnosisAdmin(admin.ModelAdmin):
    list_display = ('medicalHistoryEntry', 'diagnosisCode', 'description', 'diagnosisDate')

class MedicationHistoryAdmin(admin.ModelAdmin):
    list_display = ('medicalHistoryEntry','medicationName', 'prescriptionDosage', 'startDate', 'endDate', 'frequency')

class ClinicalNoteAdmin(admin.ModelAdmin):
    list_display = ('medicalHistoryEntry', 'noteType', 'description', 'date')

class LabResultAdmin(admin.ModelAdmin):
    list_display = ('medicalHistoryEntry', 'testName', 'testDate')

class ImagingAdmin(admin.ModelAdmin):
    list_display = ()

class TextResultAdmin(admin.ModelAdmin):
    list_display = ('labResult', 'rawText')

class AccessToAdmin(admin.ModelAdmin):
    list_display = ('medicalHistory', 'provider')

class WritesToAdmin(admin.ModelAdmin):
    list_display = ('medicalHistory', 'provider','changesMade', 'timestamp')

# Register your models here.
admin.site.register(Consent, ConsentAdmin)
admin.site.register(MedicalHistoryEntry, MedicalHistoryEntryAdmin)
admin.site.register(Diagnosis, DiagnosisAdmin)
admin.site.register(MedicationHistory, MedicationHistoryAdmin)
admin.site.register(ClinicalNote, ClinicalNoteAdmin)
admin.site.register(LabResult, LabResultAdmin)
admin.site.register(Imaging, ImagingAdmin)
admin.site.register(TextResult, TextResultAdmin)
admin.site.register(AccessTo, AccessToAdmin)
admin.site.register(WritesTo, WritesToAdmin)
