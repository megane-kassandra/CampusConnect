from django.urls import path

from . import views

app_name = 'facial_auth'
urlpatterns = [
    path('register/face/challenge', views.RegisterChallengeView.as_view(), name='register_challenge'),
    path('register/face', views.RegisterFaceView.as_view(), name='register_face'),
    path('face/challenge', views.LoginChallengeView.as_view(), name='login_challenge'),
    path('face/verify', views.LoginVerifyView.as_view(), name='login_verify'),
    path('face', views.DeleteFaceView.as_view(), name='delete_face'),
]
