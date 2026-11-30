import html
import smtplib
from collections.abc import Mapping
from dataclasses import dataclass
from email.message import EmailMessage

from scraper.models import Alert


@dataclass
class SmtpSettings:
    host: str
    port: int
    user: str | None
    password: str | None
    sender: str
    recipients: list[str]

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "SmtpSettings | None":
        """Returnerar None om SMTP_HOST eller ALERT_EMAIL_TO saknas."""
        host = env.get("SMTP_HOST", "").strip()
        recipients = [r.strip() for r in env.get("ALERT_EMAIL_TO", "").split(",") if r.strip()]
        if not host or not recipients:
            return None
        user = env.get("SMTP_USER", "").strip() or None
        return cls(
            host=host,
            port=int(env.get("SMTP_PORT", "").strip() or 587),
            user=user,
            password=env.get("SMTP_PASSWORD") or None,
            sender=env.get("ALERT_EMAIL_FROM", "").strip() or user or recipients[0],
            recipients=recipients,
        )


def build_message(
    alerts: list[Alert],
    sender: str,
    recipients: list[str],
    subject_prefix: str = "[LLM-tracker]",
    dashboard_url: str = "",
) -> EmailMessage:
    message = EmailMessage()
    subject = alerts[0].title if len(alerts) == 1 else f"{len(alerts)} nya larm"
    message["Subject"] = f"{subject_prefix} {subject}".strip()
    message["From"] = sender
    message["To"] = ", ".join(recipients)

    text = [f"{a.title}\n{a.message}\n{a.url}\nRegel: {a.rule}\n" for a in alerts]
    items = [
        f'<li><a href="{html.escape(a.url, quote=True)}"><strong>{html.escape(a.title)}</strong>'
        f"</a><br>{html.escape(a.message)}<br><small>Regel: {html.escape(a.rule)}</small></li>"
        for a in alerts
    ]
    footer_text = f"\nDashboard: {dashboard_url}\n" if dashboard_url else ""
    footer_html = (
        f'<p><a href="{html.escape(dashboard_url, quote=True)}">Öppna dashboarden</a></p>'
        if dashboard_url
        else ""
    )
    message.set_content("\n".join(text) + footer_text)
    message.add_alternative(f"<ul>{''.join(items)}</ul>{footer_html}", subtype="html")
    return message


def send(message: EmailMessage, settings: SmtpSettings) -> None:
    if settings.port == 465:
        smtp = smtplib.SMTP_SSL(settings.host, settings.port, timeout=30)
    else:
        smtp = smtplib.SMTP(settings.host, settings.port, timeout=30)
    with smtp:
        if settings.port != 465:
            smtp.starttls()
        if settings.user and settings.password:
            smtp.login(settings.user, settings.password)
        smtp.send_message(message)
