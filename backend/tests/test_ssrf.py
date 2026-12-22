import httpx
import pytest

from app.core import ssrf


def resolver(*ips):
    async def r(host, port):
        return list(ips)
    return r


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "0.0.0.0", "100.64.0.1", "224.0.0.1", "::1", "fe80::1", "fc00::1",
                                "::ffff:127.0.0.1", "::ffff:169.254.169.254", "64:ff9b::7f00:1", "2002:7f00:1::"])
async def test_private_addresses_are_blocked(ip):
    assert not ssrf.is_public(ip)
    with pytest.raises(ssrf.UnsafeURL):
        await ssrf.validate("https://example.com/x", resolver(ip))


async def test_one_private_answer_among_public_ones_is_enough_to_block():
    with pytest.raises(ssrf.UnsafeURL):
        await ssrf.validate("https://example.com", resolver("93.184.216.34", "10.0.0.1"))


@pytest.mark.parametrize("url", ["http://example.com", "https://localhost/x", "https://a.internal", "https://u:p@example.com", "https://example.com:22", "ftp://example.com", "https://", "https://[bad",
                                 "https://127.0.0.1/", "https://2130706433/", "https://0x7f.1/", "https://[::1]/"])
async def test_bad_urls_are_blocked(url):
    with pytest.raises(ssrf.UnsafeURL):
        await ssrf.validate(url)


async def test_connection_is_pinned_to_the_checked_address():
    seen = {}

    def handler(req):
        seen.update(host=req.url.host, header=req.headers["host"], sni=req.extensions["sni_hostname"])
        return httpx.Response(200, json={"ok": 1})
    out = await ssrf.post_json("https://api.example.com/v1?a=1", {}, {"Host": "evil"}, resolve=resolver("93.184.216.34"), transport=httpx.MockTransport(handler))
    assert out == {"ok": 1} and seen == {"host": "93.184.216.34", "header": "api.example.com", "sni": "api.example.com"}


async def test_redirects_and_large_bodies_are_refused():
    kw = dict(resolve=resolver("93.184.216.34"))
    with pytest.raises(RuntimeError, match="302"):
        await ssrf.post_json("https://e.com", {}, transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://127.0.0.1"})), **kw)
    with pytest.raises(RuntimeError, match="64 KB"):
        await ssrf.post_json("https://e.com", {}, transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"x" * 70000)), **kw)
    with pytest.raises(ssrf.UnsafeURL, match="64 KB"):
        await ssrf.post_json("https://e.com", {"x": "y" * 70000}, **kw)
