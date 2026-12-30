import calendar
import csv
import secrets
from datetime import date, timedelta

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import (
    ACTIVE,
    Application,
    Appointment,
    Enquiry,
    Entry,
    Metric,
    Notice,
    Payment,
    Settings,
    Slot,
    Stage,
)


def scoped(user):
    qs = Enquiry.objects.all()
    if not user.is_superuser and user.groups.filter(name="Advocate").exists():
        qs = qs.filter(assigned=user)
    return qs


def audit(user, record, message):
    LogEntry.objects.create(
        user=user,
        content_type=ContentType.objects.get_for_model(record),
        object_id=str(record.pk),
        object_repr=str(record)[:180],
        action_flag=CHANGE,
        change_message=message,
    )


def overview(request):
    user = request.user
    cards = []

    def card(name, qs, link):
        cards.append((name, qs.count(), "/admin/desk/" + link))

    ctx = {"cards": cards, "preview": not settings.PRODUCTION}
    if user.has_perm("desk.view_enquiry"):
        qs = scoped(user).filter(archived=False)
        card(
            "New enquiries",
            qs.filter(stage__name="New"),
            "enquiry/?stage__id__exact="
            + str(Stage.objects.filter(name="New").values_list("pk", flat=True).first() or 0)
            + "&archived__exact=0",
        )
        ctx["stages"] = qs.values("stage__name").annotate(n=Count("pk")).order_by("stage__name")
    if user.has_perm("desk.view_appointment"):
        upcoming = Appointment.objects.filter(
            slot__start__gte=timezone.now(), status__in=ACTIVE
        ).order_by("slot__start")
        card("Upcoming appointments", upcoming, "appointment/")
        ctx["next"] = upcoming.select_related("slot", "slot__advocate")[:4]
    if user.has_perm("desk.view_application"):
        card(
            "New applications",
            Application.objects.filter(status="new", archived=False),
            "application/?status__exact=new",
        )
        if user.has_perm("desk.view_entry"):
            card("Open roles", Entry.objects.jobs(), "entry/?kind__exact=job")
        else:
            cards.append(("Open roles", Entry.objects.jobs().count(), "/careers/"))
    if user.has_perm("desk.view_entry"):
        card(
            "Awaiting review",
            Entry.objects.filter(reviewed=False).exclude(status="archived"),
            "entry/?reviewed__exact=0",
        )
        card(
            "Published",
            Entry.objects.filter(status="published", publish_at__lte=timezone.now()),
            "entry/?status__exact=published",
        )
    if user.has_perm("desk.view_settings"):
        cfg = Settings.objects.first()
        ctx["missing"] = cfg.missing() if cfg else ["Run seed"]
        ctx["inbox"] = Notice.objects.filter(sent=None, client=False).order_by("-created")[:6]
        ctx["billing"] = Payment.objects.values("state").annotate(n=Count("pk")).order_by("state")
    ctx["log"] = LogEntry.objects.filter(user=user).order_by("-action_time")[:5]
    return ctx


def admin_page(request, title, **context):
    return render(
        request, "admin/desk.html", dict(admin.site.each_context(request), title=title, **context)
    )


def calendar_view(req):
    if not req.user.has_perm("desk.view_slot"):
        raise PermissionDenied
    try:
        first = date.fromisoformat(
            req.GET.get("month", timezone.localdate().strftime("%Y-%m")) + "-01"
        )
    except ValueError:
        first = timezone.localdate().replace(day=1)
    if not 1900 <= first.year <= 2200:
        raise Http404
    end = (first + timedelta(days=32)).replace(day=1)
    cells = {
        day: []
        for week in calendar.Calendar().monthdatescalendar(first.year, first.month)
        for day in week
    }
    for s in (
        Slot.objects.filter(start__date__gte=first, start__date__lt=end)
        .prefetch_related("appointments")
        .select_related("advocate")
    ):
        booked = next((x for x in s.appointments.all() if x.status in ACTIVE), None)
        cells[timezone.localdate(s.start)].append((s, booked))
    return admin_page(
        req,
        "Appointment calendar",
        cells=cells,
        month=first,
        prev=first - timedelta(days=1),
        after=end,
    )


def safe_cell(value):
    s = str(value if value is not None else "")
    return (
        "'" + s
        if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\t", "\n", "\r"))
        else s
    )


def export(rows, name):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    writer = csv.writer(response)
    for row in rows:
        writer.writerow(list(map(safe_cell, row)))
    return response


def reports(req):
    user = req.user
    if not any(
        user.has_perm(f"desk.view_{x}") for x in ("application", "appointment", "enquiry", "metric")
    ):
        raise PermissionDenied
    today = timezone.localdate()
    try:
        start = parse_date(req.GET.get("from", "")) or today - timedelta(days=29)
        end = parse_date(req.GET.get("to", "")) or today
    except ValueError:
        return HttpResponse("Invalid dates", status=400)
    if end < start or (end - start).days > 1095:
        return HttpResponse("Choose a range of up to three years.", status=400)
    report = {}
    for key, qs, field in [
        ("enquiry", scoped(user), "stage__name"),
        ("appointment", Appointment.objects.all(), "status"),
        ("application", Application.objects.all(), "status"),
    ]:
        if not user.has_perm("desk.view_" + key):
            continue
        qs = qs.filter(created__date__range=(start, end))
        report[key.title() + " activity"] = list(
            qs.annotate(day=TruncDate("created"))
            .values("day")
            .annotate(n=Count("pk"))
            .order_by("day")
            .values_list("day", "n")
        )
        report[key.title() + " status"] = list(
            qs.values(field).annotate(n=Count("pk")).order_by("-n").values_list(field, "n")
        )
        if key == "enquiry":
            report["Enquiries by service"] = list(
                qs.values("service__title")
                .annotate(n=Count("pk"))
                .order_by("-n")
                .values_list("service__title", "n")
            )
    if user.has_perm("desk.view_metric"):
        report["Page requests"] = list(
            Metric.objects.filter(date__range=(start, end))
            .values("entry__title")
            .annotate(n=Sum("views"))
            .order_by("-n")
            .values_list("entry__title", "n")
        )
    if req.GET.get("csv"):
        audit(user, user, "Exported aggregate report")
        return export(
            [("Group", "Value", "Count")]
            + [(name, key, n) for name, data in report.items() for key, n in data],
            "report",
        )
    return admin_page(req, "Activity reports", report=report, start=start, end=end)


def document(req, pk, field):
    if not req.user.has_perm("desk.view_application"):
        raise PermissionDenied
    if field not in ("resume", "letter"):
        raise Http404
    application = get_object_or_404(Application, pk=pk)
    file = getattr(application, field)
    if not file:
        raise Http404
    audit(req.user, application, "Downloaded " + field)
    try:
        return FileResponse(
            file.open("rb"),
            as_attachment=True,
            filename=application.reference + "-" + field + ".pdf",
            content_type="application/pdf",
        )
    except FileNotFoundError:
        raise Http404


class Invite(forms.Form):
    username = forms.SlugField(max_length=90)
    email = forms.EmailField()
    role = forms.ModelChoiceField(Group.objects.all())

    def clean(self):
        data = super().clean()
        if (
            User.objects.filter(email__iexact=data.get("email")).exists()
            or User.objects.filter(username__iexact=data.get("username")).exists()
        ):
            raise forms.ValidationError("Email or username already in use.")
        return data


@transaction.atomic
def invite(req):
    if not req.user.is_superuser:
        raise PermissionDenied
    form = Invite(req.POST or None)
    if form.is_valid():
        data = form.cleaned_data
        user = User.objects.create_user(
            data["username"], data["email"], secrets.token_urlsafe(50), is_staff=True
        )
        user.groups.add(data["role"])
        reset = PasswordResetForm({"email": user.email})
        if reset.is_valid():
            reset.save(
                domain_override=settings.ORIGIN.split("//")[-1],
                use_https=settings.ORIGIN.startswith("https"),
                request=req,
            )
        audit(req.user, user, "Created staff invitation")
        messages.success(
            req,
            "Invitation queued. Enrol an authenticator before first sign-in when MFA is required.",
        )
        return redirect("admin:index")
    return admin_page(req, "Invite staff", invite=form)
