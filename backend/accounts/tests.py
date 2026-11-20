from django.test import TestCase
from .models import User, Patient

# Create your tests here.
class PatientTests(TestCase):
    def test_create_patient(self):
        u = User.objects.create_user(username="a@test.com", email="a@test.com", password="x")
        p = Patient.objects.create(user=u, healthcareNumber="123456789",
                                   dob="1990-01-01", address="1 Main St")
        self.assertEqual(u.patient, p)