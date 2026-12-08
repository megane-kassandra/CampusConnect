from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Course",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=30, unique=True, verbose_name="code")),
                ("title", models.CharField(max_length=200, verbose_name="intitulé")),
                ("class_group", models.CharField(max_length=100, verbose_name="groupe / promotion")),
            ],
            options={"ordering": ["code"], "verbose_name": "cours", "verbose_name_plural": "cours"},
        ),
        migrations.CreateModel(
            name="Room",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True, verbose_name="nom / numéro")),
                ("building", models.CharField(blank=True, max_length=100, verbose_name="bâtiment")),
                ("capacity", models.PositiveIntegerField(default=1, verbose_name="capacité")),
                ("is_available", models.BooleanField(default=True, verbose_name="disponible")),
            ],
            options={"ordering": ["building", "name"], "verbose_name": "salle", "verbose_name_plural": "salles"},
        ),
        migrations.CreateModel(
            name="Teacher",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("first_name", models.CharField(max_length=100, verbose_name="prénom")),
                ("last_name", models.CharField(max_length=100, verbose_name="nom")),
                ("email", models.EmailField(max_length=254, unique=True, verbose_name="courriel")),
                ("employee_id", models.CharField(max_length=50, unique=True, verbose_name="matricule")),
            ],
            options={"ordering": ["last_name", "first_name"], "verbose_name": "enseignant", "verbose_name_plural": "enseignants"},
        ),
        migrations.CreateModel(
            name="TimetableEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("weekday", models.PositiveSmallIntegerField(choices=[(0, "Lundi"), (1, "Mardi"), (2, "Mercredi"), (3, "Jeudi"), (4, "Vendredi"), (5, "Samedi"), (6, "Dimanche")], verbose_name="jour")),
                ("start_time", models.TimeField(verbose_name="heure de début")),
                ("end_time", models.TimeField(verbose_name="heure de fin")),
                ("effective_from", models.DateField(blank=True, null=True, verbose_name="valable à partir du")),
                ("effective_until", models.DateField(blank=True, null=True, verbose_name="valable jusqu'au")),
                ("notes", models.CharField(blank=True, max_length=250, verbose_name="notes")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("course", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="timetable_entries", to="timetables.course")),
                ("room", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="timetable_entries", to="timetables.room")),
                ("teacher", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="timetable_entries", to="timetables.teacher")),
            ],
            options={"ordering": ["weekday", "start_time", "room__name"], "verbose_name": "créneau", "verbose_name_plural": "créneaux"},
        ),
        migrations.AddIndex(model_name="timetableentry", index=models.Index(fields=["weekday", "start_time", "end_time"], name="timetables__weekday_0137cd_idx")),
        migrations.AddIndex(model_name="timetableentry", index=models.Index(fields=["teacher", "weekday"], name="timetables__teacher_86cd71_idx")),
        migrations.AddIndex(model_name="timetableentry", index=models.Index(fields=["room", "weekday"], name="timetables__room_id_4c41db_idx")),
    ]
