from django.urls import path
from . import views

app_name = "accounts"

# all urls local to accounts app
urlpatterns = [
    #path('', views.login, name='login'),
    path('signup/', views.signup, name='signup'),

    # 'home/'
    path("", views.home, name='home'),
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

    # view provider information
    path("provider/<int:pk>/", views.viewProvider, name="viewProvider"),
]
