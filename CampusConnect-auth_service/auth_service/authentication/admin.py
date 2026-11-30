from django.contrib import admin

from .models import AuthEvent, RegistrationProgress, User, UserQRCode


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "first_name", "last_name", "role", "status", "matricule", "created_at")
    list_filter = ("status", "role")
    search_fields = ("email", "matricule", "last_name")
    exclude = ("password",)
    readonly_fields = ("created_at", "updated_at", "last_login")


@admin.register(AuthEvent)
class AuthEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event_type", "method", "success", "reason", "user", "ip")
    list_filter = ("event_type", "success", "method")


admin.site.register(RegistrationProgress)
admin.site.register(UserQRCode)
