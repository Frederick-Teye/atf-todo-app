from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from config.forms import BootstrapFormMixin
from config.sanitizers import sanitize_plain_text

from .models import TodoItem, TodoList, TodoListShare

User = get_user_model()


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
        self._original_due_date = (
            self.instance.due_date if self.instance and self.instance.pk else None
        )
        self.fields["due_date"].required = False
        if not (self.instance and self.instance.pk):
            self.fields["due_date"].widget.attrs["min"] = (
                timezone.localdate().isoformat()
            )
        self._apply_bootstrap_classes()

    def clean_title(self) -> str:
        title = sanitize_plain_text(self.cleaned_data.get("title") or "")
        if not title:
            raise forms.ValidationError("Please enter a valid task title.")
        return title

    def clean_due_date(self):
        due_date = self.cleaned_data.get("due_date")
        if due_date is None:
            return None
        today = timezone.localdate()
        if due_date < today:
            if self.instance and self.instance.pk and due_date == self._original_due_date:
                return due_date
            raise forms.ValidationError("Due date cannot be in the past.")
        return due_date


class TodoListShareForm(BootstrapFormMixin, forms.Form):
    username = forms.CharField(
        max_length=150,
        label="Username",
        widget=forms.TextInput(
            attrs={
                "placeholder": "Enter exact username",
                "autocomplete": "off",
                "required": True,
            }
        ),
    )
    permission = forms.ChoiceField(
        choices=TodoListShare.Permission.choices,
        initial=TodoListShare.Permission.EDIT,
        label="Permission",
    )

    def __init__(self, *args, owner=None, **kwargs):
        self.owner = owner
        self.target_user = None
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def clean_username(self) -> str:
        username = (self.cleaned_data.get("username") or "").strip()
        if not username:
            raise forms.ValidationError("Please enter a username.")

        target = User.objects.filter(username__iexact=username).first()
        if target is None:
            raise forms.ValidationError("No user with that username was found.")
        if self.owner is not None and target.pk == self.owner.pk:
            raise forms.ValidationError("You already own this list.")

        self.target_user = target
        return target.username
