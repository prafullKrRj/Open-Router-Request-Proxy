from django.urls import path
from .views import ChatView, ImageView, NonceView, HealthView

urlpatterns = [
    path("api/health/", HealthView.as_view()),
    path("api/nonce/", NonceView.as_view()),
    path("api/chat/", ChatView.as_view()),
    path("api/image/", ImageView.as_view()),
]