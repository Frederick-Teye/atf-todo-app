from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

User = get_user_model()


class BootstrapAuthFormMixin:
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


class SignUpForm(BootstrapAuthFormMixin, UserCreationForm):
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


class LoginForm(BootstrapAuthFormMixin, AuthenticationForm):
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
