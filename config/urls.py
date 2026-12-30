from functools import partial

from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path, re_path

from desk import payments, views

urlpatterns = [
    path("account/reset/", auth.PasswordResetView.as_view(), name="admin_password_reset"),
    path("account/sent/", auth.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path(
        "account/set/<uidb64>/<token>/",
        auth.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "account/complete/",
        auth.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path("admin/preview/<int:preview_id>/", admin.site.admin_view(views.public)),
    path("admin/", admin.site.urls),
    path("images/<str:name>", views.asset),
    path("receipt/", views.thanks),
    path("manage/", views.manage),
    path("payments/hook/", payments.hook),
    path("robots.txt", views.robots),
    path("sitemap.xml", views.sitemap),
]
for code in ("hi", "pa", "en"):
    base = "" if code == "en" else code + "/"
    urlpatterns += [
        path(base, views.public, {"lang": code}),
        path(
            base + "careers/<slug:slug>/apply/",
            views.public,
            {"lang": code, "folder": "careers", "applying": True},
        ),
        re_path(
            "^"
            + base
            + r"(?:(?P<folder>services|areas|advocates|careers|knowledge)/)?(?P<slug>[-a-z0-9_]+)/$",
            views.public,
            {"lang": code},
        ),
    ]
handler400 = partial(views.error, code=400)
handler403 = partial(views.error, code=403)
handler404 = views.error
handler500 = partial(views.error, code=500)
