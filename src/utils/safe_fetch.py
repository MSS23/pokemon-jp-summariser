"""SSRF-safe HTTP fetching for URLs that come from users or scraped pages.

resolve_public_ip() resolves the host once and rejects it if ANY address is private/internal. A plain
requests.get() would then resolve the host again to connect, so a hostile DNS server could answer public
first and 127.0.0.1 second (DNS rebinding). safe_request() closes that gap:

* PinnedAdapter connects to the exact validated IP. The PreparedRequest keeps the original hostname in its
  URL, so cookies, the Host header and TLS all use that name: SNI and certificate verification run against
  server_hostname=<original host> with verification on. We do not pass assert_hostname, because urllib3
  then sets check_hostname=False on requests' shared SSLContext; server_hostname alone gets the ssl module
  to verify the certificate against the original name.
* urllib3 keys connection pools on (scheme, IP, port, server_hostname), so a connection pinned for one host
  is never reused for another host, even when both resolve to the same IP.
* safe_request calls PinnedAdapter.send itself instead of session.send, so no adapter mounted on a caller's
  session (even a longer, host-specific prefix) can take over. The session only supplies headers, auth and
  cookies; cookies set by responses are stored back into session.cookies.
* Redirects are followed by hand. Every hop is resolved, validated and pinned again, and hops are capped.
  https -> http is refused. Once a hop leaves the starting origin (scheme, host, port), Authorization,
  Proxy-Authorization and Cookie are removed from the prepared request (after the session merge) and
  Cookie is rebuilt from session.cookies for the new URL only.
* proxies={} is always passed and the adapter rejects any proxy, so no proxy can re-resolve the name.
* Fail closed: needs requests>=2.32.4 (HTTPAdapter.build_connection_pool_key_attributes and
  get_connection_with_tls_context). Import fails without them, the legacy get_connection() path raises,
  and every connection pool is checked to be bound to the pinned IP before anything is sent.
"""

import ipaddress
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from requests.cookies import extract_cookies_to_jar
from requests.structures import CaseInsensitiveDict

from .utils import check_url_shape, resolve_public_ip

_PIN_ATTR = "_pinned_ip"
_CREDENTIAL_HEADERS = ("Authorization", "Proxy-Authorization", "Cookie")
_DEFAULT_PORTS = {"http": 80, "https": 443}
_UNPINNED = "Refusing an unpinned request: fetch user/scraped URLs with safe_request"


def _require_pinning_hooks(adapter_cls=HTTPAdapter) -> None:
    """Older requests never call these hooks, so pinning would silently not happen: refuse to run."""
    missing = [name for name in ("build_connection_pool_key_attributes", "get_connection_with_tls_context")
               if not hasattr(adapter_cls, name)]
    if missing:
        raise ImportError(f"Pinned fetching needs requests>=2.32.4 (HTTPAdapter lacks {', '.join(missing)})")


_require_pinning_hooks()


def _same_ip(a, b) -> bool:
    try:
        return ipaddress.ip_address(str(a).strip("[]")) == ipaddress.ip_address(str(b))
    except ValueError:
        return False


def _origin(url: str):
    parsed = urlparse(url)
    return parsed.scheme, parsed.hostname, parsed.port or _DEFAULT_PORTS.get(parsed.scheme)


class PinnedAdapter(HTTPAdapter):
    """Transport adapter that sends each request to the IP safe_request validated for it, and refuses
    requests that carry no pin (so it can never fall back to its own DNS lookup)."""

    def build_connection_pool_key_attributes(self, request, verify, cert=None):
        host_params, pool_kwargs = super().build_connection_pool_key_attributes(request, verify, cert)
        ip = getattr(request, _PIN_ATTR, None)
        if not ip:
            raise ValueError(_UNPINNED)
        # Pool key = (scheme, ip, port, server_hostname): one pool per (address, hostname) pair.
        # urllib3 drops server_hostname from plain-http pools, but it stays in the key.
        pool_kwargs["server_hostname"] = urlparse(request.url).hostname
        host_params["host"] = ip
        return host_params, pool_kwargs

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        conn = super().get_connection_with_tls_context(request, verify, proxies=proxies, cert=cert)
        if not _same_ip(getattr(conn, "host", None), getattr(request, _PIN_ATTR, None)):
            raise ValueError("Pinned fetch failed: the connection pool is not bound to the validated IP")
        return conn

    def get_connection(self, url, proxies=None):
        raise ValueError("Refusing the unpinned get_connection() path (pinned fetching needs requests>=2.32.4)")

    def send(self, request, **kwargs):
        if not getattr(request, _PIN_ATTR, None):
            raise ValueError(_UNPINNED)
        if kwargs.get("proxies"):
            raise ValueError("Proxies are not allowed for pinned requests")
        # urllib3 would otherwise send Host: <ip>. Put Host first with the default port omitted, as
        # http.client does: some WAFs (yakkun.com) answer 403 when Host comes last.
        parsed = urlparse(request.url)
        host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
        if parsed.port and parsed.port != _DEFAULT_PORTS.get(parsed.scheme):
            host += f":{parsed.port}"
        headers = CaseInsensitiveDict({"Host": host})
        headers.update((k, v) for k, v in request.headers.items() if k.lower() != "host")
        # A header removed with None would be re-added ahead of Host: http.client's putrequest adds
        # Accept-Encoding: identity and urllib3 adds User-Agent before our headers. Fill them in ourselves.
        headers.setdefault("User-Agent", requests.utils.default_user_agent())
        headers.setdefault("Accept-Encoding", "identity")  # what http.client would have sent
        request.headers = headers
        return super().send(request, **kwargs)


def _close_with(resp: requests.Response, resources) -> None:
    """Close resources when the caller closes a streamed response."""
    original = resp.close

    def close():
        try:
            original()
        finally:
            for r in resources:
                r.close()

    resp.close = close


def safe_request(method, url, *, headers=None, timeout=20, stream=False, max_redirects=5,
                 session=None) -> requests.Response:
    """Fetch url with the resolved IP pinned and every redirect hop re-validated.

    Raises ValueError for a blocked or malformed URL, or a blocked or https->http redirect hop (before
    connecting to it), requests.TooManyRedirects past max_redirects, and other requests.RequestException
    errors as usual. Pass a requests.Session to keep cookies across calls; its mounted adapters are never
    used. With stream=True, close the response (or use it as a context manager) to release the connection.
    """
    owned = [PinnedAdapter()]
    adapter = owned[0]
    if session is None:
        session = requests.Session()
        owned.append(session)
    method = method.upper()
    start_origin = _origin(url)
    left_origin = False
    history = []
    try:
        while True:
            check_url_shape(url)  # on the URL as given, before requests normalises it
            prep = session.prepare_request(requests.Request(method, url, headers=dict(headers or {})))
            if left_origin:
                # After the session merge: session.headers / session.auth / explicit Cookie must not follow
                for name in _CREDENTIAL_HEADERS:
                    prep.headers.pop(name, None)
                prep.prepare_cookies(session.cookies)  # jar rules: only cookies scoped to the new URL
            try:
                ip = resolve_public_ip(prep.url)  # resolve once per hop; this exact address is used
            except ValueError as e:
                raise ValueError(f"Redirect to {url} blocked: {e}" if history else str(e)) from None
            setattr(prep, _PIN_ATTR, ip)
            resp = adapter.send(prep, stream=stream, timeout=timeout, verify=True, cert=None, proxies={})
            extract_cookies_to_jar(session.cookies, prep, resp.raw)
            target = session.get_redirect_target(resp)
            if not target:
                if not stream:
                    resp.content  # read the body before the pool is closed
                resp.history = history
                break
            resp.close()
            if len(history) >= max_redirects:
                raise requests.TooManyRedirects(f"Exceeded {max_redirects} redirects", response=resp)
            history.append(resp)
            next_url = urljoin(resp.url, target)
            if urlparse(prep.url).scheme == "https" and urlparse(next_url).scheme == "http":
                raise ValueError(f"Redirect to {next_url} blocked: https to http downgrade")
            # 303 -> GET; 301/302 turn POST into GET (browser behaviour). HEAD stays HEAD.
            if (resp.status_code == 303 and method != "HEAD") or (resp.status_code in (301, 302) and method == "POST"):
                method = "GET"
            left_origin = left_origin or _origin(next_url) != start_origin
            url = next_url
    except BaseException:
        for r in owned:
            r.close()
        raise
    if stream:
        _close_with(resp, owned)
    else:
        for r in owned:
            r.close()
    return resp
