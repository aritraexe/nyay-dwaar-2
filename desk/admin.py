from django import forms
from django.contrib import admin, messages
from django.contrib.admin.models import LogEntry
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from reversion.admin import VersionAdmin

from . import models as m
from .forms import suitable
from .reports import audit, export, scoped
from .workflows import notify


class ApprovalForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        if self.instance.pk and self.has_changed():
            for field in ("reviewed", "approved"):
                if (
                    data.get(field)
                    and self.initial.get(field)
                    and not self.data.get("confirm_changes")
                ):
                    self.add_error(
                        field, "Reconfirm approval for the edited version or withdraw it."
                    )
        return data

    confirm_changes = forms.BooleanField(
        required=False, label="I have verified all changes for publication"
    )


class ProtectedVersion(VersionAdmin):
    form = ApprovalForm

    def revision_view(self, request, *args, **kwargs):
        if not request.user.has_perm("desk.approve_entry"):
            raise PermissionDenied
        return super().revision_view(request, *args, **kwargs)


@admin.register(m.Entry)
class Content(ProtectedVersion):
    list_display = (
        "title",
        "kind",
        "category",
        "position",
        "status",
        "reviewed",
        "publish_at",
        "updated",
        "preview",
    )
    search_fields = ("title", "summary", "body", "tags", "slug")
    list_filter = ("kind", "status", "category", "reviewed", "featured")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("links",)
    fieldsets = [
        (
            "Content",
            {
                "fields": (
                    "kind",
                    "title",
                    "slug",
                    "summary",
                    "body",
                    "image",
                    "category",
                    "tags",
                    "links",
                    "position",
                    "featured",
                )
            },
        ),
        (
            "People, roles & authorship",
            {
                "fields": (
                    "author",
                    "role",
                    "qualifications",
                    "enrolment",
                    "experience",
                    "languages",
                    "location",
                    "deadline",
                    "closed",
                    "require_letter",
                ),
                "classes": ["collapse"],
            },
        ),
        (
            "Search & sharing",
            {
                "fields": ("seo_title", "description", "canonical", "share", "noindex"),
                "classes": ["collapse"],
            },
        ),
        ("Release", {"fields": ("publish_at", "status", "reviewed", "confirm_changes")}),
    ]

    def preview(self, obj):
        return format_html('<a href="/admin/preview/{}/">Preview</a>', obj.pk)

    def get_readonly_fields(self, request, obj=None):
        ro = []
        if obj and obj.kind == "page":
            ro += ["kind", "slug"]
        if not request.user.has_perm("desk.approve_entry"):
            ro += ["reviewed"]
        return ro

    def get_prepopulated_fields(self, request, obj=None):
        return {} if obj else self.prepopulated_fields

    def has_change_permission(self, request, obj=None):
        if obj and obj.reviewed and not request.user.has_perm("desk.approve_entry"):
            return False
        return super().has_change_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if (obj.reviewed or obj.status == "published") and not request.user.has_perm(
            "desk.approve_entry"
        ):
            raise PermissionDenied
        if not obj.description or len(obj.description) > 160:
            messages.warning(
                request,
                "Check the search description. An empty description falls back to the summary.",
            )
        if change and set(form.changed_data) & {"title", "summary", "body"}:
            obj.translations.update(state="incomplete")
        super().save_model(request, obj, form, change)


@admin.register(m.Translation)
class Localisation(VersionAdmin):
    list_display = ("entry", "language", "state", "title")
    list_filter = ("state", "language")
    search_fields = ("title", "entry__title")

    def save_model(self, request, obj, form, change):
        if obj.state == "approved" and not request.user.has_perm("desk.approve_entry"):
            raise PermissionDenied
        super().save_model(request, obj, form, change)

    def revision_view(self, request, *args, **kwargs):
        if not request.user.has_perm("desk.approve_entry"):
            raise PermissionDenied
        return super().revision_view(request, *args, **kwargs)


@admin.register(m.Asset)
class Library(ProtectedVersion):
    list_display = ("thumbnail", "alt", "collection", "rights", "approved", "used")
    search_fields = ("alt", "rights", "collection")
    list_filter = ("approved", "collection")

    def thumbnail(self, obj):
        return format_html('<img width="85" src="{}" alt="{}">', obj.image.url, obj.alt)

    def used(self, obj):
        return (
            m.Entry.objects.filter(m.Q(image=obj) | m.Q(share=obj)).count()
            + m.Settings.objects.filter(m.Q(hero=obj) | m.Q(logo=obj) | m.Q(share=obj)).count()
        )

    def save_model(self, request, obj, form, change):
        if obj.approved and not request.user.has_perm("desk.approve_entry"):
            raise PermissionDenied
        super().save_model(request, obj, form, change)


@admin.register(m.Settings)
class Website(ProtectedVersion):
    fieldsets = [
        (
            "Organisation",
            {"fields": ("brand", "entity", "registration", "founder", "credentials", "domain")},
        ),
        (
            "Contact & offices",
            {
                "fields": (
                    "phone",
                    "email",
                    "whatsapp",
                    "office",
                    "locations",
                    "hours",
                    "social_links",
                    "internal_email",
                )
            },
        ),
        (
            "Appearance & navigation",
            {
                "fields": (
                    "logo",
                    "hero",
                    "share",
                    "theme",
                    "palette",
                    "announcement",
                    "header",
                    "footer",
                    "sections",
                    "hindi",
                    "punjabi",
                )
            },
        ),
        (
            "Consultations",
            {
                "fields": (
                    "bookings",
                    "lead_hours",
                    "horizon_days",
                    "cancel_hours",
                    "fee",
                    "payments",
                    "refund_terms",
                    "require_phone",
                    "enquiry_prompt",
                )
            },
        ),
        (
            "Retention & release",
            {
                "fields": (
                    "retention_days",
                    "recruitment_days",
                    "indexing",
                    "structured_data",
                    "sitemap",
                    "approved",
                    "confirm_changes",
                )
            },
        ),
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(m.Redirect)
class RedirectAdmin(VersionAdmin):
    list_display = ("old_path", "target")
    search_fields = ("old_path",)


class History(admin.StackedInline):
    model = m.Update
    extra = 0
    readonly_fields = ("created", "by")
    can_delete = False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(m.Enquiry)
class Inbox(admin.ModelAdmin):
    list_display = (
        "reference",
        "name",
        "created",
        "topic",
        "service",
        "stage",
        "assigned",
        "follow_up",
        "archived",
    )
    search_fields = ("name", "email", "reference", "phone")
    list_filter = ("stage", "topic", "archived", "assigned", "service")
    readonly_fields = (
        "reference",
        "created",
        "name",
        "phone",
        "email",
        "topic",
        "service",
        "message",
        "extra",
    )
    date_hierarchy = "created"
    actions = ["export_csv", "archive"]
    inlines = [History]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "assigned":
            staff = m.User.objects.filter(is_staff=True, is_active=True)
            kwargs["queryset"] = staff.filter(
                pk__in=[
                    person.pk
                    for person in staff.prefetch_related("groups__permissions", "user_permissions")
                    if person.has_perm("desk.view_enquiry")
                ]
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (
            ("assigned",) if request.user.groups.filter(name="Advocate").exists() else ()
        )

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        return scoped(request.user).order_by("-created")

    def save_formset(self, request, form, formset, change):
        for obj in formset.save(commit=False):
            obj.by = request.user
            obj.save()

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if form.changed_data:
            m.Update.objects.create(
                enquiry=obj,
                by=request.user,
                note=f"Updated {', '.join(form.changed_data)} · {obj.stage} · {obj.assigned or 'Unassigned'} · {obj.follow_up or 'No date'}",
            )

    def has_export_permission(self, request):
        return request.user.has_perm("desk.view_settings")

    @admin.action(description="Export selected contact list", permissions=["export"])
    def export_csv(self, request, qs):
        audit(request.user, request.user, f"Exported {qs.count()} enquiries")
        return export(
            [("Reference", "Name", "Email", "Phone", "Stage")]
            + list(qs.values_list("reference", "name", "email", "phone", "stage__name")),
            "contacts",
        )

    @admin.action(description="Archive selected", permissions=["change"])
    def archive(self, request, qs):
        for record in qs:
            record.archived = True
            record.save(update_fields=["archived"])
            audit(request.user, record, "Archived enquiry")


@admin.register(m.Application)
class Applicants(admin.ModelAdmin):
    list_display = ("reference", "name", "job", "created", "status", "interview", "archived")
    search_fields = ("reference", "name", "email", "job__title")
    list_filter = ("status", "archived", "job")
    date_hierarchy = "created"
    exclude = ("resume", "letter")
    readonly_fields = ("reference", "name", "created", "email", "phone", "job", "documents")

    def has_add_permission(self, request):
        return False

    def documents(self, obj):
        links = format_html(
            '<a href="{}">Download résumé</a>', reverse("admin:document", args=[obj.pk, "resume"])
        )
        if obj.letter:
            return format_html(
                '{} · <a href="{}">Download letter</a>',
                links,
                reverse("admin:document", args=[obj.pk, "letter"]),
            )
        return links

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "interview" in form.changed_data:
            notify(obj, "Interview schedule updated")


@admin.register(m.Slot)
class Availability(admin.ModelAdmin):
    list_display = ("start", "advocate", "mode", "minutes", "enabled", "demo")
    list_filter = ("enabled", "mode", "advocate", "demo")
    date_hierarchy = "start"

    def changeform_view(self, request, *args, **kwargs):
        from django.db import transaction

        with transaction.atomic():
            if request.method == "POST":
                m.Settings.objects.select_for_update().get(pk=1)
            return super().changeform_view(request, *args, **kwargs)


class AppointmentForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        slot = data.get("slot")
        if slot and "slot" in self.changed_data:
            locked = m.Slot.objects.select_for_update().get(pk=slot.pk)
            if (
                not locked.enabled
                or locked.start <= timezone.now()
                or not suitable(locked, data.get("service"))
            ):
                raise forms.ValidationError("Select an available future slot for this service.")
        if (
            self.instance.pk
            and self.instance.fee
            and data.get("status") == "confirmed"
            and not m.Payment.objects.filter(appointment=self.instance, state="paid").exists()
        ):
            raise forms.ValidationError("Wait for a verified payment.")
        return data


@admin.register(m.Appointment)
class Schedule(admin.ModelAdmin):
    form = AppointmentForm
    list_display = ("reference", "slot", "name", "service", "status", "fee", "payment_state")
    list_filter = ("status", "slot__mode", "slot__advocate", "archived")
    search_fields = ("reference", "name", "email")
    readonly_fields = ("reference", "created", "fee", "payment_state")
    date_hierarchy = "slot__start"

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields if obj else self.readonly_fields + ("status",)

    def payment_state(self, obj):
        return getattr(getattr(obj, "payment", None), "state", "—")

    def save_model(self, request, obj, form, change):
        if not change:
            cfg = m.Settings.objects.get(pk=1)
            obj.fee = cfg.fee
            obj.status = "awaiting_payment" if obj.fee else "confirmed"
        super().save_model(request, obj, form, change)
        if obj.status == "cancelled":
            m.Payment.objects.filter(appointment=obj, state="paid").update(state="refund_review")
        if set(form.changed_data) & {"slot", "status"}:
            notify(obj, "Appointment " + obj.get_status_display())


class ReadOnly(admin.ModelAdmin):
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False


@admin.register(m.Notice)
class Messages(ReadOnly):
    list_display = ("reference", "event", "created", "client", "sent", "attempts")
    list_filter = ("client", "event", "sent")
    search_fields = ("reference",)


@admin.register(m.Payment)
class Charges(ReadOnly):
    list_display = ("appointment", "transaction", "amount", "state", "updated")
    search_fields = ("transaction", "checkout", "appointment__reference")
    list_filter = ("state",)


@admin.register(m.PaymentEvent)
class Events(ReadOnly):
    list_display = ("event_id", "payment", "outcome", "created")


@admin.register(m.Metric)
class Views(ReadOnly):
    list_display = ("date", "entry", "views")
    date_hierarchy = "date"


@admin.register(LogEntry)
class Audit(ReadOnly):
    list_display = ("action_time", "user", "content_type", "object_repr", "action_flag")
    list_filter = ("action_flag", "user", "content_type")
    date_hierarchy = "action_time"


admin.site.register(m.Stage)
