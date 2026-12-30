import secrets
import uuid
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models as m
from django.db import transaction
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from PIL import Image, ImageOps


def options(*items):
    return [(key, key.replace("_", " ").title()) for key in items]


class PrivateStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=settings.VAR / "private")

    def url(self, name):
        raise ValueError("Access through authorised download only")


def pdf_name(instance, name):
    return f"{uuid.uuid4().hex}.pdf"


class Counter(m.Model):
    key = m.CharField(max_length=48, primary_key=True)
    created = m.DateTimeField(auto_now_add=True)
    total = m.PositiveIntegerField(default=0)


class Asset(m.Model):
    image = m.FileField(help_text="JPG, PNG or WebP up to 5 MB")
    alt = m.CharField(max_length=180)
    collection = m.CharField(max_length=60, default="Illustrations")
    rights = m.CharField(
        max_length=240,
        help_text="Source and permission for public display. Never upload confidential files.",
    )
    approved = m.BooleanField(
        default=False, help_text="Approved for public use. Re-check after replacement."
    )

    def clean(self):
        if self.image and not self.image._committed:
            try:
                if self.image.size > 5 * 1024**2:
                    raise ValueError()
                im = Image.open(self.image, formats=["JPEG", "PNG", "WEBP"])
                if im.format not in ("PNG", "JPEG", "WEBP") or im.width * im.height > 16000000:
                    raise ValueError()
                im = ImageOps.exif_transpose(im).convert("RGBA")
                im.thumbnail((2200, 2200))
                out = BytesIO()
                im.save(out, "WEBP", quality=86)
                self.image = ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.webp")
            except (OSError, ValueError, Image.DecompressionBombError):
                raise ValidationError("Use a JPG, PNG or WebP up to 5 MB and 16 megapixels.")

    def __str__(self):
        return self.alt


def image_field():
    return m.ForeignKey(Asset, null=True, blank=True, on_delete=m.PROTECT, related_name="+")


class Settings(m.Model):
    brand = m.CharField(default="Nyay Dwaar", max_length=80)
    entity = m.CharField(max_length=150, blank=True)
    registration = m.CharField(max_length=150, blank=True)
    credentials = m.TextField(blank=True)
    founder = m.CharField(max_length=180, blank=True)
    office = m.TextField(blank=True, help_text="Office addresses, one per line")
    locations = m.TextField(blank=True)
    phone = m.CharField(
        max_length=24, blank=True, validators=[RegexValidator(r"^[+0-9 ()-]{7,24}$")]
    )
    whatsapp = m.CharField(
        max_length=16, blank=True, validators=[RegexValidator(r"^[1-9]\d{7,14}$")]
    )
    email = m.EmailField(blank=True)
    internal_email = m.EmailField(blank=True, help_text="Private notification address")
    hours = m.CharField(max_length=200, blank=True)
    social_links = m.TextField(blank=True, help_text="One HTTPS address per line")
    domain = m.URLField(blank=True)
    logo = image_field()
    hero = image_field()
    share = image_field()
    theme = m.CharField(max_length=12, choices=options("light", "dark", "system"), default="light")
    palette = m.CharField(max_length=12, choices=options("forest", "indigo"), default="forest")
    announcement = m.CharField(max_length=200, blank=True)
    sections = m.CharField(
        max_length=70,
        default="services,approach,articles",
        help_text="Order or omit services,approach,articles",
    )
    header = m.CharField(
        max_length=240,
        default="home,about,services,advocates,knowledge,contact",
        help_text="Page slugs in order, separated by commas",
    )
    footer = m.CharField(
        max_length=300,
        default="about,philosophy,why,advocates,careers,services,online,knowledge,faq,contact,privacy,terms,disclaimer",
    )
    hindi = m.BooleanField(default=True)
    punjabi = m.BooleanField(default=True)
    indexing = m.BooleanField(default=False)
    structured_data = m.BooleanField(default=True)
    sitemap = m.BooleanField(default=True)
    bookings = m.BooleanField(default=True)
    require_phone = m.BooleanField(default=False)
    enquiry_prompt = m.CharField(
        max_length=100, blank=True, help_text="Optional extra intake question"
    )
    lead_hours = m.PositiveSmallIntegerField(default=4)
    horizon_days = m.PositiveSmallIntegerField(default=60)
    cancel_hours = m.PositiveSmallIntegerField(default=12, help_text="Minimum notice for changes")
    fee = m.PositiveIntegerField(
        default=0, help_text="INR for a consultation. A non-zero fee requires checkout."
    )
    payments = m.BooleanField(default=False)
    refund_terms = m.TextField(blank=True)
    retention_days = m.PositiveIntegerField(default=180, validators=[MinValueValidator(1)])
    recruitment_days = m.PositiveIntegerField(default=90, validators=[MinValueValidator(1)])
    approved = m.BooleanField(
        default=False,
        help_text="Release approved by client and counsel. Confirm brand, imagery, public data, fees, policies and professional rules.",
    )

    class Meta:
        verbose_name_plural = "Website settings"

    def missing(self):
        return [
            field
            for field in (
                "entity",
                "registration",
                "credentials",
                "founder",
                "logo",
                "office",
                "locations",
                "phone",
                "whatsapp",
                "email",
                "internal_email",
                "hours",
                "social_links",
                "domain",
                "refund_terms",
                "approved",
            )
            if not getattr(self, field)
        ]

    def clean(self):
        from django.core.validators import URLValidator

        for url in self.social_links.splitlines():
            URLValidator(schemes=["https"])(url)
        if not set(self.sections.split(",")) <= {"services", "approach", "articles", ""}:
            raise ValidationError("Unknown homepage section.")
        for nav in [self.header, self.footer]:
            if set(nav.split(",")) - set(
                Entry.objects.filter(kind="page").values_list("slug", flat=True)
            ):
                raise ValidationError("Navigation contains an unknown page.")
        if self.payments and not (
            self.fee
            and self.refund_terms
            and settings.STRIPE_KEY
            and settings.STRIPE_WEBHOOK_SECRET
        ):
            raise ValidationError("Configure checkout credentials, fee and refund policy first.")
        if self.approved and (
            not all([self.entity, self.email, self.domain, self.internal_email, self.registration])
            or self.domain.rstrip("/") != settings.ORIGIN
        ):
            raise ValidationError(
                "Confirm the legal entity, registration, origin and contact addresses before approval."
            )

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return self.brand


class Public(m.QuerySet):
    def public(self):
        approved = Q(status="published", reviewed=True)
        if not settings.PRODUCTION:
            approved |= Q(status="preview")
        return self.filter(approved, publish_at__lte=timezone.now())

    def jobs(self):
        return self.public().filter(
            Q(deadline__isnull=True) | Q(deadline__gte=timezone.localdate()),
            kind="job",
            closed=False,
        )


class Entry(m.Model):
    KINDS = options("page", "category", "service", "advocate", "job", "article")
    kind = m.CharField(max_length=12, choices=KINDS, db_index=True)
    title = m.CharField(max_length=160)
    slug = m.SlugField(unique=True, max_length=140, help_text="Keep core page slugs unchanged.")
    summary = m.CharField(max_length=500)
    body = m.TextField(
        blank=True,
        help_text="Plain text. Use ## for headings, - for lists, ? for FAQ questions, each on a new line.",
    )
    category = m.ForeignKey(
        "self",
        blank=True,
        null=True,
        on_delete=m.PROTECT,
        limit_choices_to={"kind": "category"},
        related_name="members",
    )
    links = m.ManyToManyField(
        "self",
        blank=True,
        symmetrical=False,
        related_name="linked_from",
        help_text="Related services, articles or team members. For team profiles select practice services.",
    )
    image = image_field()
    tags = m.CharField(max_length=200, blank=True)
    featured = m.BooleanField(default=False)
    position = m.PositiveSmallIntegerField(default=100)
    status = m.CharField(
        max_length=12,
        choices=options("draft", "preview", "published", "archived"),
        default="draft",
        db_index=True,
    )
    publish_at = m.DateTimeField(default=timezone.now)
    updated = m.DateTimeField(auto_now=True)
    reviewed = m.BooleanField(
        default=False,
        help_text="Client and legal review complete for this version, including credentials and publication rights.",
    )
    author = m.ForeignKey(
        "self",
        blank=True,
        null=True,
        on_delete=m.PROTECT,
        limit_choices_to={"kind": "advocate"},
        related_name="written",
    )
    role = m.CharField(
        max_length=90, blank=True, help_text="Practice role, job type or article format"
    )
    qualifications = m.TextField(blank=True)
    enrolment = m.CharField(max_length=100, blank=True)
    experience = m.CharField(max_length=150, blank=True)
    languages = m.CharField(max_length=150, blank=True)
    deadline = m.DateField(blank=True, null=True)
    closed = m.BooleanField(default=False)
    require_letter = m.BooleanField(default=False)
    location = m.CharField(max_length=150, blank=True)
    seo_title = m.CharField(max_length=100, blank=True)
    description = m.CharField(max_length=200, blank=True)
    canonical = m.URLField(blank=True)
    share = image_field()
    noindex = m.BooleanField(default=False)
    objects = Public.as_manager()

    class Meta:
        ordering = ["position", "title"]
        permissions = [("approve_entry", "Approve content for release")]
        verbose_name_plural = "Pages & publications"

    def clean(self):
        if self.kind == "page" and self.slug in (
            "admin",
            "hi",
            "pa",
            "manage",
            "receipt",
            "images",
            "account",
            "payments",
            "static",
        ):
            raise ValidationError("Choose a slug outside reserved site routes.")
        if self.status == "published":
            if not self.reviewed:
                raise ValidationError("Legal approval is required to publish.")
            if self.kind in ("job", "service", "article", "advocate") and not self.body:
                raise ValidationError("Add substantive content first.")
            if self.kind == "advocate" and not self.role:
                raise ValidationError("Specify the verified role.")
            if any(image and not image.approved for image in (self.image, self.share)):
                raise ValidationError("Approve the image first.")
        if self.kind == "service" and not self.category_id:
            raise ValidationError("Choose a practice category.")

    def __str__(self):
        return self.title

    def path(self, lang="en"):
        root = "/" if lang == "en" else f"/{lang}/"
        if self.kind == "page":
            return root + ("" if self.slug == "home" else self.slug + "/")
        folder = {
            "service": "services",
            "category": "areas",
            "job": "careers",
            "advocate": "advocates",
            "article": "knowledge",
        }[self.kind]
        return f"{root}{folder}/{self.slug}/"

    def get_absolute_url(self):
        return self.path()


class Translation(m.Model):
    entry = m.ForeignKey(Entry, on_delete=m.CASCADE, related_name="translations")
    language = m.CharField(max_length=3, choices=[("hi", "Hindi"), ("pa", "Punjabi")])
    title = m.CharField(max_length=160, blank=True)
    summary = m.CharField(max_length=500, blank=True)
    body = m.TextField(blank=True)
    seo_title = m.CharField(max_length=100, blank=True)
    description = m.CharField(max_length=200, blank=True)
    state = m.CharField(
        choices=options("incomplete", "pending", "approved"), default="incomplete", max_length=12
    )

    class Meta:
        unique_together = [("entry", "language")]

    def clean(self):
        if self.state != "incomplete" and not (
            self.title and self.summary and (self.body or not self.entry.body)
        ):
            raise ValidationError("Complete the translation before review.")

    def __str__(self):
        return f"{self.entry} ({self.language})"


class Redirect(m.Model):
    old_path = m.CharField(
        max_length=255, unique=True, validators=[RegexValidator(r"^/[a-z0-9/-]+/$")]
    )
    target = m.ForeignKey(Entry, on_delete=m.CASCADE)

    def __str__(self):
        return self.old_path


def reference():
    return "ND-" + secrets.token_hex(6).upper()


class Record(m.Model):
    reference = m.CharField(default=reference, max_length=18, unique=True, editable=False)
    created = m.DateTimeField(auto_now_add=True, db_index=True)
    name = m.CharField(max_length=120)
    email = m.EmailField()
    phone = m.CharField(
        max_length=25, blank=True, validators=[RegexValidator(r"^\+?[0-9 ()-]{7,24}$")]
    )
    notes = m.TextField(blank=True, help_text="Private staff notes")
    archived = m.BooleanField(default=False)

    class Meta:
        abstract = True
        ordering = ["-created"]

    def __str__(self):
        return self.reference


class Stage(m.Model):
    name = m.CharField(max_length=60, unique=True)

    def __str__(self):
        return self.name


class Enquiry(Record):
    topic = m.CharField(
        choices=options("contact", "consultation", "online", "in_person", "service"),
        max_length=15,
        default="contact",
    )
    service = m.ForeignKey(
        Entry, limit_choices_to={"kind": "service"}, blank=True, null=True, on_delete=m.PROTECT
    )
    message = m.TextField(max_length=2000)
    extra = m.CharField(max_length=300, blank=True)
    stage = m.ForeignKey(Stage, on_delete=m.PROTECT)
    assigned = m.ForeignKey(
        User,
        blank=True,
        null=True,
        on_delete=m.SET_NULL,
        limit_choices_to={"is_staff": True, "is_active": True},
    )
    follow_up = m.DateField(blank=True, null=True)

    class Meta(Record.Meta):
        verbose_name_plural = "Enquiries"


class Update(m.Model):
    enquiry = m.ForeignKey(Enquiry, on_delete=m.CASCADE)
    by = m.ForeignKey(User, on_delete=m.SET_NULL, null=True, editable=False)
    note = m.TextField()
    created = m.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Update {self.pk}"


class Application(Record):
    job = m.ForeignKey(Entry, on_delete=m.PROTECT, limit_choices_to={"kind": "job"})
    resume = m.FileField(storage=PrivateStorage(), upload_to=pdf_name)
    letter = m.FileField(storage=PrivateStorage(), upload_to=pdf_name, blank=True)
    status = m.CharField(
        choices=options("new", "shortlist", "interview", "offer", "declined", "withdrawn"),
        default="new",
        max_length=20,
    )
    interview = m.DateTimeField(blank=True, null=True)


class Slot(m.Model):
    advocate = m.ForeignKey(
        Entry,
        on_delete=m.PROTECT,
        limit_choices_to={"kind": "advocate"},
        blank=True,
        null=True,
        help_text="Leave empty for the general intake calendar.",
    )
    start = m.DateTimeField(db_index=True)
    minutes = m.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(10), MaxValueValidator(180)]
    )
    mode = m.CharField(choices=options("online", "in_person"), max_length=15, default="online")
    enabled = m.BooleanField(default=True)
    demo = m.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["start"]
        constraints = [
            m.UniqueConstraint(fields=["advocate", "start"], name="staff_start"),
            m.UniqueConstraint(fields=["start"], condition=Q(advocate=None), name="general_start"),
        ]

    def clean(self):
        if not self.start or not self.minutes:
            return
        if self.pk and self.appointments.filter(status__in=ACTIVE).exists():
            if (
                Slot.objects.filter(pk=self.pk)
                .exclude(
                    start=self.start, minutes=self.minutes, mode=self.mode, advocate=self.advocate
                )
                .exists()
            ):
                raise ValidationError(
                    "Reschedule current bookings before editing time or provider."
                )
        others = Slot.objects.filter(
            advocate=self.advocate,
            start__lt=self.start + timedelta(minutes=self.minutes),
            start__gt=self.start - timedelta(minutes=180),
        ).exclude(pk=self.pk)
        if any(other.start + timedelta(minutes=other.minutes) > self.start for other in others):
            raise ValidationError("This time overlaps another slot.")

    def __str__(self):
        return f"{timezone.localtime(self.start):%d %b %Y, %H:%M} IST · {self.minutes} min · {self.get_mode_display()} · {self.advocate or 'General intake'}"


ACTIVE = ("confirmed", "awaiting_payment")


class Appointment(Record):
    token = m.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    service = m.ForeignKey(Entry, on_delete=m.PROTECT, limit_choices_to={"kind": "service"})
    slot = m.ForeignKey(Slot, on_delete=m.PROTECT, related_name="appointments")
    status = m.CharField(
        max_length=24,
        choices=options(*ACTIVE, "cancelled", "completed", "expired"),
        default="confirmed",
    )
    fee = m.PositiveIntegerField(default=0)

    class Meta(Record.Meta):
        constraints = [
            m.UniqueConstraint(
                fields=["slot"], condition=Q(status__in=ACTIVE), name="one_active_booking"
            )
        ]

    def clean(self):
        if (
            self.slot_id
            and self.status in ACTIVE
            and Appointment.objects.filter(slot=self.slot, status__in=ACTIVE)
            .exclude(pk=self.pk)
            .exists()
        ):
            raise ValidationError("This slot has already been taken.")


class Payment(m.Model):
    appointment = m.OneToOneField(Appointment, on_delete=m.PROTECT)
    checkout = m.CharField(max_length=240, unique=True)
    transaction = m.CharField(max_length=240, blank=True)
    amount = m.PositiveIntegerField()
    state = m.CharField(max_length=30, default="pending")
    updated = m.DateTimeField(auto_now=True)

    def __str__(self):
        return self.appointment.reference


class PaymentEvent(m.Model):
    event_id = m.CharField(max_length=220, unique=True)
    payment = m.ForeignKey(Payment, on_delete=m.PROTECT)
    outcome = m.CharField(max_length=40)
    created = m.DateTimeField(auto_now_add=True)


class Notice(m.Model):
    reference = m.CharField(max_length=18)
    event = m.CharField(max_length=50)
    created = m.DateTimeField(auto_now_add=True)
    sent = m.DateTimeField(null=True)
    attempts = m.PositiveSmallIntegerField(default=0)
    client = m.BooleanField(default=False)

    def __str__(self):
        return f"{self.event} {self.reference}"


class Metric(m.Model):
    date = m.DateField(default=timezone.localdate)
    entry = m.ForeignKey(Entry, on_delete=m.CASCADE)
    views = m.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("date", "entry")]


@receiver(post_delete, sender=Application)
def remove_private_files(sender, instance, **kwargs):
    for file in [instance.resume, instance.letter]:
        if file:
            transaction.on_commit(lambda f=file: f.storage.delete(f.name))
