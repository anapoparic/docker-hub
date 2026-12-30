from django.urls import path

from . import views

app_name = 'repositories'

urlpatterns = [
    path('', views.RepositoryListView.as_view(), name='list'),
    path('new/', views.RepositoryCreateView.as_view(), name='create'),
    path('official/', views.OfficialRepositoryListView.as_view(), name='official_list'),
    path('official/new/', views.OfficialRepositoryCreateView.as_view(), name='official_create'),
    path('_/<str:name>/', views.RepositoryDetailView.as_view(), name='official_detail'),
    path('<str:username>/<str:name>/', views.RepositoryDetailView.as_view(), name='detail'),
]
