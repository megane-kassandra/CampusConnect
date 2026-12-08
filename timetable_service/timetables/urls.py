from rest_framework.routers import DefaultRouter

from timetables.views import CourseViewSet, RoomViewSet, TeacherViewSet, TimetableEntryViewSet

router = DefaultRouter()
router.register("teachers", TeacherViewSet)
router.register("rooms", RoomViewSet)
router.register("courses", CourseViewSet)
router.register("", TimetableEntryViewSet, basename="timetable-entry")

urlpatterns = router.urls
