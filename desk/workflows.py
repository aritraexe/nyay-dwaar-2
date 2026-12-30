from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import ACTIVE, Appointment, Entry, Notice, Slot


def notify(record, event):
    Notice.objects.bulk_create(
        [Notice(reference=record.reference, event=event, client=client) for client in (False, True)]
    )


def available(site):
    now = timezone.now()
    slots = (
        Slot.objects.filter(
            enabled=True,
            start__gte=now + timedelta(hours=site.lead_hours),
            start__lte=now + timedelta(days=site.horizon_days),
        )
        .filter(Q(advocate=None) | Q(advocate__in=Entry.objects.public()))
        .exclude(appointments__status__in=ACTIVE)
    )
    if settings.PRODUCTION:
        slots = slots.filter(demo=False)
        if not site.office:
            slots = slots.filter(mode="online")
    return slots.select_related("advocate") if site.bookings else slots.none()


def book(data, site):
    with transaction.atomic():
        slot = Slot.objects.select_for_update().get(pk=data["slot"].pk)
        if not available(site).filter(pk=slot.pk).exists():
            raise Slot.DoesNotExist
        item = Appointment.objects.create(
            **data, status="awaiting_payment" if site.fee else "confirmed", fee=site.fee
        )
        notify(item, "Appointment " + item.get_status_display())
        return item
