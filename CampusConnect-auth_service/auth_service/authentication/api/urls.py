from django.urls import path

from . import views as v

urlpatterns = [
    path("register", v.RegisterView.as_view()),
    path("register/resume", v.RegisterResumeView.as_view()),
    path("register/status", v.RegisterStatusView.as_view()),
    path("register/complete", v.RegisterCompleteView.as_view()),
    path("register/consent", v.ConsentView.as_view()),
    path("biometrics/consent", v.ConsentView.as_view()),
    path("login", v.LoginView.as_view()),
    path("refresh", v.RefreshView.as_view()),
    path("logout", v.LogoutView.as_view()),
    path("me", v.MeView.as_view()),
    path("me/qr", v.MyQRView.as_view()),
    path("me/qr/image", v.MyQRImageView.as_view()),
    path("qr/<str:token>", v.QRScanView.as_view()),
    path("registrations", v.RegistrationsView.as_view()),
    path("users", v.UsersView.as_view()),
    path("users/<uuid:user_id>/approve", v.ApproveView.as_view()),
    path("users/<uuid:user_id>/reject", v.RejectView.as_view()),
    path("users/<uuid:user_id>/role", v.UserRoleView.as_view()),
    path("users/<uuid:user_id>/qr/revoke", v.QRRevokeView.as_view()),
    path("users/<uuid:user_id>/qr/regenerate", v.QRRegenerateView.as_view()),
    path("audit", v.AuditView.as_view()),
]
