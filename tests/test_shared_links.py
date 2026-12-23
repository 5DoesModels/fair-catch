"""What a shared link and a search engine see.

    python -m pytest tests
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import render as R  # noqa: E402


def test_each_page_names_its_own_address(tmp_path):
    R.write(str(tmp_path), "guide/index.html", R.layout("Start here", "<p>Hi</p>"))
    R.write(str(tmp_path), "index.html", R.layout(R.SITE_NAME, "<p>Hi</p>"))
    guide, home = (tmp_path / "guide/index.html").read_text(), (tmp_path / "index.html").read_text()
    assert f'rel="canonical" href="{R.SITE_URL}/guide/"' in guide
    assert f'rel="canonical" href="{R.SITE_URL}/"' in home
    assert R.PAGE_URL not in guide + home


def test_shared_title_is_escaped():
    page = R.layout("Deal", "", share='A "B" & C: Fair')
    assert 'property="og:title" content="A &quot;B&quot; &amp; C: Fair"' in page


def test_sitemap_lists_pages_but_not_briefs_or_the_error_page(tmp_path):
    for p in ("index.html", "guide/index.html", "free-agents/a/index.html", "free-agents/a/brief/index.html", "404.html"):
        R.write(str(tmp_path), p, "x")
    R.sitemap(str(tmp_path))
    text = (tmp_path / "sitemap.xml").read_text()
    assert text.count("<loc>") == 3 and "/free-agents/a/</loc>" in text
    assert "brief" not in text and "404" not in text
    assert "/sitemap.xml" in (tmp_path / "robots.txt").read_text()


def test_the_preview_picture_exists():
    assert os.path.exists(os.path.join(os.path.dirname(__file__), "..", "site", "static", "share.png"))
