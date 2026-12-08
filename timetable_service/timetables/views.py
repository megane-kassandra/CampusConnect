from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from timetables.models import Course, Room, Teacher, TimetableEntry
from timetables.serializers import (
    CourseSerializer,
    RoomSerializer,
    TeacherSerializer,
    TimetableEntrySerializer,
)


class TeacherViewSet(viewsets.ModelViewSet):
    queryset = Teacher.objects.all()
    serializer_class = TeacherSerializer
    search_fields = ["first_name", "last_name", "email", "employee_id"]


class RoomViewSet(viewsets.ModelViewSet):
    queryset = Room.objects.all()
    serializer_class = RoomSerializer
    search_fields = ["name", "building"]

    def get_queryset(self):
        queryset = super().get_queryset()
        available = self.request.query_params.get("is_available")
        if available in {"true", "false"}:
            queryset = queryset.filter(is_available=(available == "true"))
        return queryset


class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.all()
    serializer_class = CourseSerializer
    search_fields = ["code", "title", "class_group"]

    def get_queryset(self):
        queryset = super().get_queryset()
        class_group = self.request.query_params.get("class_group")
        if class_group:
            queryset = queryset.filter(class_group=class_group)
        return queryset


class TimetableEntryViewSet(viewsets.ModelViewSet):
    queryset = TimetableEntry.objects.select_related("course", "teacher", "room").all()
    serializer_class = TimetableEntrySerializer
    ordering_fields = ["weekday", "start_time", "end_time"]

    def get_queryset(self):
        queryset = super().get_queryset()
        for field in ("weekday", "teacher", "room", "course"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        class_group = self.request.query_params.get("class_group")
        if class_group:
            queryset = queryset.filter(course__class_group=class_group)
        return queryset

    @action(detail=False, methods=["get"])
    def conflicts(self, request):
        """List any existing overlaps; useful for auditing imported schedules."""
        entries = list(self.get_queryset())
        found = {}
        for entry in entries:
            data = self.get_serializer(entry).data
            found[entry.pk] = {"entry": data, "conflicts": []}
        for index, entry in enumerate(entries):
            for other in entries[index + 1:]:
                if entry.weekday != other.weekday:
                    continue
                if entry.start_time >= other.end_time or entry.end_time <= other.start_time:
                    continue
                if (entry.effective_until and other.effective_from
                        and entry.effective_until < other.effective_from):
                    continue
                if (other.effective_until and entry.effective_from
                        and other.effective_until < entry.effective_from):
                    continue
                reasons = []
                if entry.teacher_id == other.teacher_id:
                    reasons.append("enseignant déjà occupé")
                if entry.room_id == other.room_id:
                    reasons.append("salle déjà occupée")
                if entry.course.class_group == other.course.class_group:
                    reasons.append("groupe déjà occupé")
                if reasons:
                    found[entry.pk]["conflicts"].append({"entry_id": other.pk, "reasons": reasons})
                    found[other.pk]["conflicts"].append({"entry_id": entry.pk, "reasons": reasons})
        return Response([item for item in found.values() if item["conflicts"]])
