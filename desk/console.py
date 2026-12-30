from django.conf import settings
from django.contrib.admin import AdminSite
from django_otp.admin import OTPAdminAuthenticationForm, OTPAdminSite


class StaffLogin(OTPAdminAuthenticationForm):
    def clean_otp(self, user):
        # Only choose a device after password verification. Never send the password back.
        if user and not self.cleaned_data.get("otp_device"):
            choices = self.device_choices(user)
            if len(choices) == 1:
                self.cleaned_data["otp_device"] = choices[0][0]
        try:
            return super().clean_otp(user)
        finally:
            self.fields["password"].widget.render_value = False


class Console(OTPAdminSite if settings.REQUIRE_MFA else AdminSite):
    if settings.REQUIRE_MFA:
        login_form = StaffLogin
        login_template = "admin/otp.html"
    site_header = "Nyay Dwaar"
    site_title = "Practice desk"
    index_title = "Practice overview"

    def __init__(self, name="admin"):
        super().__init__(name)

    def get_urls(self):
        from django.urls import path

        from . import reports

        return [
            path("calendar/", self.admin_view(reports.calendar_view), name="calendar"),
            path("reports/", self.admin_view(reports.reports), name="reports"),
            path(
                "document/<int:pk>/<str:field>/", self.admin_view(reports.document), name="document"
            ),
            path("invite/", self.admin_view(reports.invite), name="invite"),
        ] + super().get_urls()

    def index(self, request, extra_context=None):
        from .reports import overview

        return super().index(request, overview(request))
