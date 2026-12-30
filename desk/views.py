import json
from datetime import timedelta

from django.conf import settings
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_http_methods

from .forms import Apply, Booking, Contact, suitable
from .i18n import adapt, t
from .models import (
    ACTIVE,
    Application,
    Appointment,
    Asset,
    Enquiry,
    Entry,
    Metric,
    Payment,
    Redirect,
    Settings,
    Slot,
    Stage,
)
from .payments import checkout
from .workflows import available, book, notify

folders = {
    "services": "service",
    "areas": "category",
    "careers": "job",
    "advocates": "advocate",
    "knowledge": "article",
}
navnames = {
    "home": "Home",
    "about": "About",
    "services": "Services",
    "advocates": "Advocates",
    "knowledge": "Knowledge Centre",
    "contact": "Contact",
}


def entries():
    return (
        Entry.objects.public()
        .select_related("image", "category", "share")
        .prefetch_related("translations")
    )


def site_ready(site):
    if not settings.PRODUCTION:
        return True
    if not site.approved or site.domain.rstrip("/") != settings.ORIGIN:
        return False
    needed = set(
        site.header.split(",")
        + site.footer.split(",")
        + [
            "home",
            "privacy",
            "terms",
            "disclaimer",
            "consultation",
            "search",
            "services",
            "advocates",
            "faq",
            "knowledge",
            "online",
            "contact",
            "philosophy",
        ]
    )
    return not needed - set(
        Entry.objects.public().filter(kind="page").values_list("slug", flat=True)
    )


def languages(site):
    return {
        k: v
        for k, v in (("en", "English"), ("hi", "हिन्दी"), ("pa", "ਪੰਜਾਬੀ"))
        if k == "en" or (site.hindi if k == "hi" else site.punjabi)
    }


def context(req, site, lang, entry=None):
    langs = languages(site)
    if lang not in langs:
        raise Http404
    root = "/" if lang == "en" else f"/{lang}/"
    pages = {e.slug: adapt(e, lang) for e in entries().filter(kind="page")}

    def links(data):
        return [pages[key] for key in data.split(",") if key in pages]

    for p in pages.values():
        p.nav = t(navnames.get(p.slug, p.title), lang)
    cats = [adapt(e, lang) for e in entries().filter(kind="category")]
    suffix = req.path[len(root) :]
    versions = {code: ("/" if code == "en" else f"/{code}/") + suffix for code in langs}
    if not entry or req.path.startswith("/admin/"):
        versions = {code: req.path + "?language=" + code for code in langs}
    ctx = dict(
        cfg=site,
        production=settings.PRODUCTION,
        lang=lang,
        root=root,
        langs=langs,
        versions=versions,
        pages=pages,
        header=links(site.header),
        footer=links(site.footer),
        categories=cats,
        origin=settings.ORIGIN,
        entry=entry,
        private=True,
        preview=not settings.PRODUCTION,
    )
    if entry:
        ctx["alternates"] = {
            k: v
            for k, v in versions.items()
            if not settings.PRODUCTION
            or k == "en"
            or any(tr.language == k and tr.state == "approved" for tr in entry.translations.all())
        }
        ctx["private"] = (
            entry.noindex
            or entry.slug in ("search",)
            or suffix.endswith("/apply/")
            or entry.fallback
        )
        ctx["active"] = {
            "service": "services",
            "category": "services",
            "article": "knowledge",
            "advocate": "advocates",
            "job": "careers",
        }.get(entry.kind, entry.slug)
        ctx["canonical"] = (
            entry.canonical if lang == "en" and entry.canonical else settings.ORIGIN + req.path
        )
        data = {
            "@context": "https://schema.org",
            "@type": "Article" if entry.kind == "article" else "WebPage",
            "name": entry.title,
            "description": entry.summary,
            "url": ctx["canonical"],
            "inLanguage": lang,
        }
        if entry.kind == "article":
            data.update(
                headline=entry.title,
                datePublished=entry.publish_at.isoformat(),
                dateModified=entry.updated.isoformat(),
            )
        if entry.slug == "home":
            data.update({"@type": "WebSite", "name": site.brand})
            if site.approved and site.office:
                data["publisher"] = {
                    "@type": "LegalService",
                    "name": site.entity,
                    "address": site.office,
                    "url": site.domain,
                }
        ctx["schema"] = json.dumps(data).replace("<", "\\u003c")
    return ctx


def hit(entry):
    metric, _ = Metric.objects.get_or_create(entry=entry, date=timezone.localdate())
    Metric.objects.filter(pk=metric.pk).update(views=F("views") + 1)


def receipt(req, record):
    req.session["receipt"] = record.reference
    return redirect("/receipt/")


def booking_session(req, item, lang):
    req.session["manage"] = str(item.token)
    req.session["locale"] = lang
    return redirect("/manage/")


def directory(req, ctx, entry, lang):
    slug = entry.slug
    kind = folders.get(slug)
    q = req.GET.get("q", "").strip()[:90]
    cat = req.GET.get("area", "")[:140]
    role = req.GET.get("type", "")[:90]
    tag = req.GET.get("tag", "")[:45]
    items = entries().exclude(slug="search")
    if entry.kind == "category":
        items = items.filter(category=entry, kind="service")
    elif slug == "careers":
        items = items.jobs()
    elif kind:
        items = items.filter(kind=kind)
    elif not q:
        items = items.none()
    if slug == "knowledge":
        items = items.order_by("-featured", "-publish_at")
        ctx["tags"] = sorted(
            {
                key.strip()
                for names in items.values_list("tags", flat=True)
                for key in names.split(",")
                if key.strip()
            }
        )
        ctx["tag"] = tag
        if tag:
            items = items.filter(tags__icontains=tag)
    if cat and kind in ("service", "article"):
        items = items.filter(category__slug=cat)
    if slug in ("careers", "advocates", "knowledge"):
        ctx["types"] = (
            items.exclude(role="").values_list("role", flat=True).order_by("role").distinct()
        )
        if role:
            items = items.filter(role=role)
    if q:
        for term in q.split()[:6]:
            matches = (
                Q(title__icontains=term)
                | Q(summary__icontains=term)
                | Q(body__icontains=term)
                | Q(tags__icontains=term)
                | Q(languages__icontains=term)
                | Q(location__icontains=term)
                | Q(role__icontains=term)
            )
            translated = Q(translations__language=lang) & (
                Q(translations__title__icontains=term)
                | Q(translations__body__icontains=term)
                | Q(translations__summary__icontains=term)
            )
            if settings.PRODUCTION:
                translated &= Q(translations__state="approved")
            items = items.filter(matches | translated).distinct()
    page = Paginator(items, 36).get_page(req.GET.get("page"))
    params = req.GET.copy()
    params.pop("page", None)
    ctx.update(
        items=[adapt(e, lang) for e in page],
        q=q,
        area=cat,
        role=role,
        pager=page,
        params=params.urlencode(),
    )
    if q or cat or role or tag:
        ctx["private"] = True
    elif page.number > 1:
        ctx["canonical"] += f"?page={page.number}"


@require_http_methods(["GET", "HEAD", "POST"])
def public(req, lang="en", folder=None, slug="home", applying=False, preview_id=None):
    site = Settings.objects.select_related("logo", "hero", "share").get(pk=1)
    if not preview_id and not site_ready(site):
        return error(req, code=503)
    if preview_id:
        if not req.user.has_perm("desk.view_entry"):
            return error(req, code=403)
        entry = get_object_or_404(Entry, pk=preview_id)
        slug = entry.slug
    else:
        entry = entries().filter(kind=folders.get(folder, "page"), slug=slug).first()
        if not entry:
            rule = Redirect.objects.filter(
                old_path=req.path, target__in=Entry.objects.public()
            ).first()
            if rule:
                return redirect(rule.target.path(lang), permanent=True)
            raise Http404
    adapt(entry, lang)
    ctx = context(req, site, lang, entry)
    if entry.category_id:
        ctx["topic"] = next((c for c in ctx["categories"] if c.pk == entry.category_id), None)
    if req.method == "POST":
        req.session["locale"] = lang
    if req.method == "GET" and not preview_id and not req.user.is_staff:
        hit(entry)
    post = req.POST if req.method == "POST" else None
    options = dict(site=site, lang=lang)
    template = "detail"
    if applying:
        if not Entry.objects.jobs().filter(pk=entry.pk).exists():
            return error(req, code=410)
        form = Apply(post, req.FILES, job=entry, **options)
        if form.is_valid():
            with transaction.atomic():
                record = Application.objects.create(job=entry, **form.values())
                notify(record, "Application received")
            return receipt(req, record)
        template = "forms"
        ctx.update(form=form, applying=True, private=True)
    elif entry.kind == "page" and slug == "home":
        template = "home"
        ctx.update(
            sections=site.sections.split(","),
            featured=[adapt(e, lang) for e in entries().filter(kind="service", featured=True)[:6]],
            articles=[
                adapt(e, lang)
                for e in entries().filter(kind="article").order_by("-featured", "-publish_at")[:3]
            ],
        )
    elif entry.kind == "category" or (entry.kind == "page" and slug in (*folders, "search")):
        template = "directory"
        directory(req, ctx, entry, lang)
    elif entry.kind == "page" and slug in ("consultation", "online", "contact"):
        template = "forms"
        service = (
            Entry.objects.public().filter(kind="service", slug=req.GET.get("service", "")).first()
        )
        is_booking = slug != "contact"
        mode = "online" if slug == "online" else req.GET.get("mode", "")
        who = req.GET.get("who", "")
        options["initial"] = {"service": service}
        if is_booking:
            times = available(site)
            if mode in ("online", "in_person"):
                times = times.filter(mode=mode)
            if who:
                times = times.filter(advocate__slug=who)
            if service:
                times = times.filter(
                    Q(advocate=None)
                    | Q(advocate__links=service)
                    | ~Q(advocate__links__kind="service")
                ).distinct()
            if site.fee and (
                not site.payments
                or not settings.STRIPE_KEY
                or (settings.PRODUCTION and not settings.LIVE_PAYMENTS_APPROVED)
            ):
                times = times.none()
            reserve = Booking(
                post if post is not None and "reserve" in post else None,
                auto_id="booking_%s",
                slots=times,
                **options,
            )
            if reserve.is_valid():
                try:
                    return booking_session(req, book(reserve.values(), site), lang)
                except (IntegrityError, Slot.DoesNotExist):
                    reserve.add_error("slot", "This time has just been taken. Choose another time.")
            ctx.update(
                reserve=reserve,
                times=times,
                mode=mode,
                who=who,
                people=entries().filter(kind="advocate", slot__in=available(site)).distinct(),
                service=service,
            )
        form = Contact(post if post is not None and "reserve" not in post else None, **options)
        if form.is_valid():
            with transaction.atomic():
                topic = (
                    (mode if mode in ("online", "in_person") else "consultation")
                    if is_booking
                    else ("service" if form.cleaned_data["service"] else "contact")
                )
                record = Enquiry.objects.create(
                    topic=topic, stage=Stage.objects.get_or_create(name="New")[0], **form.values()
                )
                notify(record, "Request received")
            return receipt(req, record)
        ctx.update(form=form, booking=is_booking)
    else:
        related = (
            entries().filter(Q(links=entry) | Q(linked_from=entry) | Q(author=entry)).distinct()
        )
        if entry.kind == "page" and slug in ("about", "why", "philosophy"):
            related = entries().filter(slug__in=["why", "about", "philosophy"]).exclude(pk=entry.pk)
        ctx["related"] = [adapt(e, lang) for e in related]
        if entry.kind == "job":
            ctx["open_job"] = Entry.objects.jobs().filter(pk=entry.pk).exists()
        if entry.author_id:
            ctx["author"] = adapt(entries().filter(pk=entry.author_id).first(), lang)
    if preview_id:
        ctx.update(private=True, editor_preview=True)
    if req.method == "POST" and template != "forms":
        return HttpResponse(status=405)
    return render(req, template + ".html", ctx)


def thanks(req):
    if not req.session.get("receipt"):
        raise Http404
    ctx = context(
        req, Settings.objects.get(pk=1), req.GET.get("language", req.session.get("locale", "en"))
    )
    return render(req, "receipt.html", dict(ctx, reference=req.session["receipt"]))


@require_http_methods(["GET", "POST"])
def manage(req):
    site = Settings.objects.get(pk=1)
    if not site_ready(site):
        return error(req, code=503)
    if req.method == "POST" and "access" in req.POST:
        import uuid

        try:
            item = Appointment.objects.get(token=uuid.UUID(req.POST.get("access", "")))
        except (ValueError, Appointment.DoesNotExist):
            raise Http404
        return booking_session(req, item, "en")
    ctx = context(req, site, req.GET.get("language", req.session.get("locale", "en")))
    if "manage" not in req.session:
        return render(req, "manage.html", ctx)
    with transaction.atomic():
        item = get_object_or_404(
            Appointment.objects.select_for_update(), token=req.session["manage"]
        )
        can_change = item.status in ACTIVE and item.slot.start > timezone.now() + timedelta(
            hours=site.cancel_hours
        )
        slots = available(site)
        if req.method == "POST":
            task = req.POST.get("task")
            if (
                task == "pay"
                and item.status == "awaiting_payment"
                and site.payments
                and settings.STRIPE_KEY
                and (not settings.PRODUCTION or settings.LIVE_PAYMENTS_APPROVED)
            ):
                return checkout(item)
            if task == "forget":
                req.session.pop("manage", None)
                return redirect("/")
            if not can_change:
                return error(req, code=403)
            if task == "cancel":
                item.status = "cancelled"
                item.save()
                Payment.objects.filter(appointment=item, state="paid").update(state="refund_review")
                notify(item, "Appointment cancelled")
                return redirect("/manage/")
            if task == "move":
                key = req.POST.get("slot", "")
                new = (
                    slots.filter(pk=int(key)).first() if key.isdecimal() and len(key) < 12 else None
                )
                if new and suitable(new, item.service):
                    try:
                        with transaction.atomic():
                            item.slot = Slot.objects.select_for_update().get(pk=new.pk)
                            item.save()
                            notify(item, "Appointment rescheduled")
                        return redirect("/manage/")
                    except IntegrityError:
                        item.refresh_from_db()
                ctx["problem"] = "Choose a different time or advocate."
        ctx.update(
            item=item,
            can_change=can_change,
            slots=[s for s in slots if suitable(s, item.service)] if can_change else [],
        )
        return render(req, "manage.html", ctx)


def asset(req, name):
    records = Asset.objects.filter(image=name)
    if settings.PRODUCTION and not (
        req.user.is_staff and req.user.is_verified() and req.user.has_perm("desk.view_asset")
    ):
        records = records.filter(approved=True)
    image = get_object_or_404(records)
    try:
        return FileResponse(image.image.open("rb"), content_type="image/webp")
    except FileNotFoundError:
        raise Http404


def robots(req):
    site = Settings.objects.get(pk=1)
    body = "User-agent: *\nDisallow: /"
    if settings.PRODUCTION and site.indexing and site_ready(site):
        body = "User-agent: *\n" + "".join(
            f"Disallow: /{path}/\n"
            for path in ("admin", "manage", "receipt", "account", "payments")
        )
        if site.sitemap:
            body += "Sitemap: " + settings.ORIGIN + "/sitemap.xml"
    return HttpResponse(body, content_type="text/plain")


def sitemap(req):
    site = Settings.objects.get(pk=1)
    urls = []
    if site.sitemap and site_ready(site):
        for entry in entries().filter(noindex=False).exclude(slug="search"):
            for code in languages(site):
                if code != "en" and not any(
                    x.state == "approved" and x.language == code for x in entry.translations.all()
                ):
                    continue
                urls.append(
                    f"<url><loc>{escape(settings.ORIGIN + entry.path(code))}</loc><lastmod>{entry.updated.date()}</lastmod></url>"
                )
    return HttpResponse(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(urls)
        + "</urlset>",
        content_type="application/xml",
    )


def error(req, exception=None, code=404):
    message = {
        400: "The request could not be read.",
        403: "This request is not authorised. Reload the form and try again.",
        404: "We couldn’t find this page.",
        410: "Applications are closed.",
        500: "Something went wrong. Please try again later.",
        503: "Publication is pending review.",
    }
    return render(req, "error.html", {"code": code, "message": message[code]}, status=code)


def csrf_failure(request, reason=""):
    return error(request, code=403)
