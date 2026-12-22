from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import TodoItem, TodoList

User = get_user_model()


class BootstrapFormMixin:
    """Apply Bootstrap 5 form-control styling and validation classes."""

    def _apply_bootstrap_classes(self) -> None:
        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            classes = existing.split()
            if "form-control" not in classes:
                classes.append("form-control")
            field.widget.attrs["class"] = " ".join(classes)

    def full_clean(self) -> None:
        super().full_clean()
        for name, field in self.fields.items():
            if name in self.errors:
                existing = field.widget.attrs.get("class", "")
                classes = existing.split()
                if "is-invalid" not in classes:
                    classes.append("is-invalid")
                field.widget.attrs["class"] = " ".join(classes)


class SignUpForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username"
        self.fields["username"].widget.attrs.update(
            {
                "placeholder": "Choose a username",
                "autocomplete": "username",
                "autofocus": True,
            }
        )
        self.fields["password1"].label = "Password"
        self.fields["password1"].widget.attrs.update(
            {
                "placeholder": "Create a strong password",
                "autocomplete": "new-password",
            }
        )
        self.fields["password2"].label = "Confirm password"
        self.fields["password2"].widget.attrs.update(
            {
                "placeholder": "Re-enter your password",
                "autocomplete": "new-password",
            }
        )
        self._apply_bootstrap_classes()


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username"
        self.fields["username"].widget.attrs.update(
            {
                "placeholder": "Enter your username",
                "autocomplete": "username",
                "autofocus": True,
            }
        )
        self.fields["password"].label = "Password"
        self.fields["password"].widget.attrs.update(
            {
                "placeholder": "Enter your password",
                "autocomplete": "current-password",
            }
        )
        self._apply_bootstrap_classes()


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
