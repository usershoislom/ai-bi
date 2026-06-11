from django.contrib import admin
from django.urls import path

from api.views import index, chat_view

urlpatterns = [
    path('', index, name='index'),
    path('chat/', chat_view, name='chat'),
    path('admin/', admin.site.urls),
]
