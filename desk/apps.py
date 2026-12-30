from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class DeskConfig(AppConfig):
    name = "desk"
    verbose_name = "Practice management"


class ConsoleConfig(AdminConfig):
    default_site = "desk.console.Console"
