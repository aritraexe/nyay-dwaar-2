import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from html.parser import HTMLParser
from io import BytesIO, StringIO
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit
from xml.etree import ElementTree

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connections, transaction
from django.test import (
    Client,
    TestCase,
    TransactionTestCase,
    override_settings,
    skipUnlessDBFeature,
)
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from PIL import Image
from pypdf import PdfWriter

from .models import (
    Application,
    Appointment,
    Asset,
    Enquiry,
    Entry,
    Notice,
    Payment,
    PaymentEvent,
    Redirect,
    Settings,
    Slot,
    Translation,
)
from .reports import safe_cell
from .workflows import available, book

PERSON = {"name": "QA Example", "email": "test@example.invalid", "consent": "on"}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()
        self.ids = []
        self.headings = 0

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "a" and data.get("href", "").startswith("/"):
            self.urls.add(urlsplit(data["href"]).path)
        if "id" in data:
            self.ids.append(data["id"])
        if tag == "h1":
            self.headings += 1


class Platform(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", demo=True)
        cls.site = Settings.objects.get()
        cls.service = Entry.objects.get(slug="civil-law-services")
        cls.slot = Slot.objects.first()
        cls.owner = User.objects.create_superuser(
            "owner", "qa@example.invalid", "test-only-sign-in-value"
        )

    def role(self, role):
        u = User.objects.create_user(role.replace(" ", ""), is_staff=True)
        u.groups.add(Group.objects.get(name=role))
        return u

    def test_all_public_pages_and_links(self):
        catalogue = Entry.objects.filter(kind="service")
        self.assertEqual(catalogue.count(), 35)
        self.assertEqual(len(set(catalogue.values_list("body", flat=True))), 35)
        urls = set()
        served = set()
        for lang in ("en", "hi", "pa"):
            for e in Entry.objects.all():
                url = e.path(lang)
                with self.subTest(url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.context["entry"].pk, e.pk)
                    self.assertContains(response, 'rel="canonical"')
                    self.assertContains(response, 'hreflang="pa"')
                    parser = Links()
                    parser.feed(response.content.decode())
                    self.assertEqual(parser.headings, 1)
                    self.assertEqual(len(parser.ids), len(set(parser.ids)))
                    urls.update(parser.urls)
                    served.add(url)
                    if e.kind == "service" and lang == "en":
                        self.assertContains(response, e.title)
                        self.assertContains(response, "Records to have ready")
        self.assertFalse(urls - served, urls - served)

    def test_seo_errors(self):
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /")
        self.assertEqual(len(ElementTree.fromstring(self.client.get("/sitemap.xml").content)), 59)
        self.assertEqual(self.client.get("/nowhere/").status_code, 404)
        Redirect.objects.create(old_path="/previous/", target=self.service)
        self.assertRedirects(self.client.get("/previous/"), self.service.path(), status_code=301)

    def test_search_privacy(self):
        for state in ["archived", "draft", "published"]:
            Entry.objects.create(
                title="Hidden term",
                kind="article",
                slug=state,
                summary="Unreleased",
                status=state,
                reviewed=state == "published",
                publish_at=timezone.now() + timedelta(hours=1)
                if state == "published"
                else timezone.now(),
            )
            self.assertEqual(self.client.get(f"/knowledge/{state}/").status_code, 404)
        self.client.post("/contact/", dict(PERSON, message="Hidden term"))
        self.assertNotContains(self.client.get("/search/?q=hidden"), "Hidden term")
        self.assertContains(self.client.get("/search/?q=property"), "Property and Real Estate Law")
        self.assertContains(self.client.get("/hi/search/", {"q": "संपत्ति"}), "संपत्ति और अचल")

    def test_production_release_gate(self):
        with override_settings(PRODUCTION=True):
            self.assertEqual(self.client.get("/").status_code, 503)
            self.assertFalse(Entry.objects.public().exists())
            self.assertFalse(available(self.site).exists())
            self.site.approved = True
            self.site.domain = settings.ORIGIN
            self.site.save()
            Entry.objects.filter(kind="page").update(status="published", reviewed=True)
            self.assertEqual(self.client.get("/").status_code, 200)
            self.assertEqual(self.client.get(self.service.path()).status_code, 404)
            self.assertNotContains(self.client.get("/hi/"), "न्याय की शुरुआत")
            Translation.objects.filter(entry__slug="home", language="hi").update(state="approved")
            self.assertContains(self.client.get("/hi/"), "न्याय की शुरुआत")

    def test_unreviewed_blocked(self):
        self.service.status = "published"
        with self.assertRaises(ValidationError):
            self.service.full_clean()

    def test_enquiry(self):
        self.assertContains(self.client.post("/contact/", {}), "required")
        self.client.post("/contact/", dict(PERSON, message="spam", website="spam"))
        self.assertFalse(Enquiry.objects.exists())
        response = self.client.post(
            "/contact/", dict(PERSON, message="Please reply", service=self.service.pk), follow=True
        )
        record = Enquiry.objects.get()
        self.assertContains(response, record.reference)
        self.assertEqual(record.topic, "service")
        self.assertEqual(Notice.objects.count(), 2)
        self.site.internal_email = "practice@example.invalid"
        self.site.save()
        call_command("dispatch", stdout=StringIO())
        call_command("dispatch", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 2)
        self.assertTrue(all("Please reply" not in x.body for x in mail.outbox))
        self.assertEqual(Client().get("/receipt/").status_code, 404)

    def test_rate_limit_and_csrf(self):
        self.assertEqual(
            Client(enforce_csrf_checks=True).post("/contact/", PERSON).status_code, 403
        )
        for i in range(12):
            self.client.post("/contact/", {})
        self.assertEqual(self.client.post("/contact/", {}).status_code, 429)

    def data(self):
        return dict(PERSON, service=self.service.pk, slot=self.slot.pk, reserve="1")

    def test_book_reschedule_cancel(self):
        response = self.client.post("/consultation/", self.data(), follow=True)
        item = Appointment.objects.get()
        self.assertContains(response, item.reference)
        self.assertNotContains(Client().get("/manage/"), item.reference)
        self.client.post("/consultation/", self.data())
        self.assertEqual(Appointment.objects.count(), 1)
        slot = available(self.site).first()
        self.client.post("/manage/", {"task": "move", "slot": slot.pk})
        item.refresh_from_db()
        self.assertEqual(item.slot, slot)
        self.client.post("/manage/", {"task": "cancel"})
        self.assertFalse(Appointment.objects.exclude(status="cancelled").exists())
        self.assertTrue(available(self.site).filter(pk=slot.pk).exists())

    def test_booking_conflict_and_overlap(self):
        self.client.post("/online/", self.data())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(slot=self.slot, service=self.service)
        with self.assertRaises(ValidationError):
            Slot(start=self.slot.start + timedelta(minutes=5)).full_clean()
        with self.assertRaises(Slot.DoesNotExist):
            book({"slot": self.slot, "service": self.service}, self.site)

    def test_change_window(self):
        self.client.post("/consultation/", self.data())
        self.site.cancel_hours = 200
        self.site.save()
        self.assertEqual(self.client.post("/manage/", {"task": "cancel"}).status_code, 403)

    def test_no_fee_bypass(self):
        self.site.fee = 500
        self.site.save()
        self.client.post("/consultation/", self.data())
        self.assertFalse(Appointment.objects.exists())

    @override_settings(STRIPE_KEY="sk_test_unit", STRIPE_WEBHOOK_SECRET="whsec_local")
    @patch("desk.payments.stripe.checkout.Session.create")
    def test_checkout(self, api):
        self.site.fee = 500
        self.site.payments = True
        self.site.save()
        self.client.post("/consultation/", self.data())
        item = Appointment.objects.get()
        self.assertEqual(item.status, "awaiting_payment")
        api.return_value = SimpleNamespace(id="cs_local", url="https://checkout.stripe.com/test")
        for i in range(2):
            self.assertEqual(self.client.post("/manage/", {"task": "pay"}).status_code, 302)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(
            api.call_args_list[0].kwargs["idempotency_key"],
            api.call_args_list[1].kwargs["idempotency_key"],
        )
        self.assertEqual(
            self.client.post("/payments/hook/", {}, HTTP_STRIPE_SIGNATURE="bad").status_code, 400
        )

        def hook(amount, event_id="evt_test", kind="checkout.session.completed"):
            obj = dict(
                id="cs_local",
                object="checkout.session",
                payment_status="paid",
                amount_total=amount,
                amount=amount,
                amount_refunded=amount,
                currency="inr",
                client_reference_id=item.reference,
                payment_intent="pi_test",
            )
            body = json.dumps(
                dict(id=event_id, object="event", type=kind, livemode=False, data={"object": obj})
            )
            timestamp = int(time.time())
            sig = hmac.new(
                b"whsec_local", f"{timestamp}.{body}".encode(), hashlib.sha256
            ).hexdigest()
            return self.client.post(
                "/payments/hook/",
                body,
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE=f"t={timestamp},v1={sig}",
            )

        self.assertEqual(hook(5).status_code, 400)
        for i in range(2):
            self.assertEqual(hook(50000).status_code, 204)
        self.assertEqual(PaymentEvent.objects.count(), 1)
        item.refresh_from_db()
        self.assertEqual(item.status, "confirmed")
        self.client.post("/manage/", {"task": "cancel"})
        self.assertEqual(Payment.objects.get().state, "refund_review")
        self.assertEqual(hook(50000, "evt2", "charge.refunded").status_code, 204)
        self.assertEqual(Payment.objects.get().state, "refunded")

    def test_jobs_upload_and_privacy(self):
        job = Entry.objects.create(
            kind="job",
            slug="fixture",
            status="preview",
            title="Test role",
            summary="Test",
            body="Responsibilities",
        )
        url = job.path() + "apply/"
        self.assertContains(self.client.get(job.path()), "Apply now")
        self.client.post(url, dict(PERSON, resume=SimpleUploadedFile("test.pdf", b"bad")))
        self.assertFalse(Application.objects.exists())
        buf = BytesIO()
        doc = PdfWriter()
        doc.add_blank_page(width=100, height=100)
        doc.write(buf)
        self.client.post(url, dict(PERSON, resume=SimpleUploadedFile("test.pdf", buf.getvalue())))
        obj = Application.objects.get()
        self.addCleanup(obj.resume.storage.delete, obj.resume.name)
        path = f"/admin/document/{obj.pk}/resume/"
        self.assertEqual(self.client.get("/images/" + obj.resume.name).status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 302)
        self.client.force_login(self.role("Content Editor"))
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.role("Recruitment Manager"))
        self.assertContains(
            self.client.get(f"/admin/desk/application/{obj.pk}/change/"), "Download résumé"
        )
        self.assertEqual(self.client.get(path).status_code, 200)
        job.closed = True
        job.save()
        self.assertEqual(self.client.get(url).status_code, 410)

    def test_assets(self):
        data = BytesIO()
        Image.new("RGB", (10, 10)).save(data, format="PNG")
        image = Asset(
            image=SimpleUploadedFile("test.png", data.getvalue()), alt="Diagram", rights="Unit test"
        )
        image.full_clean()
        image.save()
        self.addCleanup(image.image.storage.delete, image.image.name)
        self.assertTrue(image.image.name.endswith(".webp"))
        self.assertEqual(self.client.get(image.image.url).status_code, 200)
        with override_settings(PRODUCTION=True):
            self.assertEqual(self.client.get(image.image.url).status_code, 404)

    def test_advocate(self):
        profile = Entry.objects.create(
            kind="advocate",
            slug="qa",
            status="preview",
            title="Profile fixture",
            role="Researcher",
            summary="Example",
        )
        profile.links.add(self.service)
        self.assertContains(self.client.get(profile.path()), self.service.title)
        user = self.role("Advocate")
        self.client.post("/contact/", dict(PERSON, message="private"))
        obj = Enquiry.objects.get()
        self.client.force_login(user)
        path = f"/admin/desk/enquiry/{obj.pk}/change/"
        self.assertNotContains(self.client.get(path, follow=True), "private")
        obj.assigned = user
        obj.save()
        self.assertContains(self.client.get(path), "private")

    def test_restricted_staff(self):
        self.client.force_login(self.role("Content Editor"))
        self.assertEqual(self.client.get("/admin/desk/enquiry/").status_code, 403)
        self.assertEqual(self.client.get("/admin/invite/").status_code, 403)
        self.assertEqual(self.client.get("/admin/calendar/").status_code, 403)
        self.assertEqual(self.client.get("/admin/reports/").status_code, 403)
        self.assertEqual(self.client.get("/admin/desk/entry/add/").status_code, 200)

    def test_totp(self):
        device = TOTPDevice.objects.create(user=self.owner, name="Example")
        value = totp(device.bin_key)
        self.assertTrue(device.verify_token(value))
        self.assertFalse(device.verify_token(value))

    def test_login_and_admin(self):
        self.assertEqual(
            self.client.post(
                "/admin/login/", {"username": "owner", "password": "incorrect"}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                "/admin/login/", {"username": "owner", "password": "test-only-sign-in-value"}
            ).status_code,
            302,
        )
        for path in [
            "",
            "calendar/",
            "reports/",
            "reports/?csv=1",
            "invite/",
            "desk/entry/",
            "desk/entry/add/",
            "desk/entry/1/change/",
            "desk/settings/1/change/",
            "desk/enquiry/",
            "desk/appointment/add/",
            "desk/slot/add/",
            "preview/1/",
            "desk/asset/add/",
            "desk/translation/add/",
        ]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get("/admin/" + path).status_code, 200)
        self.assertEqual(safe_cell("=3+3"), "'=3+3")

    def test_reset_and_invite(self):
        self.client.force_login(self.owner)
        data = {
            "username": "staff-test",
            "email": "staff@example.invalid",
            "role": Group.objects.get(name="Administrator").pk,
        }
        self.assertEqual(self.client.post("/admin/invite/", data).status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/account/set/", mail.outbox[0].body)
        self.client.logout()
        self.assertEqual(
            self.client.post("/account/reset/", {"email": data["email"]}).status_code, 302
        )
        self.assertEqual(len(mail.outbox), 2)

    def test_retention(self):
        self.client.post("/contact/", dict(PERSON, message="remove"))
        Enquiry.objects.update(archived=True, created=timezone.now() - timedelta(days=365))
        call_command("maintenance", purge=True, stdout=StringIO())
        self.assertFalse(Enquiry.objects.exists())

    def test_manual_booking_and_notifications(self):
        manager = self.role("Enquiry Manager")
        self.client.force_login(manager)
        response = self.client.post(
            "/admin/desk/appointment/add/",
            dict(PERSON, service=self.service.pk, slot=self.slot.pk, _save="Save"),
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Appointment.objects.get().status, "confirmed")
        self.assertEqual(Notice.objects.count(), 2)
        result = self.client.post(
            "/admin/desk/appointment/add/",
            dict(PERSON, service=self.service.pk, slot=self.slot.pk, _save="Save"),
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_dashboard_links_and_history(self):
        self.client.post("/contact/", dict(PERSON, message="A question"))
        item = Enquiry.objects.get()
        self.client.force_login(self.owner)
        for _, _, path in self.client.get("/admin/").context["cards"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        response = self.client.post(
            f"/admin/desk/enquiry/{item.pk}/change/",
            {
                "stage": item.stage_id,
                "assigned": self.owner.pk,
                "notes": "test staff note",
                "_save": "Save",
                "update_set-INITIAL_FORMS": 0,
                "update_set-TOTAL_FORMS": 1,
                "update_set-0-note": "Test update",
            },
        )
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.assigned, self.owner)
        self.assertTrue(item.update_set.filter(note="Test update").exists())

    def test_appearance_and_editable_content(self):
        from reversion.models import Version

        self.client.force_login(self.owner)
        today = timezone.localdate() - timedelta(days=1)
        values = dict(
            kind="service",
            title="Test service",
            slug="qa-service",
            category=self.service.category_id,
            summary="General context",
            body="## Safe heading\n<script>example</script>",
            position=44,
            status="published",
            reviewed="on",
            publish_at_0=today.isoformat(),
            publish_at_1="12:00:00",
            _save="Save",
        )
        result = self.client.post("/admin/desk/entry/add/", values)
        self.assertEqual(result.status_code, 302)
        item = Entry.objects.get(slug="qa-service")
        self.assertContains(self.client.get(item.path()), "&lt;script&gt;")
        self.assertEqual(Version.objects.get_for_object(item).count(), 1)
        self.client.force_login(self.role("Content Editor"))
        self.assertEqual(
            self.client.post(f"/admin/desk/entry/{item.pk}/change/", values).status_code, 403
        )
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.post(
                f"/admin/desk/entry/{item.pk}/change/",
                dict(values, status="archived", confirm_changes="on"),
            ).status_code,
            302,
        )
        self.assertEqual(self.client.get(item.path()).status_code, 404)
        self.assertEqual(Version.objects.get_for_object(item).count(), 2)

    def test_slot_service_filter_and_session_languages(self):
        response = self.client.get("/consultation/?service=civil-law-services")
        self.assertContains(response, "General intake")
        self.client.post("/consultation/", self.data())
        self.assertContains(self.client.get("/manage/?language=hi"), "पुष्टि हुई")


class ConcurrentBooking(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_two_requests_same_time(self):
        call_command("seed", demo=True)
        slot = Slot.objects.first()
        service = Entry.objects.filter(kind="service").first()
        cfg = Settings.objects.get()
        barrier = Barrier(2)

        def reserve(n):
            try:
                barrier.wait(timeout=10)
                book(
                    {
                        "name": "QA",
                        "email": f"qa{n}@example.invalid",
                        "slot": slot,
                        "service": service,
                    },
                    cfg,
                )
                return True
            except (Slot.DoesNotExist, IntegrityError):
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, [1, 2]))
        self.assertEqual(sum(results), 1)
        self.assertEqual(Appointment.objects.count(), 1)
