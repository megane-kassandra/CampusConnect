from django.urls import path

from . import views

app_name = 'fingerprint_auth'
urlpatterns = [
    path('register/fingerprint/options', views.RegisterOptionsView.as_view(), name='registration_options'),
    path('register/fingerprint/verify', views.RegisterVerifyView.as_view(), name='registration_verify'),
    path('webauthn/login/options', views.LoginOptionsView.as_view(), name='login_options'),
    path('webauthn/login/verify', views.LoginVerifyView.as_view(), name='login_verify'),
    path('webauthn/credentials', views.CredentialsView.as_view(), name='credentials'),
    path('webauthn/credentials/<int:pk>', views.CredentialRevokeView.as_view(), name='revoke'),
]
