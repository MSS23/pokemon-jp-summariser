"""Offline tests for utils.safe_fetch.safe_request: resolve once, validate every address, connect to that exact
IP (DNS-rebinding fix), and re-validate each redirect hop. DNS (socket.getaddrinfo) and the urllib3 pool are
faked, except in the last test, which talks to a throwaway server on 127.0.0.1."""

import io
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests
import urllib3

import utils.utils as utils_mod
from utils.safe_fetch import PinnedAdapter, safe_request

PUBLIC = "93.184.216.34"


class FakeDNS:
    """getaddrinfo stand-in: host -> list of IPs (a list of lists answers successive lookups in turn)."""

    def __init__(self, table):
        self.table = table
        self.calls = []

    def __call__(self, host, port, *args, **kwargs):
        self.calls.append(host)
        answer = self.table[host]
        if answer and isinstance(answer[0], list):
            answer = answer[min(self.calls.count(host), len(answer)) - 1]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0)) for ip in answer]


class FakePools:
    """Replaces PoolManager.connection_from_host: records which IP/hostname each request was pinned to."""

    def __init__(self, responses):
        self.responses = list(responses)  # (status, headers, body) per connection, in order
        self.opened = []  # dicts: host, port, scheme, pool_kwargs, method, url, headers, pool

    def __call__(self, manager, host, port=None, scheme="http", pool_kwargs=None):
        fakes = self

        class Pool:
            def urlopen(self, method, url, headers=None, **kwargs):
                fakes.opened.append({"host": host, "port": port, "scheme": scheme, "pool_kwargs": pool_kwargs or {},
                                     "method": method, "url": url, "headers": dict(headers or {}), "pool": self})
                status, resp_headers, body = fakes.responses.pop(0)
                return urllib3.HTTPResponse(body=io.BytesIO(body), status=status, headers=resp_headers,
                                            preload_content=False)

        pool = Pool()
        pool.host = host  # PinnedAdapter checks the pool is bound to the pinned IP
        return pool


@pytest.fixture
def net(monkeypatch):
    """net(dns_table, responses) installs fake DNS and fake pools and returns them."""
    def install(table, responses=()):
        dns, pools = FakeDNS(table), FakePools(responses)
        monkeypatch.setattr(socket, "getaddrinfo", dns)
        monkeypatch.setattr(urllib3.PoolManager, "connection_from_host", lambda mgr, *a, **k: pools(mgr, *a, **k))
        return dns, pools
    return install


OK = (200, {"Content-Type": "text/plain"}, b"hello")


def test_rebinding_connects_to_the_validated_ip(net):
    # Public on the first lookup, loopback on any later one: a second lookup would be the rebinding hole.
    dns, pools = net({"rebind.test": [[PUBLIC], ["127.0.0.1"]]}, [OK])
    resp = safe_request("GET", "http://rebind.test/page?x=1")
    assert resp.status_code == 200 and resp.text == "hello"
    assert dns.calls == ["rebind.test"]  # resolved exactly once for the one hop
    (hop,) = pools.opened
    assert hop["host"] == PUBLIC and hop["port"] in (None, 80) and hop["scheme"] == "http"
    assert hop["pool_kwargs"]["server_hostname"] == "rebind.test"
    assert hop["headers"]["Host"] == "rebind.test"
    assert hop["url"] == "/page?x=1"
    assert resp.url == "http://rebind.test/page?x=1"


def test_https_keeps_verification_on_and_uses_original_hostname(net):
    _, pools = net({"secure.test": [PUBLIC]}, [OK])
    safe_request("GET", "https://secure.test:8443/a")
    (hop,) = pools.opened
    assert hop["host"] == PUBLIC and hop["port"] == 8443 and hop["scheme"] == "https"
    kw = hop["pool_kwargs"]
    assert kw["cert_reqs"] == "CERT_REQUIRED"
    assert kw["server_hostname"] == "secure.test"  # SNI and certificate hostname check
    assert "assert_hostname" not in kw  # never False: verification stays with the ssl module
    assert hop["pool"].cert_reqs == "CERT_REQUIRED"  # set by requests' cert_verify
    assert hop["headers"]["Host"] == "secure.test:8443"


@pytest.mark.parametrize("ips", [["127.0.0.1"], ["169.254.169.254"], ["10.1.2.3"], ["::ffff:127.0.0.1"],
                                 [PUBLIC, "10.0.0.1"]])
def test_blocked_resolutions_never_connect(net, ips):
    _, pools = net({"bad.test": ips}, [OK])
    with pytest.raises(ValueError, match="private or internal"):
        safe_request("GET", "http://bad.test/")
    assert pools.opened == []


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://[::1]/", "file:///etc/passwd",
                                 "http://8.8.8.8@127.0.0.1/", "http://127.0.0.1\\@8.8.8.8/"])
def test_blocked_urls_never_connect(net, url):
    _, pools = net({"127.0.0.1": ["127.0.0.1"], "::1": ["::1"]}, [OK])
    with pytest.raises(ValueError):
        safe_request("GET", url)
    assert pools.opened == []


def test_fake_ip_range_allowed(net):
    _, pools = net({"vpn.test": ["198.18.0.7"]}, [OK])
    assert safe_request("GET", "https://vpn.test/").status_code == 200
    assert pools.opened[0]["host"] == "198.18.0.7"


def test_redirect_to_private_host_blocked_before_connecting(net):
    dns, pools = net({"site.test": [PUBLIC], "evil.test": ["10.0.0.1"]},
                     [(302, {"Location": "http://evil.test/admin"}, b"")])
    with pytest.raises(ValueError, match="Redirect to http://evil.test/admin blocked"):
        safe_request("GET", "http://site.test/")
    assert [h["host"] for h in pools.opened] == [PUBLIC]
    assert dns.calls == ["site.test", "evil.test"]


def test_redirect_chain_revalidates_and_pins_each_hop(net):
    dns, pools = net({"a.test": ["93.184.216.1"], "b.test": ["93.184.216.2"], "c.test": ["93.184.216.3"]}, [
        (301, {"Location": "https://b.test/two"}, b""),
        (307, {"Location": "https://c.test/three"}, b""),
        OK,
    ])
    resp = safe_request("GET", "http://a.test/one")
    assert dns.calls == ["a.test", "b.test", "c.test"]  # one lookup per hop
    assert [(h["host"], h["pool_kwargs"]["server_hostname"], h["headers"]["Host"]) for h in pools.opened] == [
        ("93.184.216.1", "a.test", "a.test"), ("93.184.216.2", "b.test", "b.test"),
        ("93.184.216.3", "c.test", "c.test")]
    assert resp.url == "https://c.test/three" and len(resp.history) == 2


def test_relative_location_stays_on_host(net):
    dns, pools = net({"site.test": [PUBLIC]}, [(302, {"Location": "/next?p=2"}, b""), OK])
    resp = safe_request("GET", "https://site.test/dir/start")
    assert [h["url"] for h in pools.opened] == ["/dir/start", "/next?p=2"]
    assert resp.url == "https://site.test/next?p=2"
    assert dns.calls == ["site.test", "site.test"]


def test_hop_cap_enforced(net):
    _, pools = net({"loop.test": [PUBLIC]}, [(302, {"Location": "/again"}, b"")] * 10)
    with pytest.raises(requests.TooManyRedirects):
        safe_request("GET", "http://loop.test/", max_redirects=3)
    assert len(pools.opened) == 4  # the first request plus 3 followed redirects


def test_303_becomes_get_and_head_stays_head(net):
    _, pools = net({"site.test": [PUBLIC]}, [(303, {"Location": "/b"}, b""), OK,
                                             (301, {"Location": "/c"}, b""), OK])
    safe_request("POST", "http://site.test/a")
    safe_request("HEAD", "http://site.test/a")
    assert [h["method"] for h in pools.opened] == ["POST", "GET", "HEAD", "HEAD"]


def test_cross_host_redirect_drops_credentials(net):
    _, pools = net({"a.test": [PUBLIC], "b.test": ["93.184.216.2"]},
                   [(302, {"Location": "/same"}, b""), (302, {"Location": "http://b.test/"}, b""), OK])
    safe_request("GET", "http://a.test/", headers={"Authorization": "Bearer x", "Cookie": "s=1", "X-Keep": "1"})
    same, _, other = (h["headers"] for h in pools.opened)
    assert same["Authorization"] == "Bearer x" and same["Cookie"] == "s=1"
    assert "Authorization" not in other and "Cookie" not in other and other["X-Keep"] == "1"


def test_session_cookies_match_original_host_and_session_gets_pinned(net):
    # The fake pool cannot emit Set-Cookie (requests reads it off http.client), so seed the jar directly:
    # what matters is that cookie matching still sees the original hostname, not the pinned IP.
    _, pools = net({"note.test": [PUBLIC]}, [OK, OK])
    session = requests.Session()
    session.cookies.set("sid", "abc", domain="note.test", path="/")
    safe_request("GET", "https://note.test/n/x", session=session)
    safe_request("GET", "https://note.test/n/x", session=session)
    assert [h["headers"]["Cookie"] for h in pools.opened] == ["sid=abc", "sid=abc"]
    assert not isinstance(session.get_adapter("https://note.test/"), PinnedAdapter)  # caller session untouched


def test_adapter_refuses_unpinned_requests(net):
    _, pools = net({"site.test": [PUBLIC]}, [OK])
    prep = requests.Request("GET", "http://site.test/").prepare()
    with pytest.raises(ValueError, match="unpinned"):
        PinnedAdapter().send(prep)  # it would otherwise resolve DNS itself
    assert pools.opened == []


def test_host_specific_mount_on_caller_session_cannot_bypass_pinning(net):
    _, pools = net({"a.test": [PUBLIC]}, [OK])
    session = requests.Session()
    session.mount("https://a.test/", requests.adapters.HTTPAdapter())  # longer prefix than "https://"
    safe_request("GET", "https://a.test/x", session=session)
    (hop,) = pools.opened
    assert hop["host"] == PUBLIC and hop["pool_kwargs"]["server_hostname"] == "a.test"


def test_cross_host_redirect_strips_session_credentials_and_explicit_cookie(net):
    _, pools = net({"a.test": [PUBLIC], "b.test": ["93.184.216.2"]},
                   [(302, {"Location": "https://b.test/"}, b""), OK])
    session = requests.Session()
    session.headers["Authorization"] = "Bearer session-token"
    session.headers["Proxy-Authorization"] = "Basic x"
    session.cookies.set("a_sid", "1", domain="a.test", path="/")
    session.cookies.set("b_sid", "2", domain="b.test", path="/")
    safe_request("GET", "https://a.test/", headers={"Cookie": "explicit=1"}, session=session)
    first, second = (h["headers"] for h in pools.opened)
    assert first["Authorization"] == "Bearer session-token" and first["Cookie"] == "explicit=1"
    assert "Authorization" not in second and "Proxy-Authorization" not in second
    assert second["Cookie"] == "b_sid=2"  # rebuilt from the jar for b.test only


def test_cross_host_redirect_strips_session_auth(net):
    _, pools = net({"a.test": [PUBLIC], "b.test": ["93.184.216.2"]},
                   [(307, {"Location": "https://b.test/"}, b""), OK])
    session = requests.Session()
    session.auth = ("user", "pw")
    safe_request("GET", "https://a.test/", session=session)
    first, second = (h["headers"] for h in pools.opened)
    assert first["Authorization"].startswith("Basic ") and "Authorization" not in second


def test_port_change_on_same_host_strips_credentials(net):
    _, pools = net({"a.test": [PUBLIC]}, [(302, {"Location": "https://a.test:8443/"}, b""), OK])
    safe_request("GET", "https://a.test/", headers={"Authorization": "Bearer x"})
    first, second = (h["headers"] for h in pools.opened)
    assert first["Authorization"] == "Bearer x" and "Authorization" not in second


@pytest.mark.parametrize("location", ["http://a.test/", "http://b.test/"])
def test_https_to_http_redirect_rejected(net, location):
    _, pools = net({"a.test": [PUBLIC], "b.test": ["93.184.216.2"]}, [(301, {"Location": location}, b""), OK])
    with pytest.raises(ValueError, match="downgrade"):
        safe_request("GET", "https://a.test/", headers={"Authorization": "Bearer x"})
    assert len(pools.opened) == 1


@pytest.fixture
def closes(monkeypatch):
    closed = []
    original = PinnedAdapter.close
    monkeypatch.setattr(PinnedAdapter, "close", lambda self: (closed.append(self), original(self)))
    return closed


def test_stream_closes_owned_adapter_when_response_closes(net, closes):
    net({"a.test": [PUBLIC]}, [OK])
    resp = safe_request("GET", "https://a.test/", stream=True)
    assert closes == []
    with resp:
        pass
    assert len(closes) == 1


def test_errors_close_owned_adapter_immediately(net, closes):
    net({"a.test": [PUBLIC], "evil.test": ["10.0.0.1"]}, [(302, {"Location": "https://evil.test/"}, b"")])
    with pytest.raises(ValueError):
        safe_request("GET", "https://a.test/", stream=True)
    assert len(closes) == 1


def test_fail_closed_when_requests_ignores_the_pool_key_hook(net, monkeypatch):
    # Simulate an older requests whose adapter builds the pool from the URL's hostname.
    _, pools = net({"a.test": [PUBLIC]}, [OK])
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "get_connection_with_tls_context",
                        lambda self, request, verify, proxies=None, cert=None:
                        self.poolmanager.connection_from_host("a.test", 443, "https"))
    with pytest.raises(ValueError, match="not bound to the validated IP"):
        safe_request("GET", "https://a.test/")
    assert pools.opened == []
    with pytest.raises(ValueError, match="unpinned get_connection"):
        PinnedAdapter().get_connection("https://a.test/")


def test_pinning_hook_check_refuses_old_requests():
    from utils.safe_fetch import _require_pinning_hooks

    class OldAdapter:
        def send(self, request, **kwargs):
            pass

    with pytest.raises(ImportError, match="requests>=2.32.4"):
        _require_pinning_hooks(OldAdapter)
    _require_pinning_hooks()  # the installed requests has both hooks


def test_certificate_hostname_is_checked_against_original_host():
    import ssl
    adapter = PinnedAdapter()
    prep = requests.Request("GET", "https://secure.test/").prepare()
    prep._pinned_ip = PUBLIC
    from urllib3.util.ssl_ import resolve_cert_reqs
    host_params, kw = adapter.build_connection_pool_key_attributes(prep, True)
    # requests 2.32.x passes a preloaded ssl_context; newer releases pass cert_reqs and urllib3 builds one
    if "ssl_context" in kw:
        ctx = kw["ssl_context"]
        assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname  # a cert for another name fails
    else:
        assert kw["cert_reqs"] == "CERT_REQUIRED"
    assert kw.get("assert_hostname") is not False
    assert kw["server_hostname"] == "secure.test" and host_params["host"] == PUBLIC
    pool = adapter.get_connection_with_tls_context(prep, True)  # real urllib3 pool, nothing connects
    assert pool.host == PUBLIC and pool.conn_kw["server_hostname"] == "secure.test"
    assert pool.assert_hostname is not False
    pool_ctx = pool.conn_kw.get("ssl_context")
    if pool_ctx is not None:
        assert pool_ctx.verify_mode == ssl.CERT_REQUIRED
    if pool.cert_reqs is not None or pool_ctx is None:
        assert resolve_cert_reqs(pool.cert_reqs) == ssl.CERT_REQUIRED  # None would mean urllib3's default


def test_two_hosts_on_one_ip_get_separate_pools():
    adapter = PinnedAdapter()

    def pool_for(url):
        prep = requests.Request("GET", url).prepare()
        prep._pinned_ip = PUBLIC
        return adapter.get_connection_with_tls_context(prep, True)

    a, b, a_again = pool_for("https://a.test/"), pool_for("https://b.test/"), pool_for("https://a.test/z")
    assert a is a_again and a is not b
    assert pool_for("http://a.test/") is not pool_for("http://b.test/")


def test_public_ipv6_literal_and_resolution(net):
    _, pools = net({"2606:4700::1111": ["2606:4700::1111"], "v6.test": ["2001:4860:4860::8888"]}, [OK, OK])
    safe_request("GET", "https://[2606:4700::1111]/a")
    safe_request("GET", "https://v6.test/b")
    lit, named = pools.opened
    assert lit["host"] == "2606:4700::1111" and lit["headers"]["Host"] == "[2606:4700::1111]"
    assert lit["pool_kwargs"]["server_hostname"] == "2606:4700::1111"
    assert named["host"] == "2001:4860:4860::8888" and named["headers"]["Host"] == "v6.test"


def test_end_to_end_pinned_connection_to_local_server(monkeypatch):
    """Real sockets: a fake hostname resolves (once) to 127.0.0.1, and the request arrives there with the
    original Host header sent first on the wire, and a session keeps the server's cookie for the next call."""
    seen, wire = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # raw wire order (yakkun.com's WAF 403s when Host is not first) and the headers callers removed
            wire.append((self.headers.keys()[0], self.headers.get("User-Agent"), self.headers.get("Accept-Encoding")))
            seen.append((self.headers["Host"], self.path, self.headers.get("Cookie")))
            body = b"pinned ok"
            self.send_response(200)
            self.send_header("Set-Cookie", "sid=abc; Path=/")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)  # loopback only, ephemeral port
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    real_getaddrinfo = socket.getaddrinfo
    lookups = []

    def fake_getaddrinfo(host, *args, **kwargs):
        if host == "pinned.test":
            lookups.append(host)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(utils_mod, "_is_blocked_ip", lambda ip: False)
    session = requests.Session()
    try:
        resp = safe_request("GET", f"http://pinned.test:{port}/check", timeout=5, session=session)
        again = safe_request("GET", f"http://pinned.test:{port}/again", timeout=5, session=session)
        # None removes a default header; urllib3/http.client would then insert their own ahead of Host
        safe_request("GET", f"http://pinned.test:{port}/no-ae", headers={"Accept-Encoding": None}, timeout=5)
        safe_request("GET", f"http://pinned.test:{port}/no-ua", headers={"User-Agent": None}, timeout=5)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
    assert resp.status_code == 200 and resp.text == "pinned ok" and again.status_code == 200
    assert seen[:2] == [(f"pinned.test:{port}", "/check", None), (f"pinned.test:{port}", "/again", "sid=abc")]
    assert [w[0] for w in wire] == ["Host"] * 4
    assert wire[2][2] == "identity" and wire[3][1] == requests.utils.default_user_agent()
    assert lookups == ["pinned.test"] * 4  # once per request; urllib3 never looked the name up


@pytest.mark.parametrize("url, host", [("https://site.test:443/", "site.test"), ("http://site.test:80/", "site.test"),
                                       ("https://Site.test:8443/", "site.test:8443")])
def test_host_header_goes_first_without_default_port(net, url, host):
    # yakkun.com's WAF answers 403 when Host is not the first header
    _, pools = net({"site.test": [PUBLIC]}, [OK])
    safe_request("GET", url, headers={"User-Agent": "UA", "Accept": "*/*", "Host": "evil.test"})
    names = list(pools.opened[0]["headers"])
    assert names[0] == "Host" and pools.opened[0]["headers"]["Host"] == host
    assert [n.lower() for n in names].count("host") == 1
    assert names.index("User-Agent") < names.index("Accept")  # the rest keep their order
