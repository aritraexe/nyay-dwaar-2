from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from desk.models import Application, Appointment, Counter, Enquiry, Notice, Settings
from desk.workflows import notify


class Command(BaseCommand):
    help = "Expire abandoned holds and purge archived records. Purging requires --purge."

    def add_arguments(self, p):
        p.add_argument("--purge", action="store_true")

    @transaction.atomic
    def handle(self, purge, **kwargs):
        now = timezone.now()
        cfg = Settings.objects.get(pk=1)
        Counter.objects.filter(created__lt=now - timedelta(hours=1)).delete()
        for record in Appointment.objects.select_for_update(of=("self",)).filter(
            status="awaiting_payment", created__lt=now - timedelta(minutes=30), payment__isnull=True
        ):
            record.status = "expired"
            record.save()
            notify(record, "Appointment hold expired")
        if purge:
            for model, days in [
                (Enquiry, cfg.retention_days),
                (Appointment, cfg.retention_days),
                (Application, cfg.recruitment_days),
            ]:
                records = model.objects.filter(
                    archived=True, created__lt=now - timedelta(days=days)
                )
                if model == Appointment:
                    records = records.filter(
                        payment=None, status__in=["expired", "cancelled", "completed"]
                    )
                Notice.objects.filter(reference__in=records.values("reference")).delete()
                self.stdout.write(f"{model.__name__} deleted {records.delete()[0]}")
            Notice.objects.filter(sent__lt=now - timedelta(days=30)).delete()
            call_command("clearsessions")
