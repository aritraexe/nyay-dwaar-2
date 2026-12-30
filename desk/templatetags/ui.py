from django import template
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join

from desk.i18n import t

register = template.Library()


@register.simple_tag(takes_context=True)
def tr(context, text):
    return t(text, context.get("lang", "en"))


@register.simple_tag
def icon(name):
    return format_html(
        '<svg class="icon" aria-hidden="true"><use href="{}#{}"></use></svg>',
        static("icons.svg"),
        name,
    )


@register.filter
def key(data, k):
    return data.get(k)


@register.filter
def art(asset):
    from django.conf import settings

    return asset.image.url if asset and (asset.approved or not settings.PRODUCTION) else ""


@register.filter
def structured(content):
    lines = iter(content.splitlines())
    parts = []
    for line in lines:
        if line.startswith("## "):
            parts.append(format_html("<h2>{}</h2>", line[3:]))
        elif line.startswith("? "):
            parts.append(
                format_html(
                    "<details><summary>{}</summary><p>{}</p></details>", line[2:], next(lines, "")
                )
            )
        elif line.startswith("- "):
            parts.append(format_html("<p>• {}</p>", line[2:]))
        elif line.strip():
            parts.append(format_html("<p>{}</p>", line))
    return format_html_join("", "{}", ((p,) for p in parts))
