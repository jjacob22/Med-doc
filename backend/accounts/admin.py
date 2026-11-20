from django.contrib import admin
from .models import User, Patient, Allergy, Insurance, EmergencyContact, Provider, ProviderSpecialty, SystemAdmin


class UserAdmin(admin.ModelAdmin):
    list_display = ('username', 'first_name', 'middleInitial','last_name', 'phoneNumber')

class PatientAdmin(admin.ModelAdmin):
    list_display = ("user", "healthcareNumber", 'dob', 'address')

class AllergyAdmin(admin.ModelAdmin):
    list_display = ("patient", "allergen", 'severity')

class InsuranceAdmin(admin.ModelAdmin):
    list_display = ("patient", "policyContract", 'plan', 'status')

class EmergencyContactAdmin(admin.ModelAdmin):
    list_display = ("patient", "phoneNumber", 'firstName', 'middleInitial', 'lastName', 'relationship')

class ProviderAdmin(admin.ModelAdmin):
    list_display = ('user', 'type', 'licenceNo')

class ProviderSpecialtyAdmin(admin.ModelAdmin):
    list_display = ('provider', 'specialty')

class SystemAdminAdmin(admin.ModelAdmin):
    list_display = ('user', 'accessLevel')


# Register your models here.
admin.site.register(User, UserAdmin)

admin.site.register(Patient, PatientAdmin)
admin.site.register(Allergy, AllergyAdmin)
admin.site.register(Insurance, InsuranceAdmin)
admin.site.register(EmergencyContact, EmergencyContactAdmin)

admin.site.register(Provider, ProviderAdmin)
admin.site.register(ProviderSpecialty, ProviderSpecialtyAdmin)

admin.site.register(SystemAdmin, SystemAdminAdmin)
