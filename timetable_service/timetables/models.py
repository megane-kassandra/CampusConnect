from django.core.exceptions import ValidationError
from django.db import models


class Teacher(models.Model):
    first_name = models.CharField("prénom", max_length=100)
    last_name = models.CharField("nom", max_length=100)
    email = models.EmailField("courriel", unique=True)
    employee_id = models.CharField("matricule", max_length=50, unique=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name = "enseignant"
        verbose_name_plural = "enseignants"

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.employee_id})"


class Room(models.Model):
    name = models.CharField("nom / numéro", max_length=80, unique=True)
    building = models.CharField("bâtiment", max_length=100, blank=True)
    capacity = models.PositiveIntegerField("capacité", default=1)
    is_available = models.BooleanField("disponible", default=True)

    class Meta:
        ordering = ["building", "name"]
        verbose_name = "salle"
        verbose_name_plural = "salles"

    def __str__(self):
        return f"{self.name} ({self.building})" if self.building else self.name


class Course(models.Model):
    code = models.CharField("code", max_length=30, unique=True)
    title = models.CharField("intitulé", max_length=200)
    class_group = models.CharField("groupe / promotion", max_length=100)

    class Meta:
        ordering = ["code"]
        verbose_name = "cours"
        verbose_name_plural = "cours"

    def __str__(self):
        return f"{self.code} — {self.title} ({self.class_group})"


class TimetableEntry(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Lundi"
        TUESDAY = 1, "Mardi"
        WEDNESDAY = 2, "Mercredi"
        THURSDAY = 3, "Jeudi"
        FRIDAY = 4, "Vendredi"
        SATURDAY = 5, "Samedi"
        SUNDAY = 6, "Dimanche"

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="timetable_entries")
    teacher = models.ForeignKey(Teacher, on_delete=models.PROTECT, related_name="timetable_entries")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="timetable_entries")
    weekday = models.PositiveSmallIntegerField("jour", choices=Weekday.choices)
    start_time = models.TimeField("heure de début")
    end_time = models.TimeField("heure de fin")
    effective_from = models.DateField("valable à partir du", null=True, blank=True)
    effective_until = models.DateField("valable jusqu'au", null=True, blank=True)
    notes = models.CharField("notes", max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["weekday", "start_time", "room__name"]
        verbose_name = "créneau"
        verbose_name_plural = "créneaux"
        indexes = [
            models.Index(fields=["weekday", "start_time", "end_time"]),
            models.Index(fields=["teacher", "weekday"]),
            models.Index(fields=["room", "weekday"]),
        ]

    def clean(self):
        errors = {}
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            errors["end_time"] = "L'heure de fin doit être après l'heure de début."
        if self.effective_from and self.effective_until and self.effective_until < self.effective_from:
            errors["effective_until"] = "La fin de validité doit être après le début."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.course.code} — {self.get_weekday_display()} {self.start_time:%H:%M}-{self.end_time:%H:%M}"
