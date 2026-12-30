from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(redirect_authenticated_user=True), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('password-change/', views.ChangePasswordView.as_view(), name='password_change'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('admins/', views.AdminListView.as_view(), name='admin_list'),
    path('admins/new/', views.AdminCreateView.as_view(), name='admin_create'),
]
