from django.urls import path
from . import views

app_name = "accounts"

# all urls local to accounts app
urlpatterns = [
    #path('', views.login, name='login'),
    path('signup/', views.signup, name='signup'),

    # 'home/'
    path("", views.home, name='home'),
    path("settings/", views.settings, name="settings"),
]
