"""Authentication flows: Microsoft OAuth2 PKCE (Premium), Offline/Local, and Private Service Notice."""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass

from .constants import (
    DEFAULT_MS_CLIENT_ID,
    HTTP_USER_AGENT,
    MC_ENTITLEMENTS_URL,
    MC_LOGIN_XBOX_URL,
    MC_PROFILE_URL,
    MS_OAUTH_AUTHORIZE_URL,
    MS_OAUTH_SCOPE,
    MS_OAUTH_TOKEN_URL,
    XBOX_AUTH_URL,
    XSTS_AUTH_URL,
)
from .keyring import KeyringUnavailableError, delete_secret, read_secret, store_secret

MS_ACCOUNT_KEY = "microsoft/primary"
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")


@dataclass
class GameAccount:
    kind: str  # "msa" or "offline"
    username: str
    uuid_hex: str
    access_token: str
    expires_at: int = 0
    refresh_token: str = ""

    @property
    def formatted_uuid(self) -> str:
        u = self.uuid_hex.replace("-", "")
        if len(u) == 32:
            return str(uuid.UUID(u))
        return self.uuid_hex


def make_offline_account(username: str) -> GameAccount:
    """Create a local offline account using Minecraft's standard UUIDv3 OfflinePlayer scheme."""
    clean = username.strip()
    if not USERNAME_RE.match(clean):
        raise ValueError("Nombre de usuario inválido (usa 3-16 caracteres: letras, números o '_').")
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{clean}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30  # version 3
    digest[8] = (digest[8] & 0x3F) | 0x80  # variant RFC 4122
    uid = uuid.UUID(bytes=bytes(digest)).hex
    return GameAccount(
        kind="offline",
        username=clean,
        uuid_hex=uid,
        access_token="0",
    )


def _http_json(url: str, method: str = "GET", body: bytes | None = None, headers: dict[str, str] | None = None) -> dict:
    req_headers = {"User-Agent": HTTP_USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        raise RuntimeError(f"Error HTTP {exc.code} al contactar {url}: {detail}") from exc


def _pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _open_browser(url: str) -> bool:
    opener = shutil.which("xdg-open")
    if not opener:
        return False
    try:
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def _exchange_ms_token_for_mc(ms_access_token: str, ms_refresh_token: str) -> GameAccount:
    # 1. Xbox Live User Authenticate
    xbl_payload = json.dumps(
        {
            "Properties": {
                "AuthMethod": "RPS",
                "SiteName": "user.auth.xboxlive.com",
                "RpsTicket": f"d={ms_access_token}",
            },
            "RelyingParty": "http://auth.xboxlive.com",
            "TokenType": "JWT",
        }
    ).encode("utf-8")
    xbl = _http_json(XBOX_AUTH_URL, method="POST", body=xbl_payload, headers={"Content-Type": "application/json"})
    xbl_token = xbl["Token"]
    uhs = xbl["DisplayClaims"]["xui"][0]["uhs"]

    # 2. XSTS Authorize
    xsts_payload = json.dumps(
        {
            "Properties": {
                "SandboxId": "RETAIL",
                "UserTokens": [xbl_token],
            },
            "RelyingParty": "rp://api.minecraftservices.com/",
            "TokenType": "JWT",
        }
    ).encode("utf-8")
    xsts = _http_json(XSTS_AUTH_URL, method="POST", body=xsts_payload, headers={"Content-Type": "application/json"})
    xsts_token = xsts["Token"]

    # 3. Minecraft Services Login with Xbox
    mc_payload = json.dumps({"identityToken": f"XBL3.0 x={uhs};{xsts_token}"}).encode("utf-8")
    mc_login = _http_json(
        MC_LOGIN_XBOX_URL, method="POST", body=mc_payload, headers={"Content-Type": "application/json"}
    )
    mc_access_token = mc_login["access_token"]
    expires_in = int(mc_login.get("expires_in", 86400))

    # 4. Verify Minecraft ownership entitlement
    ent = _http_json(MC_ENTITLEMENTS_URL, headers={"Authorization": f"Bearer {mc_access_token}"})
    items = ent.get("items", [])
    if not any(i.get("name") in ("product_minecraft", "game_minecraft") for i in items):
        raise RuntimeError("Esta cuenta de Microsoft no posee una licencia válida de Minecraft Java Edition.")

    # 5. Fetch Minecraft profile (username + UUID)
    profile = _http_json(MC_PROFILE_URL, headers={"Authorization": f"Bearer {mc_access_token}"})
    return GameAccount(
        kind="msa",
        username=profile["name"],
        uuid_hex=profile["id"],
        access_token=mc_access_token,
        expires_at=int(time.time()) + expires_in - 120,
        refresh_token=ms_refresh_token,
    )


def login_microsoft_interactive(
    client_id: str = DEFAULT_MS_CLIENT_ID,
    timeout_seconds: int = 180,
    on_url: callable | None = None,
) -> GameAccount:
    """Authenticate a Microsoft account via OAuth2 PKCE + localhost callback."""
    verifier, challenge = _pkce_pair()
    state = secrets.token_urlsafe(24)
    result: dict[str, str | None] = {"code": None, "error": None}
    done_event = threading.Event()

    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            got_state = (qs.get("state") or [""])[0]
            if got_state != state:
                status = 400
                msg = "Enlace no válido.<br><small>Invalid OAuth state.</small>"
                result["error"] = "Estado OAuth inválido."
            elif "error" in qs:
                status = 200
                msg = "Inicio de sesión cancelado. Ya puedes volver al launcher."
                result["error"] = (qs.get("error_description") or qs["error"])[0]
            elif "code" in qs:
                status = 200
                msg = "Listo. Ya puedes volver al launcher.<br><small>Done. You can go back to the launcher.</small>"
                result["code"] = qs["code"][0]
            else:
                status = 400
                msg = "Respuesta incompleta."
                result["error"] = "No se recibió código de autorización."

            html = (
                "<!doctype html><meta charset=utf-8><title>CobbleWorld Linux</title>"
                "<body style='font-family:sans-serif;background:#04111F;color:#E0F2FE;"
                f"text-align:center;padding-top:20vh'><h1>{msg}</h1></body>"
            ).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(html)
            done_event.set()

    server = http.server.HTTPServer(("127.0.0.1", 0), CallbackHandler)
    port = server.server_address[1]
    redirect_uri = f"http://localhost:{port}"

    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "scope": MS_OAUTH_SCOPE,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "prompt": "select_account",
        }
    )
    auth_url = f"{MS_OAUTH_AUTHORIZE_URL}?{params}"

    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()
    try:
        if on_url:
            on_url(auth_url)
        _open_browser(auth_url)
        if not done_event.wait(timeout=timeout_seconds):
            raise TimeoutError("Tiempo de espera agotado esperando la respuesta de inicio de sesión de Microsoft.")
    finally:
        server.shutdown()
        server.server_close()

    if result["error"]:
        raise RuntimeError(f"Inicio de sesión Microsoft fallido: {result['error']}")
    if not result["code"]:
        raise RuntimeError("No se obtuvo código OAuth de Microsoft.")

    token_form = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "grant_type": "authorization_code",
            "code": result["code"],
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        }
    ).encode("utf-8")
    token_data = _http_json(
        MS_OAUTH_TOKEN_URL,
        method="POST",
        body=token_form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    account = _exchange_ms_token_for_mc(
        token_data["access_token"],
        token_data.get("refresh_token", ""),
    )
    save_microsoft_session(account)
    return account


def refresh_microsoft_session(
    refresh_token: str,
    client_id: str = DEFAULT_MS_CLIENT_ID,
) -> GameAccount:
    token_form = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "scope": MS_OAUTH_SCOPE,
        }
    ).encode("utf-8")
    token_data = _http_json(
        MS_OAUTH_TOKEN_URL,
        method="POST",
        body=token_form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    account = _exchange_ms_token_for_mc(
        token_data["access_token"],
        token_data.get("refresh_token", refresh_token),
    )
    save_microsoft_session(account)
    return account


def save_microsoft_session(account: GameAccount) -> None:
    """Persist Microsoft session ONLY in OS keyring (never plaintext)."""
    store_secret(
        MS_ACCOUNT_KEY,
        {
            "username": account.username,
            "uuid": account.uuid_hex,
            "access_token": account.access_token,
            "refresh_token": account.refresh_token,
            "expires_at": account.expires_at,
        },
    )


def load_saved_microsoft_session(
    client_id: str = DEFAULT_MS_CLIENT_ID,
    auto_refresh: bool = True,
) -> GameAccount | None:
    data = read_secret(MS_ACCOUNT_KEY)
    if not data:
        return None
    acc = GameAccount(
        kind="msa",
        username=str(data.get("username", "")),
        uuid_hex=str(data.get("uuid", "")),
        access_token=str(data.get("access_token", "")),
        expires_at=int(data.get("expires_at", 0)),
        refresh_token=str(data.get("refresh_token", "")),
    )
    if auto_refresh and acc.refresh_token and int(time.time()) >= acc.expires_at:
        try:
            return refresh_microsoft_session(acc.refresh_token, client_id=client_id)
        except Exception:
            return None
    return acc if acc.username and acc.access_token else None


def logout_microsoft() -> bool:
    return delete_secret(MS_ACCOUNT_KEY)


def get_discord_private_service_notice() -> str:
    return (
        "La autenticación con Discord depende de servicios privados de CobbleWorld y no está "
        "implementada en este cliente. Usa inicio de sesión Microsoft (premium) o modo local/offline."
    )
