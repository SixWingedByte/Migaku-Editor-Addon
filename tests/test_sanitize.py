"""Sanitizing pasted HTML and checking download URLs (src/sanitize.py)."""
import unittest

from tests import helpers  # noqa: F401
from sanitize import (
    is_public_http_url,
    link_html,
    media_extension,
    sanitize_html,
    sanitize_style,
    text_to_html,
)


class SanitizeHtmlTest(unittest.TestCase):
    def test_keeps_formatting(self):
        html = '<b>bold</b> <i>it</i> <u>u</u><br><ruby>漢<rt>かん</rt></ruby><span style="color: red">red</span>'
        self.assertEqual(sanitize_html(html), html)

    def test_removes_scripts_and_dangerous_elements_with_their_content(self):
        html = "a<script>alert(1)</script><style>b{}</style><iframe src=x>c</iframe><svg onload=x><g/></svg>d"
        self.assertEqual(sanitize_html(html), "ad")

    def test_removes_event_handlers_and_unknown_attributes(self):
        self.assertEqual(
            sanitize_html('<b onclick="x()" class="c" id="i">t</b><img src="a.png" onerror="x()">'),
            '<b>t</b><img src="a.png">',
        )

    def test_removes_unsafe_links_and_images(self):
        self.assertEqual(
            sanitize_html(
                '<a href="javascript:alert(1)">a</a><a href="https://e.com/">b</a>'
                '<img src="file:///etc/passwd"><img src="javascript:x"><img src="data:text/html,x">'
            ),
            '<a>a</a><a href="https://e.com/">b</a>',
        )

    def test_unknown_tags_are_unwrapped(self):
        self.assertEqual(sanitize_html("<form><label>x</label><input value=1></form>"), "x")

    def test_paragraphs_become_divs(self):
        self.assertEqual(sanitize_html("<p>a</p>"), "<div>a</div>")

    def test_does_not_trust_the_anki_marker(self):
        self.assertEqual(sanitize_html("<!--anki--><b onclick=x>t</b><script>y</script>"), "<b>t</b>")

    def test_escapes_text_and_attributes(self):
        self.assertEqual(
            sanitize_html('<img src="a&quot;onerror=&quot;x.png">&lt;b&gt;'),
            '<img src="a&quot;onerror=&quot;x.png">&lt;b&gt;',
        )

    def test_closes_open_tags_and_ignores_stray_end_tags(self):
        self.assertEqual(sanitize_html("<b><i>x</b></u>"), "<b><i>x</i></b>")

    def test_plain_keeps_text_images_and_line_breaks(self):
        self.assertEqual(
            sanitize_html('<div><b style="color:red">a</b></div><div>b<img src="x.png" width=5></div>', plain=True),
            'a<br>b<img src="x.png">',
        )

    def test_rewrite_image(self):
        seen = []

        def rewrite(src):
            seen.append(src)
            return None if "drop" in src else "local.png"

        self.assertEqual(
            sanitize_html('<img src="https://e.com/a.png"><img src="https://e.com/drop.png">', rewrite_image=rewrite),
            '<img src="local.png">',
        )
        self.assertEqual(seen, ["https://e.com/a.png", "https://e.com/drop.png"])


class StyleTest(unittest.TestCase):
    def test_keeps_safe_properties(self):
        self.assertEqual(sanitize_style("color: red; FONT-WEIGHT: bold"), "color: red; font-weight: bold")

    def test_drops_unsafe_values_and_properties(self):
        self.assertEqual(
            sanitize_style("background: url(http://x); color: expression(1); position: fixed; width: 5px"),
            "width: 5px",
        )


class TextTest(unittest.TestCase):
    def test_text_to_html(self):
        self.assertEqual(text_to_html("a <b>\nc   d"), "a &lt;b&gt;<br>c &nbsp;&nbsp;d")

    def test_link_html_escapes_the_url(self):
        self.assertEqual(
            link_html('https://e.com/" onmouseover="x', "t<"),
            '<a href="https://e.com/&quot; onmouseover=&quot;x">t&lt;</a>',
        )

    def test_media_extension(self):
        self.assertEqual(media_extension("https://e.com/a/b.JPG?x=1"), "jpg")
        self.assertEqual(media_extension("https://e.com/a.mp3"), "mp3")
        self.assertIsNone(media_extension("https://e.com/a.html"))
        self.assertIsNone(media_extension("https://e.com/"))


class PublicUrlTest(unittest.TestCase):
    @staticmethod
    def resolver(addresses):
        return lambda host: addresses

    def test_public_addresses(self):
        self.assertTrue(is_public_http_url("https://example.com/a.png", self.resolver(["93.184.215.14"])))
        self.assertTrue(is_public_http_url("http://example.com/", self.resolver(["2606:2800:21f:cb07:6820:80da:af6b:8b2c"])))

    def test_local_and_private_addresses(self):
        for address in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.1", "169.254.169.254", "::1", "fe80::1", "0.0.0.0", "100.64.0.1"):
            with self.subTest(address=address):
                self.assertFalse(is_public_http_url("http://host/", self.resolver([address])))

    def test_any_private_address_fails(self):
        self.assertFalse(is_public_http_url("http://host/", self.resolver(["93.184.215.14", "127.0.0.1"])))

    def test_other_schemes(self):
        for url in ("file:///etc/passwd", "ftp://example.com/a.png", "javascript:alert(1)", "data:image/png;base64,AA", "https:///nohost"):
            with self.subTest(url=url):
                self.assertFalse(is_public_http_url(url, self.resolver(["93.184.215.14"])))

    def test_unresolvable_host(self):
        def fail(host):
            raise OSError("no such host")

        self.assertFalse(is_public_http_url("https://nonexistent.invalid/", fail))
        self.assertFalse(is_public_http_url("https://example.com/", self.resolver([])))


if __name__ == "__main__":
    unittest.main()
