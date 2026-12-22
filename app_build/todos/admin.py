from django.contrib import admin

from .models import TodoItem, TodoList, TodoListShare


@admin.register(TodoList)
class TodoListAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "owner", "created_at")
    list_filter = ("owner",)
    search_fields = ("name", "owner__username")


@admin.register(TodoListShare)
class TodoListShareAdmin(admin.ModelAdmin):
    list_display = ("id", "todo_list", "user", "permission", "created_at")
    list_filter = ("permission",)
    search_fields = ("todo_list__name", "user__username")


@admin.register(TodoItem)
class TodoItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "todo_list",
        "position",
        "is_done",
        "due_date",
        "created_at",
    )
    list_filter = ("is_done", "due_date", "todo_list")
    search_fields = ("title", "todo_list__name")
