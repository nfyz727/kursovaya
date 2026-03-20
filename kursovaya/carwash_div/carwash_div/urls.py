"""
URL configuration for carwash_div project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
# booking/urls.py

from django.urls import path, include
from booking import views

urlpatterns = [

    # авторизация
    path('', views.login_view, name='login'),
    path('register/', views.register_view,name='register'),
    path('logout/', views.logout_view, name='logout'),

    # клиент
    path('services/', views.service_list, name='service_list'),
    path('booking/', views.booking_view, name='booking'),
    path('my-appointments/', views.my_appointments, name='my_appointments'),

    # AJAX
    path('booking/validate-promo/', views.validate_promo, name='validate_promo'),

    # менеджер
    path('manager/services/', views.manager_service_list, name='manager_services'),
    path('manager/services/add/', views.service_add, name='service_add'),
    path('manager/services/<int:pk>/edit/', views.service_edit, name='service_edit'),
    path('manager/services/<int:pk>/delete/', views.service_delete, name='service_delete'),
    path('manager/appointments/', views.manager_appointments, name='manager_appointments'),
    path('manager/promos/', views.promo_list, name='promo_list'),
]
