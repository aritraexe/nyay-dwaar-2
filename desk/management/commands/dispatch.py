from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from desk.models import Application, Appointment, Enquiry, Notice, Settings


class Command(BaseCommand):
    help = "Deliver outstanding notices. Preview uses a local mail sink."

    def handle(self, **kwargs):
        cfg = Settings.objects.get(pk=1)
        if settings.PRODUCTION and not cfg.approved:
            return
        count = 0
        for key in (
            Notice.objects.filter(sent=None, attempts__lt=5)
            .order_by("created")
            .values_list("pk", flat=True)[:100]
        ):
            with transaction.atomic():
                job = Notice.objects.select_for_update().filter(pk=key, sent=None).first()
                if not job:
                    continue
                item = next(
                    (
                        record
                        for typ in [Appointment, Enquiry, Application]
                        if (record := typ.objects.filter(reference=job.reference).first())
                    ),
                    None,
                )
                if not item:
                    job.delete()
                    continue
                email = item.email if job.client else cfg.internal_email
                if not email:
                    continue
                message = f"{job.event}\nReference {job.reference}\n"
                if not job.client:
                    message += settings.ORIGIN + "/admin/"
                elif isinstance(item, Appointment):
                    message += f"{item.slot}\nCurrent status {item.get_status_display()}\nKeep this appointment link private.\n{settings.ORIGIN}/manage/#{item.token}\n"
                    if item.slot.mode == "in_person":
                        message += cfg.office
                elif isinstance(item, Application) and item.interview:
                    message += f"Interview {timezone.localtime(item.interview):%d %B %Y %H:%M} IST"
                job.attempts += 1
                try:
                    if send_mail(
                        "Nyay Dwaar · " + job.reference,
                        message,
                        settings.DEFAULT_FROM_EMAIL,
                        [email],
                    ):
                        job.sent = timezone.now()
                        count += 1
                except (OSError, ValueError):
                    self.stderr.write(f"Mail unavailable for notice {key}")
                job.save()
        self.stdout.write(f"{count} notifications delivered to configured backend.")
