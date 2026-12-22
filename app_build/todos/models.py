from django.conf import settings
from django.db import models
from django.utils import timezone


class TodoList(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="todo_lists",
    )
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]  # noqa: RUF012
        indexes = [  # noqa: RUF012
            models.Index(fields=["owner", "created_at"]),
        ]

    def __str__(self) -> str:
        return self.name


class TodoListShare(models.Model):
    class Permission(models.TextChoices):
        VIEW = "view", "Can view"
        EDIT = "edit", "Can edit"

    todo_list = models.ForeignKey(
        TodoList,
        on_delete=models.CASCADE,
        related_name="shares",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shared_todo_lists",
    )
    permission = models.CharField(
        max_length=10,
        choices=Permission.choices,
        default=Permission.EDIT,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]  # noqa: RUF012
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["todo_list", "user"],
                name="unique_todolist_share_per_user",
            )
        ]
        indexes = [  # noqa: RUF012
            models.Index(fields=["user", "todo_list"]),
        ]

    def __str__(self) -> str:
        return f"{self.todo_list.name} -> {self.user} ({self.permission})"


class TodoItem(models.Model):
    todo_list = models.ForeignKey(
        TodoList,
        on_delete=models.CASCADE,
        related_name="items",
    )
    title = models.CharField(max_length=255)
    is_done = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0, db_index=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]  # noqa: RUF012
        indexes = [  # noqa: RUF012
            models.Index(fields=["todo_list", "position"]),
            models.Index(fields=["todo_list", "is_done"]),
            models.Index(fields=["todo_list", "due_date"]),
        ]

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.due_date
            and not self.is_done
            and self.due_date < timezone.localdate()
        )

    @property
    def is_due_today(self) -> bool:
        return bool(
            self.due_date
            and not self.is_done
            and self.due_date == timezone.localdate()
        )

    def __str__(self) -> str:
        return self.title
