from django import forms


class BootstrapFormMixin:
    """Apply Bootstrap 5 form-control / form-select styling and validation classes."""

    def _apply_bootstrap_classes(self) -> None:
        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            classes = existing.split()
            base_class = (
                "form-select"
                if isinstance(field.widget, forms.Select)
                else "form-control"
            )
            if base_class not in classes:
                classes.append(base_class)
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
