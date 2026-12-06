from django.urls import path
from . import views

app_name = "accounts"

# all urls local to accounts app
urlpatterns = [
    #path('', views.login, name='login'),
    path('signup/', views.signup, name='signup'),

    # 'home/'
    path("", views.home, name='home'),

    # patient urls
    path("medical-history/", views.medicalHistory, name="medicalHistory"),
    path("medical-history/<int:pk>/", views.medicalEntry, name="medicalEntry"),
    path("settings/", views.settingsPatient, name="settingsPatient"),
    path("settings/edit-profile", views.editPatientProfile, name="editPatientProfile"),

    # emergency contacts
    path("settings/add-contact", views.addContact, name="addContact"),
    path("settings/<int:pk>/edit-contact", views.editContact, name="editContact"),
    path("settings/<int:pk>/delete-contact", views.deleteContact, name="deleteContact"),

    # allergies
    path("settings/add-allergy", views.addAllergy, name="addAllergy"),
    path("settings/<int:pk>/edit-allergy", views.editAllergy, name="editAllergy"),
    path("settings/<int:pk>/delete-allergy", views.deleteAllergy, name="deleteAllergy"),

    # insurance
    path("settings/add-insurance", views.addInsurance, name="addInsurance"),
    path("settings/<int:pk>/edit-insurance", views.editInsurance, name="editInsurance"),
    path("settings/<int:pk>/delete-insurance", views.deleteInsurance, name="deleteInsurance"),

    # consent
    path("settings/<int:pk>/edit-consent", views.editConsent, name="editConsent"),
    path("settings/<int:pk>/revoke-consent", views.revokeConsent, name="revokeConsent"),
    path("settings/<int:pk>/grant-consent", views.grantConsent, name="grantConsent"),

    # view provider and organization information
    path("providers/", views.providerDirectory, name="providerDirectory"),
    path("provider/<int:pk>/", views.viewProvider, name="viewProvider"),
    path("view-organizations/", views.viewOrganizations, name="viewOrganizations"),
    path("view-organization/<int:pk>/", views.viewOrganization, name="viewOrganization"),

    # provider urls
    path("view-patients/", views.viewPatients, name="viewPatients"),
    path("view-patients/<int:pk>", views.viewPatient, name="viewPatient"),
    path("settings-provider/", views.settingsProvider, name="settingsProvider"),
    path("settings-provider/edit-profile", views.editProviderProfile, name="editProviderProfile"),
    path("provider/medical-history/<int:pk>/", views.medicalEntryProvider, name="medicalEntryProvider"),

    #organizations
    path("provider-view-organizations/", views.providerViewOrganizations, name="providerViewOrganizations"),
    path("provider-view-organization/<int:pk>/",views.providerViewOrganization,name="providerViewOrganization"),
    path("provider-view-organizations/<int:pk>/add/", views.addOrganization, name="addOrganization"),
    path("leave-organization/<int:pk>/",views.leaveOrganization,name="leaveOrganization"),

    # specialties
    path("settings/add-specialty", views.addSpecialty, name="addSpecialty"),
    path("settings/<int:pk>/edit-specialty", views.editSpecialty, name="editSpecialty"),
    path("settings/<int:pk>/delete-specialty", views.deleteSpecialty, name="deleteSpecialty"),

    # clinical note
    path("view-patient/<int:pk>/edit-note", views.editClinicalNote, name="editClinicalNote"),
    path("view-patient/<int:pk>/add-note", views.addClinicalNote, name="addClinicalNote"),

    # diagnosis
    path("view-patient/<int:pk>/edit-diagnosis", views.editDiagnosis, name="editDiagnosis"),
    path("view-patient/<int:pk>/add-diagnosis", views.addDiagnosis, name="addDiagnosis"),

    # medication
    path("view-patient/<int:pk>/edit-medication", views.editMedication, name="editMedication"),
    path("view-patient/<int:pk>/add-medication", views.addMedication, name="addMedication"),

    # lab rseults
    path("view-patient/<int:pk>/edit-imaging", views.editImaging, name="editImaging"),
    path("view-patient/<int:pk>/add-imaging", views.addImaging, name="addImaging"),
    path("imaging/<int:pk>/open/", views.openImagingFile, name="openImagingFile"),
    path("view-patient/<int:pk>/edit-lab-text", views.editLabText, name="editLabText"),
    path("view-patient/<int:pk>/add-lab-text", views.addLabText, name="addLabText"),

    # provider search, requests, and patient allergies
    path("provider/search-patients/", views.searchPatients, name="searchPatients"),
    path("provider/patients/<int:pk>/request-consent/", views.requestConsent, name="requestConsent"),
    path("view-patient/<int:pk>/request-referral/", views.requestReferral, name="requestReferral"),
    path("view-patient/<int:pk>/add-allergy/", views.providerAddAllergy, name="providerAddAllergy"),
    path("view-patient/allergy/<int:pk>/edit/", views.providerEditAllergy, name="providerEditAllergy"),
    path("view-patient/allergy/<int:pk>/delete/", views.providerDeleteAllergy, name="providerDeleteAllergy"),

]
