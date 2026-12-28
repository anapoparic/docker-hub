from django.urls import path

from . import views

app_name = 'registry_auth'

urlpatterns = [
    path('', views.token, name='token'),
]
