from django import forms

from config.forms import BootstrapFormMixin
from config.sanitizers import sanitize_plain_text

from .models import TodoItem, TodoList


class TodoListForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = TodoList
        fields = ["name"]  # noqa: RUF012
        labels = {"name": "List name"}  # noqa: RUF012
        widgets = {  # noqa: RUF012
            "name": forms.TextInput(
                attrs={
                    "placeholder": "e.g., Work, Groceries, Weekend",
                    "maxlength": 120,
                    "required": True,
                }
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def clean_name(self) -> str:
        name = sanitize_plain_text(self.cleaned_data.get("name") or "")
        if not name:
            raise forms.ValidationError("Please enter a valid list name.")
        return name


class TodoItemForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = TodoItem
        fields = ["title", "due_date"]  # noqa: RUF012
        labels = {  # noqa: RUF012
            "title": "Task title",
            "due_date": "Due date (optional)",
        }
        widgets = {  # noqa: RUF012
            "title": forms.TextInput(
                attrs={
                    "placeholder": "Add a new task...",
                    "maxlength": 255,
                    "required": True,
                }
            ),
            "due_date": forms.DateInput(
                attrs={
                    "type": "date",
                    "aria-label": "Due date (optional)",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_date"].required = False
        self._apply_bootstrap_classes()

    def clean_title(self) -> str:
        title = sanitize_plain_text(self.cleaned_data.get("title") or "")
        if not title:
            raise forms.ValidationError("Please enter a valid task title.")
        return title
