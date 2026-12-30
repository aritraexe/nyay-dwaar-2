import ipaddress
import logging

from django.conf import settings
from django.http import HttpResponse
from django.utils.crypto import salted_hmac
from django.utils.timezone import now

log = logging.getLogger("desk")


class Protection:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.TRUST_PROXY and request.headers.get("X-Real-IP"):
            try:
                request.META["REMOTE_ADDR"] = str(
                    ipaddress.ip_address(request.headers["X-Real-IP"])
                )
            except ValueError:
                return HttpResponse(status=400)
        if request.method == "POST" and request.path != "/payments/hook/":
            from django.db.models import F

            from .models import Counter

            bucket = int(now().timestamp() / 600)
            key = salted_hmac(
                "limit",
                str(request.META.get("REMOTE_ADDR"))
                + (":staff:" if request.user.is_staff else ":public:")
                + str(bucket),
            ).hexdigest()
            counter, _ = Counter.objects.get_or_create(key=key)
            limit = 150 if request.user.is_staff else 12
            if not Counter.objects.filter(pk=counter.pk, total__lt=limit).update(
                total=F("total") + 1
            ):
                return HttpResponse("Too many requests. Please wait ten minutes.", status=429)
        response = self.get_response(request)
        if response.status_code >= 500:
            log.error(
                "HTTP %s route=%s",
                response.status_code,
                getattr(request.resolver_match, "url_name", None),
            )
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; img-src 'self' data:; form-action 'self' https://checkout.stripe.com; style-src 'self' 'unsafe-inline'; script-src 'self'"
        )
        if (
            request.path.startswith(("/admin/", "/account/", "/manage/", "/receipt/"))
            or request.method == "POST"
        ):
            response["Cache-Control"] = "no-store, private"
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response
