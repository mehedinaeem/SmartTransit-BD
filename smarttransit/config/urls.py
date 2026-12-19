"""Project URL configuration. Business URLs will be introduced in later stages."""
from django.contrib import admin
from django.urls import path

urlpatterns = [path("admin/", admin.site.urls)]
