import logging

import httpx

logger = logging.getLogger("gulftradeos.odoo")


class OdooError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class OdooClient:
    def __init__(
        self,
        base_url: str,
        database: str,
        username: str,
        password: str,
        timeout: float = 30,
        http: httpx.Client | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.database = database
        self.username = username
        self.password = password
        self.timeout = timeout
        self._uid: int | None = None
        self._http = http or httpx.Client(timeout=timeout)

    def close(self) -> None:
        self._http.close()

    def _redact(self, message: str) -> str:
        if self.password and self.password in message:
            message = message.replace(self.password, "***")
        return message[:800]

    def call(self, service: str, method: str, args: list):
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {"service": service, "method": method, "args": args},
            "id": 1,
        }
        try:
            response = self._http.post(f"{self.base_url}/jsonrpc", json=payload)
            response.raise_for_status()
            body = response.json()
        except httpx.HTTPError as exc:
            logger.warning("Odoo request failed: %s", exc.__class__.__name__)
            raise OdooError("Odoo is not reachable", status_code=503) from exc
        except ValueError as exc:
            raise OdooError("Odoo returned a response that was not JSON", status_code=502) from exc
        if "error" in body:
            error = body["error"]
            data = error.get("data") or {}
            message = data.get("message") or error.get("message") or "Odoo request failed"
            logger.warning("Odoo error: %s", self._redact(str(message)))
            raise OdooError(self._redact(str(message)))
        return body.get("result")

    def ping(self) -> dict:
        result = self.call("common", "version", [])
        if not isinstance(result, dict):
            raise OdooError("Odoo version check returned an unexpected result")
        return result

    def uid(self) -> int:
        if self._uid:
            return self._uid
        result = self.call(
            "common",
            "authenticate",
            [self.database, self.username, self.password, {}],
        )
        if not result:
            raise OdooError("Odoo rejected the integration user", status_code=503)
        self._uid = int(result)
        return self._uid

    def execute(self, model: str, method: str, args: list, kwargs: dict | None = None):
        return self.call(
            "object",
            "execute_kw",
            [self.database, self.uid(), self.password, model, method, args, kwargs or {}],
        )
