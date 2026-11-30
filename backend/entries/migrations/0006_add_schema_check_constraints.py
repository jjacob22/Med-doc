from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("entries", "0005_labresult_labtype"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="consent",
            constraint=models.CheckConstraint(
                condition=models.Q(("endDate__isnull", True), ("endDate__gte", models.F("startDate")), _connector="OR"),
                name="consent_end_date_on_or_after_start",
            ),
        ),
        migrations.AddConstraint(
            model_name="consent",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["active", "revoked", "expired"])),
                name="consent_status_is_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="medicalhistoryentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("entryType__isnull", True), ("entryType__in", ["diagnosis", "labResult", "clinicalNote", "medication"]), _connector="OR"),
                name="medical_entry_type_is_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="medicationhistory",
            constraint=models.CheckConstraint(
                condition=models.Q(("endDate__isnull", True), ("endDate__gte", models.F("startDate")), _connector="OR"),
                name="medication_end_date_on_or_after_start",
            ),
        ),
        migrations.AddConstraint(
            model_name="labresult",
            constraint=models.CheckConstraint(
                condition=models.Q(("labType__isnull", True), ("labType__in", ["imaging", "text"]), _connector="OR"),
                name="lab_result_type_is_valid",
            ),
        ),
    ]
