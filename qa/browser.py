"""Create a disposable preview for cross-browser QA. Never targets a remote site."""

import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

base = Path(__file__).resolve().parents[1]
os.chdir(base)
with TemporaryDirectory(dir=base / "var") as dest:
    env = dict(
        os.environ,
        STATE_DIR=dest,
        ENVIRONMENT="preview",
        MFA="0",
        QA_PASSWORD=secrets.token_urlsafe(32),
    )
    for k in ("DATABASE_URL", "CODEX_PREVIEW_HOST", "STRIPE_KEY", "STRIPE_WEBHOOK_SECRET"):
        env.pop(k, None)

    def manage(*args):
        subprocess.run(
            [sys.executable, "manage.py", *args], check=True, env=env, stdout=subprocess.DEVNULL
        )

    manage("migrate", "--noinput")
    manage("seed", "--demo")
    manage(
        "shell",
        "-c",
        "import os; from django.contrib.auth.models import User; User.objects.create_superuser('browser-test','',os.environ['QA_PASSWORD'])",
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    host = f"127.0.0.1:{port}"
    proc = subprocess.Popen([sys.executable, "manage.py", "runserver", host, "--noreload"], env=env)
    try:
        for i in range(60):
            try:
                urllib.request.urlopen("http://" + host + "/robots.txt", timeout=2)
                break
            except OSError:
                time.sleep(0.2)
        subprocess.run(["node", "qa/browser.cjs", host, *sys.argv[1:]], env=env, check=True)
    finally:
        proc.terminate()
        proc.wait()
