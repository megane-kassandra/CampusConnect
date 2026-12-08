from django.contrib import admin

from timetables.models import Course, Room, Teacher, TimetableEntry


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ("employee_id", "last_name", "first_name", "email")
    search_fields = ("employee_id", "last_name", "first_name", "email")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "building", "capacity", "is_available")
    list_filter = ("is_available", "building")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "class_group")
    search_fields = ("code", "title", "class_group")


@admin.register(TimetableEntry)
class TimetableEntryAdmin(admin.ModelAdmin):
    list_display = ("course", "teacher", "room", "weekday", "start_time", "end_time")
    list_filter = ("weekday", "teacher", "room")
    search_fields = ("course__code", "course__title", "course__class_group")
