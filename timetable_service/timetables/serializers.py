from rest_framework import serializers

from timetables.models import Course, Room, Teacher, TimetableEntry
from timetables.services.conflicts import validate_no_conflicts


class TeacherSerializer(serializers.ModelSerializer):
    class Meta:
        model = Teacher
        fields = ["id", "first_name", "last_name", "email", "employee_id"]


class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ["id", "name", "building", "capacity", "is_available"]


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ["id", "code", "title", "class_group"]


class TimetableEntrySerializer(serializers.ModelSerializer):
    weekday_label = serializers.CharField(source="get_weekday_display", read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)
    class_group = serializers.CharField(source="course.class_group", read_only=True)
    teacher_name = serializers.SerializerMethodField()
    room_name = serializers.CharField(source="room.name", read_only=True)

    class Meta:
        model = TimetableEntry
        fields = [
            "id", "course", "course_code", "course_title", "class_group",
            "teacher", "teacher_name", "room", "room_name", "weekday",
            "weekday_label", "start_time", "end_time", "effective_from",
            "effective_until", "notes", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_teacher_name(self, obj):
        return f"{obj.teacher.first_name} {obj.teacher.last_name}"

    def validate(self, attrs):
        instance = self.instance
        values = {
            "course": attrs.get("course", getattr(instance, "course", None)),
            "teacher": attrs.get("teacher", getattr(instance, "teacher", None)),
            "room": attrs.get("room", getattr(instance, "room", None)),
            "weekday": attrs.get("weekday", getattr(instance, "weekday", None)),
            "start_time": attrs.get("start_time", getattr(instance, "start_time", None)),
            "end_time": attrs.get("end_time", getattr(instance, "end_time", None)),
            "effective_from": attrs.get("effective_from", getattr(instance, "effective_from", None)),
            "effective_until": attrs.get("effective_until", getattr(instance, "effective_until", None)),
        }
        if values["start_time"] and values["end_time"] and values["start_time"] >= values["end_time"]:
            raise serializers.ValidationError({"end_time": "L'heure de fin doit être après l'heure de début."})
        if (values["effective_from"] and values["effective_until"]
                and values["effective_until"] < values["effective_from"]):
            raise serializers.ValidationError({"effective_until": "La fin de validité doit être après le début."})
        required_values = (values["course"], values["teacher"], values["room"],
                           values["weekday"], values["start_time"], values["end_time"])
        if all(value is not None for value in required_values):
            if not values["room"].is_available:
                raise serializers.ValidationError({"room": "Cette salle est indisponible."})
            validate_no_conflicts(**values, exclude_id=instance.pk if instance else None)
        return attrs
