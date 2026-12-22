from django import forms

from config.forms import BootstrapFormMixin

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
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise forms.ValidationError("Please enter a list name.")
        return name


class TodoItemForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = TodoItem
        fields = ["title"]  # noqa: RUF012
        labels = {"title": "Task title"}  # noqa: RUF012
        widgets = {  # noqa: RUF012
            "title": forms.TextInput(
                attrs={
                    "placeholder": "Add a new task...",
                    "maxlength": 255,
                    "required": True,
                }
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def clean_title(self) -> str:
        title = (self.cleaned_data.get("title") or "").strip()
        if not title:
            raise forms.ValidationError("Please enter a task title.")
        return title
