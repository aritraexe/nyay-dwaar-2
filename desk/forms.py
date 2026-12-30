from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .i18n import adapt, t
from .models import Entry, Slot


class Person(forms.Form):
    name = forms.CharField(
        label="Full name", max_length=120, widget=forms.TextInput(attrs={"autocomplete": "name"})
    )
    email = forms.EmailField(
        label="Email address",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    phone = forms.CharField(
        label="Phone number",
        required=False,
        max_length=24,
        widget=forms.TextInput(
            attrs={"type": "tel", "autocomplete": "tel", "pattern": r"\+?[0-9 ()\-]{7,24}"}
        ),
        validators=[RegexValidator(r"^\+?[0-9 ()-]{7,24}$")],
    )
    consent = forms.BooleanField(
        label="I agree to the use of my details to respond to this submission."
    )
    website = forms.CharField(
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}), required=False
    )

    def __init__(self, *args, site, lang, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["phone"].required = site.require_phone
        for field in self.fields.values():
            field.label = t(field.label, lang)
            for code in ("required", "invalid"):
                if code in field.error_messages:
                    field.error_messages[code] = t(str(field.error_messages[code]), lang)
        if "service" in self.fields:
            field = self.fields["service"]
            field.queryset = (
                Entry.objects.public().filter(kind="service").prefetch_related("translations")
            )
            field.label_from_instance = lambda e: adapt(e, lang).title
            field.empty_label = t("Choose a service" if field.required else "General enquiry", lang)
        self.order_fields([k for k in self.fields if k != "consent"] + ["consent"])

    def clean_website(self):
        if self.cleaned_data["website"]:
            raise ValidationError("Invalid submission.")

    def values(self):
        return {k: v for k, v in self.cleaned_data.items() if k not in ("website", "consent")}


class Contact(Person):
    service = forms.ModelChoiceField(Entry.objects.none(), required=False, label="Service")
    message = forms.CharField(
        label="Brief message", max_length=2000, widget=forms.Textarea(attrs={"rows": 4})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if prompt := kwargs["site"].enquiry_prompt:
            self.fields["extra"] = forms.CharField(label=prompt, max_length=300, required=False)
            self.order_fields(["service", "name", "email", "phone", "message", "extra", "consent"])


class Booking(Person):
    service = forms.ModelChoiceField(Entry.objects.none(), label="Service")
    slot = forms.ModelChoiceField(Slot.objects.none(), label="Select a time")

    def __init__(self, *args, slots, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slot"].queryset = slots
        self.fields["slot"].label_from_instance = lambda slot: (
            str(slot)
            .replace("General intake", t("General intake", kwargs["lang"]))
            .replace("In Person", t("In person", kwargs["lang"]))
            .replace("Online", t("Online", kwargs["lang"]))
        )
        self.fields["slot"].empty_label = self.fields["slot"].label
        self.order_fields(["service", "slot", "name", "email", "phone", "consent"])

    def clean(self):
        values = super().clean()
        slot = values.get("slot")
        if slot and slot.advocate and not suitable(slot, values.get("service")):
            raise ValidationError("Select a time with an advocate who covers this service.")
        return values


def suitable(slot, service):
    if not slot.advocate:
        return True
    links = slot.advocate.links.filter(kind="service")
    return not links.exists() or links.filter(pk=getattr(service, "pk", None)).exists()


def pdf(file):
    if file.size > 4 * 1024 * 1024 or not file.name.lower().endswith(".pdf"):
        raise ValidationError("Use a PDF up to 4 MB.")
    try:
        if file.read(5) != b"%PDF-":
            raise ValueError
        file.seek(0)
        reader = PdfReader(file, strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 40:
            raise ValueError
        file.seek(0)
        if any(
            token in file.read()
            for token in [
                b"/JavaScript",
                b"/Launch",
                b"/EmbeddedFile",
                b"/OpenAction",
                b"/JS",
                b"/RichMedia",
                b"/XFA",
            ]
        ):
            raise ValueError
    except (
        PyPdfError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        RecursionError,
        OverflowError,
        OSError,
    ):
        raise ValidationError(
            "Please upload an unencrypted PDF without actions or attachments (1–40 pages)."
        )
    finally:
        file.seek(0)


class Apply(Person):
    resume = forms.FileField(
        label="Résumé", validators=[pdf], widget=forms.FileInput(attrs={"accept": ".pdf"})
    )
    letter = forms.FileField(
        label="Cover letter",
        validators=[pdf],
        required=False,
        widget=forms.FileInput(attrs={"accept": ".pdf"}),
    )

    def __init__(self, *args, job, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["letter"].required = job.require_letter
