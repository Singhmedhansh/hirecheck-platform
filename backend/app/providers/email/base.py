"""Email sending providers. Never marks an email sent unless the provider confirms acceptance."""
from __future__ import annotations

import asyncio
import base64
import json
import secrets
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage as MimeMessage
from email.utils import formataddr, make_msgid, parseaddr
from urllib.parse import quote, urlencode

import httpx


@dataclass
class Attachment:
    filename: str
    data: bytes
    mime: str = "application/octet-stream"


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    body: str
    from_name: str = ""
    from_email: str = ""
    reply_to: str = ""
    idempotency_key: str = ""
    attachments: list[Attachment] = field(default_factory=list)


@dataclass
class SendResult:
    status: str  # SENT | FAILED | UNKNOWN
    message_id: str = ""
    error: str = ""


def _mime(msg: OutgoingEmail) -> MimeMessage:
    m = MimeMessage()
    m["To"] = msg.to
    m["Subject"] = msg.subject
    if msg.from_email:
        m["From"] = formataddr((msg.from_name, msg.from_email)) if msg.from_name else msg.from_email
    if msg.reply_to:
        m["Reply-To"] = msg.reply_to
    m["Message-ID"] = make_msgid(domain="hirecheck.local")
    m.set_content(msg.body)
    for a in msg.attachments:
        main, _, sub = (a.mime or "application/octet-stream").partition("/")
        m.add_attachment(a.data, maintype=main, subtype=sub or "octet-stream", filename=a.filename)
    return m


# --------------------------- Gmail (OAuth, gmail.send) ---------------------------
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GMAIL_SEND = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
GMAIL_SCOPES = "https://www.googleapis.com/auth/gmail.send openid email"


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(__import__("hashlib").sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def google_auth_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": GMAIL_SCOPES, "access_type": "offline", "prompt": "consent",
         "state": state, "code_challenge": challenge, "code_challenge_method": "S256", "include_granted_scopes": "true"}
    return f"{GOOGLE_AUTH}?{urlencode(q, quote_via=quote)}"


async def google_exchange_code(client: httpx.AsyncClient | None, *, client_id: str, client_secret: str, code: str, redirect_uri: str, verifier: str) -> dict:
    c = client or httpx.AsyncClient(timeout=20)
    try:
        r = await c.post(GOOGLE_TOKEN, data={"client_id": client_id, "client_secret": client_secret, "code": code, "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": verifier})
    finally:
        if client is None:
            await c.aclose()
    if r.status_code != 200:
        raise ValueError("Google did not accept the sign-in. Try connecting again.")
    return r.json()


def email_from_id_token(id_token: str) -> str:
    """The token came straight from Google's token endpoint over TLS; we only read the email claim for a label."""
    try:
        payload = id_token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return str(json.loads(base64.urlsafe_b64decode(payload)).get("email", ""))
    except Exception:
        return ""


class GmailProvider:
    name = "gmail"

    def __init__(self, *, client_id: str, client_secret: str, refresh_token: str, account: str = "", client: httpx.AsyncClient | None = None):
        self.client_id, self.client_secret, self.refresh_token, self.account = client_id, client_secret, refresh_token, account
        self._client = client

    async def _access_token(self, c: httpx.AsyncClient) -> str | None:
        r = await c.post(GOOGLE_TOKEN, data={"client_id": self.client_id, "client_secret": self.client_secret, "refresh_token": self.refresh_token, "grant_type": "refresh_token"})
        if r.status_code != 200:
            return None
        return r.json().get("access_token")

    async def send(self, msg: OutgoingEmail) -> SendResult:
        msg.from_email = msg.from_email or self.account
        raw = base64.urlsafe_b64encode(_mime(msg).as_bytes()).decode()
        c = self._client or httpx.AsyncClient(timeout=30)
        try:
            token = await self._access_token(c)
            if not token:
                return SendResult("FAILED", error="Gmail access expired or was revoked. Reconnect Gmail in Settings. Nothing was sent.")
            try:
                r = await c.post(GMAIL_SEND, json={"raw": raw}, headers={"Authorization": f"Bearer {token}"})
            except httpx.TimeoutException:
                return SendResult("UNKNOWN", error="Gmail did not answer in time. The email may or may not have been sent; check your Sent folder.")
            except httpx.HTTPError:
                return SendResult("FAILED", error="Gmail could not be reached. Nothing was sent.")
        except httpx.TimeoutException:
            return SendResult("FAILED", error="Gmail sign-in timed out. Nothing was sent.")
        except httpx.HTTPError:
            return SendResult("FAILED", error="Gmail could not be reached. Nothing was sent.")
        finally:
            if self._client is None:
                await c.aclose()
        if r.status_code == 200:
            return SendResult("SENT", message_id=str(r.json().get("id", "")))
        if r.status_code in (401, 403):
            return SendResult("FAILED", error="Gmail refused to send (permission or quota). Reconnect Gmail or try later. Nothing was sent.")
        if r.status_code == 429:
            return SendResult("FAILED", error="Gmail's sending limit was reached. Try again later. Nothing was sent.")
        if r.status_code >= 500:
            return SendResult("UNKNOWN", error="Gmail had a server error. Check your Sent folder before trying again.")
        return SendResult("FAILED", error="Gmail rejected the message. Nothing was sent.")


# --------------------------- SMTP (app password only) ---------------------------
class SmtpProvider:
    name = "smtp"

    def __init__(self, *, host: str, port: int, username: str, app_password: str, from_name: str = "", use_tls: bool = True, smtp_factory=None):
        self.host, self.port, self.username, self.password, self.from_name, self.use_tls = host, port, username, app_password, from_name, use_tls
        self._factory = smtp_factory

    def _connect(self):
        if self._factory:
            return self._factory(self.host, self.port)
        if self.port == 465:
            return smtplib.SMTP_SSL(self.host, self.port, timeout=20, context=ssl.create_default_context())
        return smtplib.SMTP(self.host, self.port, timeout=20)

    def _send_blocking(self, msg: OutgoingEmail) -> SendResult:
        msg.from_email = msg.from_email or self.username
        msg.from_name = msg.from_name or self.from_name
        mime = _mime(msg)
        stage = "connect"
        try:
            with self._connect() as s:
                if self.use_tls and self.port != 465 and not self._factory:
                    s.starttls(context=ssl.create_default_context())
                stage = "login"
                s.login(self.username, self.password)
                stage = "send"
                s.send_message(mime)
            return SendResult("SENT", message_id=str(mime["Message-ID"]))
        except smtplib.SMTPAuthenticationError:
            return SendResult("FAILED", error="The mail server rejected the app password. Nothing was sent.")
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
            return SendResult("FAILED", error="The mail server refused the sender or recipient. Nothing was sent.")
        except (smtplib.SMTPServerDisconnected, TimeoutError, OSError, smtplib.SMTPException) as e:
            if stage == "send":
                return SendResult("UNKNOWN", error="The connection dropped while sending. Check your Sent folder before trying again.")
            return SendResult("FAILED", error=f"Could not reach the mail server ({type(e).__name__}). Nothing was sent.")

    async def send(self, msg: OutgoingEmail) -> SendResult:
        return await asyncio.get_running_loop().run_in_executor(None, self._send_blocking, msg)

    def test_login(self) -> tuple[bool, str]:
        try:
            with self._connect() as s:
                if self.use_tls and self.port != 465 and not self._factory:
                    s.starttls(context=ssl.create_default_context())
                s.login(self.username, self.password)
            return True, "Signed in to the mail server."
        except smtplib.SMTPAuthenticationError:
            return False, "The mail server rejected the username or app password."
        except Exception as e:
            return False, f"Could not reach the mail server ({type(e).__name__})."


# --------------------------- Resend (platform sender) ---------------------------
RESEND_SEND = "https://api.resend.com/emails"


class ResendProvider:
    """Sends from the platform's verified domain, names the applicant, and routes replies to the applicant."""

    name = "resend"

    def __init__(self, *, api_key: str, sender: str, client: httpx.AsyncClient | None = None):
        self.api_key, self.address, self._client = api_key, parseaddr(sender)[1], client

    async def send(self, msg: OutgoingEmail) -> SendResult:
        label = f"{msg.from_name} via HireCheck" if msg.from_name else "HireCheck"
        payload = {"from": formataddr((label, self.address)), "to": [msg.to], "subject": msg.subject, "text": msg.body}
        if msg.reply_to:
            payload["reply_to"] = msg.reply_to
        if msg.attachments:
            payload["attachments"] = [{"filename": a.filename, "content": base64.b64encode(a.data).decode()} for a in msg.attachments]
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if msg.idempotency_key:
            headers["Idempotency-Key"] = msg.idempotency_key
        c = self._client or httpx.AsyncClient(timeout=30)
        try:
            r = await c.post(RESEND_SEND, json=payload, headers=headers)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            return SendResult("FAILED", error="The email service could not be reached. Nothing was sent.")
        except httpx.HTTPError:
            return SendResult("UNKNOWN", error="The email service did not answer in time. The email may or may not have been sent.")
        finally:
            if self._client is None:
                await c.aclose()
        if r.status_code in (200, 201):
            return SendResult("SENT", message_id=str(r.json().get("id", "")))
        if r.status_code in (401, 403):
            return SendResult("FAILED", error="The email service refused the platform's key or sending domain. Nothing was sent.")
        if r.status_code == 429:
            return SendResult("FAILED", error="The email service's sending limit was reached. Try again later. Nothing was sent.")
        if r.status_code >= 500:
            return SendResult("UNKNOWN", error="The email service had an error. The email may or may not have been sent.")
        return SendResult("FAILED", error="The email service rejected the message. Check the recipient address. Nothing was sent.")


def mailto_url(to: str, subject: str, body: str) -> str:
    return f"mailto:{quote(to)}?subject={quote(subject)}&body={quote(body)}"
