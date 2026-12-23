"""API client that logs the HTTP traffic, in the spirit of RestAssured's log().all() / body() / headers() ...

    create_client()                                              # request ALL, response ALL
    create_client(log_request=LogDetail.BODY)                    # request payload only
    create_client(log_request=[LogDetail.METHOD, LogDetail.URI]) # several details
    create_client(log_request="headers", log_response="body")    # names work too, "a,b" for several
    create_client(log_response=LogDetail.IF_ERROR)               # response, only when status >= 400
    create_client(log_request=False, log_response=False)         # silent   (True means ALL)

Request details:  ALL (EVERYTHING), BODY, HEADERS, COOKIES, METHOD, URI (PATH), PARAMS (PARAMETERS)
Response details: ALL (EVERYTHING), BODY, HEADERS, COOKIES, STATUS, IF_ERROR

Environment (used when the argument is not given; same values as the names above, default "all"):
    PERSONS_LOG_REQUEST=body,headers   PERSONS_LOG_RESPONSE=false   PERSONS_API_URL=http://localhost:8080

Output goes to the "http" logger at INFO level (pytest shows it, see log_cli in pyproject.toml).
"""

import json
import logging
import os
import sys
from enum import Enum
from http.cookies import SimpleCookie
from typing import Iterable, Union
from urllib.parse import parse_qsl, urlsplit

from persons_api_client import ApiClient, Configuration

log = logging.getLogger("http")

DEFAULT_URL = "http://localhost:8080"
MAX_BODY = 2000  # longer bodies are cut in the log, never on the wire


class LogDetail(Enum):
    ALL = "all"
    EVERYTHING = "all"  # alias of ALL
    BODY = "body"
    HEADERS = "headers"
    COOKIES = "cookies"
    METHOD = "method"
    URI = "uri"
    PATH = "uri"  # alias of URI
    PARAMS = "params"
    PARAMETERS = "params"  # alias of PARAMS
    STATUS = "status"
    IF_ERROR = "if_error"


LogSpec = Union[None, bool, str, LogDetail, Iterable[Union[str, LogDetail]]]

REQUEST_DETAILS = frozenset({LogDetail.METHOD, LogDetail.URI, LogDetail.PARAMS,
                             LogDetail.HEADERS, LogDetail.COOKIES, LogDetail.BODY})
RESPONSE_DETAILS = frozenset({LogDetail.STATUS, LogDetail.HEADERS, LogDetail.COOKIES, LogDetail.BODY})


def parse_log(spec: LogSpec, allowed: frozenset, what: str) -> frozenset:
    """Turns True / False / a name / a LogDetail / a list of them into the set of details to log."""
    if spec is None or spec is False:
        return frozenset()
    if spec is True:
        return allowed
    if isinstance(spec, (str, LogDetail)):
        spec = [part for part in spec.split(",")] if isinstance(spec, str) else [spec]
    details = set()
    for item in spec:
        if isinstance(item, str):
            name = item.strip().lower()
            if name in ("", "false", "off", "none", "no", "0"):
                continue
            name = "all" if name in ("true", "on", "yes", "1", "everything") else name
            try:
                item = LogDetail(name)
            except ValueError:
                raise ValueError(f"Unknown {what} log detail {item!r}; "
                                 f"use {sorted(d.value for d in LogDetail)}") from None
        details.add(item)
    if LogDetail.ALL in details:
        details = (details - {LogDetail.ALL}) | allowed
    if LogDetail.IF_ERROR in details and not details & allowed:
        details |= allowed  # IF_ERROR alone logs the whole response, like RestAssured's ifError()
    unsupported = details - allowed - {LogDetail.IF_ERROR}
    if unsupported:
        raise ValueError(f"{what} cannot log {sorted(d.value for d in unsupported)}; "
                         f"supported: {sorted(d.value for d in allowed)}")
    return frozenset(details)


def from_env(name: str) -> LogSpec:
    value = os.environ.get(name)
    return "all" if value is None else value


def pretty(raw) -> str:
    if raw is None or raw == b"" or raw == "":
        return "(empty)"
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="replace")
    if not isinstance(raw, str):
        raw = json.dumps(raw, ensure_ascii=False)
    try:
        raw = json.dumps(json.loads(raw), ensure_ascii=False, indent=4)
    except ValueError:
        pass
    return raw if len(raw) <= MAX_BODY else raw[:MAX_BODY] + f"\n... ({len(raw) - MAX_BODY} more characters)"


def caller() -> tuple:
    """First stack frame outside this file, the db package, the generated client and the libraries: the test code."""
    here = os.path.dirname(os.path.abspath(__file__)) + os.sep
    skip = (here + "logging_client.py", here + "db" + os.sep, f"{os.sep}site-packages{os.sep}")
    frame = sys._getframe(1)
    while frame:
        name = os.path.abspath(frame.f_code.co_filename)
        if not any(part in name for part in skip) and not name.startswith("<"):
            return name, frame.f_lineno, frame.f_code.co_name
        frame = frame.f_back
    return __file__, 0, "?"


def emit(logger: logging.Logger, message: str) -> None:
    """Logs the message as coming from the test line that made the call, so the path:line is clickable."""
    if message and logger.isEnabledFor(logging.INFO):
        path, line, function = caller()
        logger.handle(logger.makeRecord(logger.name, logging.INFO, path, line, "%s", (message,), None, function))


def labeled(label: str, items) -> str:
    """RestAssured layout: label, tabs, first item; the following items under it; <none> when empty."""
    items = [str(item) for item in items]
    if not items:
        return f"{label}<none>"
    return label + ("\n" + "\t" * 4).join(items)


def kv(items) -> list:
    return [f"{key}={value}" for key, value in items]


class LoggingApiClient(ApiClient):
    def __init__(self, configuration=None, *, log_request: LogSpec = True, log_response: LogSpec = True):
        super().__init__(configuration)
        self.request_details = parse_log(log_request, REQUEST_DETAILS, "request")
        self.response_details = parse_log(log_response, RESPONSE_DETAILS, "response")

    def call_api(self, method, url, header_params=None, body=None, post_params=None, _request_timeout=None):
        if self.request_details:
            emit(log, self.describe_request(method, url, header_params or {}, body, post_params))
        try:
            response = super().call_api(method, url, header_params, body, post_params, _request_timeout)
        except Exception as error:
            if self.response_details:
                emit(log, f"Request failed: {method} {url}: {error!r}")
            raise
        if self.response_details and (LogDetail.IF_ERROR not in self.response_details or response.status >= 400):
            emit(log, self.describe_response(response))
        return response

    def describe_request(self, method, url, headers, body, post_params) -> str:
        """RestAssured layout. One detail is printed bare (body, headers, ...), several or ALL with labels."""
        details, parts = self.request_details, urlsplit(url)
        query = kv(parse_qsl(parts.query))
        form = kv(post_params.items() if isinstance(post_params, dict) else post_params or [])
        header_items = kv((k, v) for k, v in headers.items() if k.lower() != "cookie")
        cookie_items = kv((k, m.value) for k, m in SimpleCookie(headers.get("Cookie", "")).items())
        text = pretty(body) if body not in (None, "", b"") else None
        everything = details == REQUEST_DETAILS

        if len(details) == 1:  # log().body() / headers() / cookies() / method() / uri() / params()
            (only,) = details
            return {
                LogDetail.METHOD: lambda: method,
                LogDetail.URI: lambda: url,
                LogDetail.PARAMS: lambda: "\n".join([
                    labeled("Request params:\t", []), labeled("Query params:\t", query),
                    labeled("Form params:\t", form), labeled("Path params:\t", [])]),
                LogDetail.HEADERS: lambda: "\n".join(header_items),
                LogDetail.COOKIES: lambda: "\n".join(cookie_items),
                LogDetail.BODY: lambda: text or "",
            }[only]()

        lines = []
        if LogDetail.METHOD in details:
            lines.append(f"Request method:\t{method}")
        if LogDetail.URI in details:
            lines.append(f"Request URI:\t{url}")
        if everything:
            lines.append("Proxy:\t\t\t<none>")
        if LogDetail.PARAMS in details:
            lines += [labeled("Request params:\t", []), labeled("Query params:\t", query),
                      labeled("Form params:\t", form), labeled("Path params:\t", [])]
        if LogDetail.HEADERS in details:
            lines.append(labeled("Headers:\t\t", header_items))
        if LogDetail.COOKIES in details:
            lines.append(labeled("Cookies:\t\t", cookie_items))
        if everything:
            lines.append("Multiparts:\t\t<none>")
        if LogDetail.BODY in details:
            lines.append(f"Body:\n{text}" if text else "Body:\t\t\t<none>")
        return "\n".join(lines)

    def describe_response(self, response) -> str:
        """RestAssured layout: status line, headers, empty line, body."""
        details = self.response_details
        version = getattr(response.response, "version", 11)
        status_line = f"HTTP/{version // 10}.{version % 10} {response.status} {response.reason or ''}"
        header_lines = [f"{k}: {v}" for k, v in response.headers.items()]
        cookies = SimpleCookie()
        raw_cookies = response.headers.get_all("Set-Cookie") if hasattr(response.headers, "get_all") else []
        for header in raw_cookies or []:
            cookies.load(header)
        cookie_lines = [f"{k}={m.value}" for k, m in cookies.items()]
        data = response.read()
        text = pretty(data) if data else ""

        head = []
        if LogDetail.STATUS in details:
            head.append(status_line)
        if LogDetail.HEADERS in details:
            head += header_lines
        elif LogDetail.COOKIES in details:
            head += cookie_lines
        if LogDetail.BODY not in details:
            return "\n".join(head)
        return "\n".join(head + [""] + [text]) if head else text



def create_client(base_url: str | None = None,
                  log_request: LogSpec = None,
                  log_response: LogSpec = None) -> LoggingApiClient:
    """log_request / log_response: see the module doc. Not given (None): the environment, else everything."""
    return LoggingApiClient(
        Configuration(host=base_url or os.environ.get("PERSONS_API_URL", DEFAULT_URL)),
        log_request=from_env("PERSONS_LOG_REQUEST") if log_request is None else log_request,
        log_response=from_env("PERSONS_LOG_RESPONSE") if log_response is None else log_response,
    )
