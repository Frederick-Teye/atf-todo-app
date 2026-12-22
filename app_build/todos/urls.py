from django.urls import path

from . import views

urlpatterns = [
    path("", views.list_index, name="list_index"),
    path("lists/create/", views.list_create, name="list_create"),
    path("lists/<int:pk>/", views.list_detail, name="list_detail"),
    path("lists/<int:pk>/edit/", views.list_edit, name="list_edit"),
    path("lists/<int:pk>/delete/", views.list_delete, name="list_delete"),
    path("lists/<int:pk>/share/", views.list_share, name="list_share"),
    path(
        "lists/<int:pk>/share/<int:share_pk>/revoke/",
        views.list_share_revoke,
        name="list_share_revoke",
    ),
    path("lists/<int:pk>/leave/", views.list_leave, name="list_leave"),
    path(
        "lists/<int:pk>/clear-completed/",
        views.list_clear_completed,
        name="list_clear_completed",
    ),
    path("lists/<int:pk>/reorder/", views.list_reorder, name="list_reorder"),
    path("lists/<int:list_pk>/items/create/", views.item_create, name="item_create"),
    path(
        "lists/<int:list_pk>/items/<int:item_pk>/toggle/",
        views.item_toggle,
        name="item_toggle",
    ),
    path(
        "lists/<int:list_pk>/items/<int:item_pk>/edit/",
        views.item_edit,
        name="item_edit",
    ),
    path(
        "lists/<int:list_pk>/items/<int:item_pk>/delete/",
        views.item_delete,
        name="item_delete",
    ),
]
