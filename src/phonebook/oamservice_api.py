"""Client for the oamService API (/api/v1): stats, users, DECT handsets and ATAs.

Needs requests (pip install requests), Python 3.8 or newer.

    from oamservice_api import OamServiceApi, NotFound

    api = OamServiceApi("http://10.0.0.5:8080", "the API key")
    for user in api.users():
        print(user["number"], user["name"], user["handset"], user["ataPorts"])
    api.set_fax("4338", True)
    api.set_sip_settings("4338", dtmf_mode="rfc4733", max_contacts=8)
    ata = api.add_ata(ip="10.0.10.20", brand="audiocodes-mediant", ports=8, username="Admin", password="...")
    api.provision_ata_port(ata["id"], 1, "4338")

Every call returns the decoded JSON reply. A refused or failed call raises ApiError, or one of its
subclasses for the common cases, with the status and the message of the service.

Also usable from the shell, with the URL and key in OAMSERVICE_URL and OAMSERVICE_API_KEY:

    python3 oamservice_api.py users
    python3 oamservice_api.py user 4338
    python3 oamservice_api.py set_fax 4338 true
"""

import json
from typing import Any, Dict, Optional, Union

import requests

__all__ = ["OamServiceApi", "ApiError", "BadRequest", "Unauthorized", "NotFound", "Conflict", "Unavailable"]


class ApiError(Exception):
    """A call the service refused or could not do. `status` is the HTTP status, 0 when it was not reached."""

    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}" if status else message)
        self.status = status
        self.message = message


class BadRequest(ApiError):
    """400: a field is missing or has a value the service does not accept."""


class Unauthorized(ApiError):
    """401: wrong or missing API key."""


class NotFound(ApiError):
    """404: no such user, ATA, port or temp number."""


class Conflict(ApiError):
    """409: refused in the current state, e.g. a port that is in use or a user that already has a handset."""


class Unavailable(ApiError):
    """503: the API is disabled (no key configured), or try again shortly, e.g. no free temp number."""


_ERRORS = {400: BadRequest, 401: Unauthorized, 404: NotFound, 409: Conflict, 503: Unavailable}


def _q(value: Any) -> str:
    return requests.utils.quote(str(value), safe="")


class OamServiceApi:
    """The API of one oamService. `base_url` is where the service listens, e.g. http://10.0.0.5:8080.

    `verify` is passed on to requests for an https URL: False, or the path of a CA bundle that trusts the
    certificate of a TLS proxy. Pass a `session` to share one requests.Session (proxies, retries, ...).
    The connections are kept open between calls; `close()` or a `with` block closes them.
    """

    def __init__(self, base_url: str, api_key: str, timeout: float = 0.5, verify: Union[bool, str] = True,
                 session: Optional[requests.Session] = None):
        self.base_url = base_url.rstrip("/") + "/api/v1"
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {api_key}", "Accept": "application/json"})
        self.session.verify = verify

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "OamServiceApi":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None, query: Optional[Dict[str, Any]] = None) -> Any:
        """One call to the API, for endpoints this class has no method for."""
        if query:
            query = {k: v for k, v in query.items() if v is not None}
        try:
            res = self.session.request(method, self.base_url + path, json=body, params=query or None, timeout=self.timeout)
        except requests.RequestException as err:
            raise ApiError(0, f"oamService not reached: {err}") from None
        if not res.ok:
            try:
                message = res.json().get("error") or res.reason
            except (ValueError, AttributeError):
                message = res.text.strip() or res.reason
            raise _ERRORS.get(res.status_code, ApiError)(res.status_code, message)
        return res.json() if res.content else None

    # ---- Stats and log ----

    def stats(self) -> Dict[str, Any]:
        """What the Stats page and /metrics show: calls, registrations, traffic, base stations, media resources, ATAs.
        `available` is False until the service has polled the DECT server once."""
        return self.request("GET", "/stats")

    def log(self, level: Optional[str] = None, text: Optional[str] = None, limit: Optional[int] = None) -> list:
        """The log lines the service keeps in memory, newest first. `level`: debug, info, warn or error and up,
        `text` only lines that contain it, `limit` at most this many (default 500, up to 2000)."""
        return self.request("GET", "/log", query={"level": level, "q": text, "limit": limit})

    # ---- DECT handsets ----

    def handsets_in_activation(self) -> list:
        """Handsets that are subscribed but not provisioned to a user: on a temp number (`tmpNumber`), or None
        while still waiting for one."""
        return self.request("GET", "/handsets/activating")

    def provision_handset(self, tmp_number: str, number: str) -> Dict[str, Any]:
        """Give the handset on temp number `tmp_number` to the user `number`, the same as dialing that user's
        activation code on the handset. The user must not have an active DECT handset."""
        return self.request("POST", f"/handsets/{_q(tmp_number)}/provision", {"number": str(number)})

    # ---- Users ----

    def users(self) -> list:
        """All users with their activation code, DECT handset and ATA ports."""
        return self.request("GET", "/users")

    def user(self, number: str) -> Dict[str, Any]:
        """One user, also with `fax`: True / False, or None when T.38 cannot be read."""
        return self.request("GET", f"/users/{_q(number)}")

    def unprovision_dect(self, number: str) -> Dict[str, Any]:
        """Put the user's DECT handset back on a temp number; it can be activated again with any code."""
        return self.request("POST", f"/users/{_q(number)}/unprovision-dect")

    def unprovision_ata_port(self, number: str, ata_id: int, port: int) -> Dict[str, Any]:
        """Take the user off one port of an ATA; the port goes back to its activation account."""
        return self.request("DELETE", f"/users/{_q(number)}/ata-ports/{_q(ata_id)}/{_q(port)}")

    def set_fax(self, number: str, enabled: bool) -> Dict[str, Any]:
        """T.38 fax on or off, as the user dashboard does it (with redundancy error correction when on)."""
        return self.request("PUT", f"/users/{_q(number)}/fax", {"enabled": bool(enabled)})

    def sip_settings(self, number: str) -> list:
        """The SIP settings of the user that may be changed: column, current value (None: Asterisk default),
        and the choices or range it takes."""
        return self.request("GET", f"/users/{_q(number)}/sip")

    def set_sip_settings(self, number: str, settings: Optional[Dict[str, Any]] = None, **columns: Any) -> Dict[str, Any]:
        """Change SIP settings by column name, e.g. t38_udptl=True, allow="g722,alaw", max_contacts=8.
        None puts a setting back on the Asterisk default. Only what changed is written; the reply has
        `changed` and the new `settings`."""
        return self.request("PATCH", f"/users/{_q(number)}/sip", {**(settings or {}), **columns})

    # ---- ATAs ----

    def brands(self) -> list:
        """The ATA brands (drivers), whether they push or are fetched from, and their options."""
        return self.request("GET", "/brands")

    def atas(self) -> list:
        """All ATAs with the state, user and stats of every port (`portList`)."""
        return self.request("GET", "/atas")

    def ata(self, ata_id: int) -> Dict[str, Any]:
        return self.request("GET", f"/atas/{_q(ata_id)}")

    def add_ata(self, **fields: Any) -> Dict[str, Any]:
        """Add an ATA. Fields: description, ip, mac, brand, ports (default 1), username, password, mgmtPort,
        options (dict of the brand's options). It needs an ip or a mac. Returns the new ATA."""
        return self.request("POST", "/atas", fields)

    def update_ata(self, ata_id: int, **fields: Any) -> Dict[str, Any]:
        """Change only the given fields of an ATA (same names as add_ata; None clears one, no password keeps
        the stored one). `synced` in the reply tells whether the change goes to the ATA."""
        return self.request("PATCH", f"/atas/{_q(ata_id)}", fields)

    def delete_ata(self, ata_id: int) -> Dict[str, Any]:
        """Delete the ATA without connecting to it: its ports keep the accounts they have."""
        return self.request("DELETE", f"/atas/{_q(ata_id)}")

    def resync_ata(self, ata_id: int) -> Dict[str, Any]:
        """Have the service sync the ATA again on its next poll."""
        return self.request("POST", f"/atas/{_q(ata_id)}/resync")

    def provision_ata_port(self, ata_id: int, port: int, number: str) -> Dict[str, Any]:
        """Put user `number` on a free port. Never moves or replaces a line: a user already on another port of
        this ATA has to be taken off there first."""
        return self.request("POST", f"/atas/{_q(ata_id)}/ports/{_q(port)}/provision", {"number": str(number)})

    def free_ata_port(self, ata_id: int, port: int) -> Dict[str, Any]:
        """Take whoever is on the port off it; the port goes back to its activation account."""
        return self.request("DELETE", f"/atas/{_q(ata_id)}/ports/{_q(port)}/user")


def _main(argv=None) -> int:
    import os
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    url, key = os.environ.get("OAMSERVICE_URL"), os.environ.get("OAMSERVICE_API_KEY")
    names = sorted(n for n in dir(OamServiceApi) if not n.startswith("_") and n != "request")
    if not args or args[0] not in names or not url or not key:
        print("usage: OAMSERVICE_URL=http://host:8080 OAMSERVICE_API_KEY=... python3 oamservice_api.py <call> [args] [name=value ...]", file=sys.stderr)
        print("calls: " + ", ".join(names), file=sys.stderr)
        return 2

    def value(text):
        # true / false / null, a whole number without a leading zero, or a JSON object or list; else text,
        # so a number like 0123 or a MAC keeps its zeros
        if text in ("true", "false", "null") or text[:1] in ("{", "[") or text == "0" or (text[:1] in "123456789" and text.isdigit()):
            try:
                return json.loads(text)
            except ValueError:
                pass
        return text

    # Positional: user numbers, temp numbers, ids and ports stay text; true / false for set_fax
    positional = [value(a) if a in ("true", "false", "null") else a for a in args[1:] if "=" not in a]
    named = {k: value(v) for k, v in (a.split("=", 1) for a in args[1:] if "=" in a)}
    try:
        print(json.dumps(getattr(OamServiceApi(url, key), args[0])(*positional, **named), indent=2, default=str))
    except ApiError as err:
        print(f"error {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
