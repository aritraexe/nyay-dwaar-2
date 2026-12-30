import stripe
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Appointment, Payment, PaymentEvent
from .workflows import notify


def checkout(item):
    base = settings.ORIGIN + "/manage/"
    try:
        session = stripe.checkout.Session.create(
            api_key=settings.STRIPE_KEY,
            idempotency_key="nd-" + item.reference,
            mode="payment",
            payment_method_types=["card"],
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": "inr",
                        "unit_amount": item.fee * 100,
                        "product_data": {"name": "Consultation"},
                    },
                }
            ],
            client_reference_id=item.reference,
            success_url=base,
            cancel_url=base,
        )
        payment, _ = Payment.objects.get_or_create(
            appointment=item, defaults={"amount": item.fee * 100, "checkout": session.id}
        )
        if (
            session.url
            and payment.checkout == session.id
            and session.url.startswith("https://checkout.stripe.com/")
        ):
            return redirect(session.url)
    except stripe.StripeError:
        pass
    return HttpResponse(
        "Checkout unavailable. Return to your appointment and try again.", status=503
    )


@csrf_exempt
@require_POST
@transaction.atomic
def hook(request):
    if not settings.STRIPE_WEBHOOK_SECRET:
        return HttpResponse(status=404)
    try:
        event = stripe.Webhook.construct_event(
            request.body,
            request.headers.get("Stripe-Signature", ""),
            settings.STRIPE_WEBHOOK_SECRET,
        )
        if event.livemode != settings.LIVE_PAYMENTS_APPROVED:
            return HttpResponseBadRequest()
        obj = event.data.object
        if event.type not in (
            "checkout.session.completed",
            "checkout.session.expired",
            "charge.refunded",
        ):
            return HttpResponse(status=204)
        refund = event.type == "charge.refunded"
        if refund and not obj.payment_intent:
            return HttpResponseBadRequest()
        filt = {"transaction": obj.payment_intent} if refund else {"checkout": obj.id}
        lookup = Payment.objects.only("appointment_id").get(**filt)
        item = Appointment.objects.select_for_update().get(pk=lookup.appointment_id)
        payment = Payment.objects.select_for_update().get(pk=lookup.pk)
        if PaymentEvent.objects.filter(event_id=event.id).exists():
            return HttpResponse(status=204)
        if obj.currency != "inr" or payment.amount != (obj.amount if refund else obj.amount_total):
            return HttpResponseBadRequest()
        if refund:
            if payment.state != "refunded":
                payment.state = (
                    "refunded" if obj.amount_refunded == payment.amount else "partially_refunded"
                )
        elif obj.client_reference_id != item.reference:
            return HttpResponseBadRequest()
        elif event.type.endswith("expired"):
            if payment.state == "pending":
                payment.state = "expired"
                if item.status == "awaiting_payment":
                    item.status = "expired"
        elif obj.payment_status == "paid" and payment.state in ("pending", "expired"):
            payment.transaction = obj.payment_intent
            if item.status == "awaiting_payment":
                payment.state = "paid"
                item.status = "confirmed"
            else:
                payment.state = "refund_review"
        else:
            return HttpResponse(status=204)
        payment.save()
        item.save()
        PaymentEvent.objects.create(event_id=event.id, payment=payment, outcome=payment.state)
        notify(item, "Payment " + payment.state.replace("_", " "))
    except (
        ValueError,
        AttributeError,
        KeyError,
        stripe.SignatureVerificationError,
        Payment.DoesNotExist,
    ):
        return HttpResponseBadRequest()
    return HttpResponse(status=204)
