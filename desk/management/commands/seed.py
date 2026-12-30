import csv
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from desk.models import (
    Entry,
    Settings,
    Slot,
    Stage,
    Translation,
)


def rows(name):
    with (Path(__file__).resolve().parents[2] / "data" / f"{name}.psv").open() as file:
        yield from csv.reader(file, delimiter="|")


def create(kind, title, summary, body="", slug=None, **kwargs):
    return Entry.objects.get_or_create(
        slug=slug or slugify(title),
        defaults=dict(
            kind=kind, title=title, summary=summary, body=body, status="preview", **kwargs
        ),
    )[0]


def localise(entry, hi, pa, h="", p=""):
    for lang, title, summary in [("hi", hi, h), ("pa", pa, p)]:
        content = ("स्पष्टता से" if lang == "hi" else "ਸਪਸ਼ਟਤਾ ਨਾਲ") if entry.slug == "home" else ""
        Translation.objects.get_or_create(
            entry=entry,
            language=lang,
            defaults=dict(
                title=title,
                summary=summary,
                body=content,
                state="pending" if summary and (not entry.body or content) else "incomplete",
            ),
        )


def roles():
    models = ["entry", "translation", "asset", "redirect"]
    rules = {
        "Content Editor": models,
        "Enquiry Manager": ["enquiry", "update", "appointment", "slot"],
        "Recruitment Manager": ["application"],
        "Advocate": ["enquiry", "update"],
        "Administrator": models
        + ["settings", "application", "enquiry", "update", "stage", "slot", "appointment"],
    }
    for role, allowed in rules.items():
        group, created = Group.objects.get_or_create(name=role)
        if not created:
            continue
        codes = {
            f"{action}_{model}"
            for model in allowed
            for action in ("view", "change", "add")
            if not (action == "add" and model in ["settings", "application", "enquiry"])
        }
        if role == "Administrator":
            codes.update(
                [
                    "approve_entry",
                    "view_payment",
                    "view_paymentevent",
                    "view_notice",
                    "view_metric",
                    "delete_application",
                    "delete_asset",
                ]
            )
        if role == "Recruitment Manager":
            codes.add("delete_application")
        if role in ("Enquiry Manager", "Administrator"):
            codes.add("view_stage")
        group.permissions.set(
            Permission.objects.filter(content_type__app_label="desk", codename__in=codes)
        )


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--demo", action="store_true")

    @transaction.atomic
    def handle(self, *args, **kwargs):
        roles()
        Settings.objects.get_or_create(pk=1)
        for name in ["New", "Assigned", "In progress", "Waiting for reply", "Resolved"]:
            Stage.objects.get_or_create(name=name)
        for slug, title, hi, pa, summary, h, p, body in rows("pages"):
            localise(
                create("page", title, summary, body.replace("\\n", "\n"), slug=slug), hi, pa, h, p
            )
        cats = []
        for i, (en, hi, pa, icon) in enumerate(
            [
                ("Documentation", "दस्तावेज़", "ਦਸਤਾਵੇਜ਼", "scroll-text"),
                ("Dispute resolution", "विवाद समाधान", "ਵਿਵਾਦ ਨਿਪਟਾਰਾ", "scale"),
                ("Business & finance", "व्यापार और वित्त", "ਵਪਾਰ ਅਤੇ ਵਿੱਤ", "landmark"),
                ("Consumer & cyber", "उपभोक्ता और साइबर", "ਖਪਤਕਾਰ ਅਤੇ ਸਾਈਬਰ", "shield-check"),
                ("Family & personal", "परिवार और व्यक्तिगत", "ਪਰਿਵਾਰ ਅਤੇ ਨਿੱਜੀ", "users-round"),
                ("Property & land", "संपत्ति और भूमि", "ਜਾਇਦਾਦ ਅਤੇ ਜ਼ਮੀਨ", "house"),
            ]
        ):
            cat = create(
                "category", en, "Explore services in " + en.lower() + ".", position=i, tags=icon
            )
            localise(cat, hi, pa)
            cats.append(cat)
        services = []
        for i, (title, cat, hi, pa, summary, process, docs, q, a, related) in enumerate(
            rows("services")
        ):
            entry = create(
                "service",
                title,
                summary,
                f"## What to consider\n{process}\n## Records to have ready\n{docs}\n? {q}\n{a}",
                position=i,
                category=cats[int(cat) - 1],
                featured=i in (6, 11, 15, 31, 8, 12),
            )
            localise(entry, hi, pa)
            services.append((entry, related))
        for entry, links in services:
            if not entry.links.exists():
                entry.links.set([services[int(i) - 1][0] for i in links.split(",")])
        for i, (title, summary, body, links, topic) in enumerate(
            [
                (
                    "Preparing for your first legal consultation",
                    "A one-page brief can help you use a short meeting well.",
                    "## Put the nearest date first\nIf a notice asks for a response on Friday, write that above the history. Include the date you received it and how it arrived. Keep the envelope or delivery record.\n## Use three columns\nOn a separate page write the date, what happened and the record that supports it. Mark uncertain dates as estimates. Include events that complicate your account.\n## Finish with decisions\nList two things you want to decide. Ask what must happen first, what it would cost and who is responsible for following up.",
                    [24, 30],
                    "Consultations",
                ),
                (
                    "Reading a notice without missing a deadline",
                    "How to separate a demand from a direction and preserve the record.",
                    "## Keep the complete communication\nSave the cover message, annexures and proof of delivery. Avoid adding notes to the original. Verify the sender using an independent contact route before following payment instructions.\n## Identify the requested action\nWrite down exactly who is asked to do what, by which date, and before which authority. The date on a letter and the date it was served can differ. Do not calculate a deadline from a summary alone.\n## Before replying\nGather previous exchanges and seek timely advice on the correct response route. A call to the sender may leave formal obligations unchanged.",
                    [26, 10, 17],
                    "Disputes",
                ),
                (
                    "Before paying a property deposit",
                    "Questions to bring to a title and agreement review.",
                    "## Identify the property\nCompare the plot or unit number, boundaries and area in the proposed agreement with the title records. Ask about any mismatch before paying.\n## Check the seller’s authority\nAsk how ownership passed to the seller and who else may need to consent. If an agent is signing, check the scope of the written authority.\n## Read the exit terms\nFind out what happens to the deposit if a title issue remains unresolved or financing fails. Record agreed conditions in writing and retain proof of each payment.",
                    [32, 33, 31],
                    "Property",
                ),
            ]
        ):
            article = create(
                "article",
                title,
                summary,
                body,
                featured=True,
                role="Guide",
                tags=topic,
                position=i,
                category=services[links[0] - 1][0].category,
            )
            if not article.links.exists():
                article.links.set([services[x - 1][0] for x in links])
        if kwargs["demo"]:
            if settings.PRODUCTION:
                raise CommandError("No demo slots in production.")
            for day in range(1, 6):
                for hour in (10, 14, 16):
                    Slot.objects.get_or_create(
                        start=(timezone.localtime() + timedelta(days=day)).replace(
                            hour=hour, minute=0, second=0, microsecond=0
                        ),
                        advocate=None,
                        defaults={"mode": "in_person" if hour == 14 else "online", "demo": True},
                    )
