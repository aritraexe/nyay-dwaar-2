from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from desk.models import Entry, Notice, Settings, Translation
from desk.views import site_ready


class Command(BaseCommand):
    help = "Read-only preflight for publication"

    def handle(self, **kwargs):
        cfg = Settings.objects.get(pk=1)
        problems = []
        if not settings.PRODUCTION:
            problems.append("Preview environment")
        if not cfg.approved or not site_ready(cfg):
            problems.append("Website or required pages unapproved")
        if not settings.EMAIL_HOST or settings.DEFAULT_FROM_EMAIL.endswith(".invalid"):
            problems.append("SMTP")
        if Entry.objects.filter(kind="service", status="published", reviewed=True).count() < 35:
            problems.append("Initial service approvals")
        if cfg.payments and not (
            settings.LIVE_PAYMENTS_APPROVED
            and settings.STRIPE_KEY
            and settings.STRIPE_WEBHOOK_SECRET
        ):
            problems.append("Payment activation")
        if Notice.objects.filter(attempts__gte=5, sent=None).exists():
            problems.append("Undelivered notifications")
        self.stdout.write("Unconfirmed settings: " + ", ".join(cfg.missing()))
        for lang in ("hi", "pa"):
            self.stdout.write(
                f"{lang} approved translations: {Translation.objects.filter(state='approved', language=lang).count()}"
            )
        if problems:
            raise CommandError(", ".join(problems))
        self.stdout.write("Automated checks passed. Manual release sign-off is still required.")
