from getpass import getpass

import qrcode
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Enrol a staff member at a trusted terminal in a private session."

    def add_arguments(self, p):
        p.add_argument("username")

    @transaction.atomic
    def handle(self, username, **kwargs):
        user = User.objects.get(username=username, is_staff=True, is_active=True)
        device = TOTPDevice.objects.create(user=user, name="Authenticator", confirmed=False)
        code = qrcode.QRCode()
        code.add_data(device.config_url)
        code.print_ascii(invert=True)
        if not device.verify_token(getpass("Authenticator code: ")):
            raise CommandError("Code rejected. No device enrolled.")
        device.confirmed = True
        device.save()
        self.stdout.write("Authenticator confirmed.")
