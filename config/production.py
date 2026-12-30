"""Fail closed if the production process is started without a production environment."""
import os

if os.environ.get("ENVIRONMENT") != "production":
    raise RuntimeError("Production environment not configured")
from .wsgi import application as application  # noqa: E402
