from django.contrib import admin
from django.urls import include, path
from api.web_views import app_home

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("", app_home, name="app-home"),
]
