from django.urls import path
from core.actions import views

urlpatterns = [
    path("api/actions/", views.action_provider_collection, name="api-actions-list"),
    path("api/actions/policies/", views.endpoint_policy_collection, name="api-actions-policies"),
    path("api/actions/<slug:slug>/", views.action_provider_crud, name="api-actions-crud"),
    path("api/actions/<slug:slug>/lock/", views.action_provider_lock, name="api-actions-lock"),
    path("api/actions/<slug:slug>/erase/", views.action_provider_erase, name="api-actions-erase"),
    path("api/actions/<slug:slug>/trigger/", views.action_trigger, name="api-actions-trigger"),
    path("api/actions/<slug:slug>/oauth-handshake/", views.action_oauth_handshake, name="api-actions-oauth-handshake"),
]
