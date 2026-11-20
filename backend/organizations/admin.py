from django.contrib import admin
from .models import Organization, OrganizationAddress, WorksFor


class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('orgName', 'phoneNumber', 'referralForm')

class OrganizationAddressAdmin(admin.ModelAdmin):
    list_display = ("organization", "address")

class WorksForAdmin(admin.ModelAdmin):
    list_display = ("organization", "provider")


# Register your models here.
admin.site.register(Organization, OrganizationAdmin)
admin.site.register(OrganizationAddress, OrganizationAddressAdmin)
admin.site.register(WorksFor, WorksForAdmin)
