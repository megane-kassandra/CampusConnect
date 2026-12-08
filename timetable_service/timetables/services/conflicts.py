from django.db.models import Q
from rest_framework.exceptions import ValidationError

from timetables.models import TimetableEntry


def find_conflicts(*, teacher, room, course, weekday, start_time, end_time,
                   effective_from=None, effective_until=None, exclude_id=None):
    """Return existing entries that overlap this recurring weekly slot.

    Boundary-touching slots (for example 10:00-11:00 and 11:00-12:00) do not
    overlap. Date ranges are inclusive and may be open-ended.
    """
    queryset = TimetableEntry.objects.filter(
        weekday=weekday,
        start_time__lt=end_time,
        end_time__gt=start_time,
    ).select_related("course", "teacher", "room")
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)

    # Two date ranges intersect unless one ends before the other begins.
    if effective_until is not None:
        queryset = queryset.filter(Q(effective_from__isnull=True) | Q(effective_from__lte=effective_until))
    if effective_from is not None:
        queryset = queryset.filter(Q(effective_until__isnull=True) | Q(effective_until__gte=effective_from))

    conflicts = []
    for entry in queryset:
        reasons = []
        if entry.teacher_id == teacher.pk:
            reasons.append("enseignant déjà occupé")
        if entry.room_id == room.pk:
            reasons.append("salle déjà occupée")
        if entry.course.class_group == course.class_group:
            reasons.append("groupe déjà occupé")
        if reasons:
            conflicts.append({"entry": entry, "reasons": reasons})
    return conflicts


def validate_no_conflicts(**slot):
    conflicts = find_conflicts(**slot)
    if conflicts:
        details = [
            {
                "entry_id": item["entry"].pk,
                "course": item["entry"].course.code,
                "teacher": str(item["entry"].teacher),
                "room": item["entry"].room.name,
                "weekday": item["entry"].get_weekday_display(),
                "start_time": item["entry"].start_time.strftime("%H:%M"),
                "end_time": item["entry"].end_time.strftime("%H:%M"),
                "reasons": item["reasons"],
            }
            for item in conflicts
        ]
        raise ValidationError({"conflicts": details})
