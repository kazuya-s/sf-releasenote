"""Tests for the article HTML parser."""

import pytest
from sf_releasenote.scraper.parser import ArticleParser

# Minimal HTML fixture that resembles a Salesforce Help article
SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head><title>Apex Cursors (Generally Available)</title></head>
<body>
  <header><nav>Top Nav</nav></header>
  <article>
    <h1>Apex Cursors (Generally Available)</h1>
    <p>Apex cursors let you work with large SOQL result sets in manageable chunks,
       preventing heap size errors and improving performance.</p>
    <table>
      <tr><th>Impact</th><td>Available to all orgs</td></tr>
      <tr><th>Editions</th><td>Enterprise, Unlimited, Developer</td></tr>
    </table>
  </article>
  <footer>Footer content</footer>
</body>
</html>
"""

EMPTY_HTML = "<html><body></body></html>"


class TestArticleParser:
    def setup_method(self):
        self.parser = ArticleParser()

    def test_parses_feature_name(self):
        note = self.parser.parse(
            SAMPLE_HTML,
            url="https://example.com",
            category="Apex",
            subcategory="Language",
        )
        assert note is not None
        assert "Apex Cursors" in note.feature_name

    def test_parses_description(self):
        note = self.parser.parse(
            SAMPLE_HTML,
            url="https://example.com",
            category="Apex",
            subcategory="Language",
        )
        assert note is not None
        assert "manageable chunks" in note.description

    def test_extracts_editions_from_table(self):
        note = self.parser.parse(
            SAMPLE_HTML,
            url="https://example.com",
            category="Apex",
            subcategory="Language",
        )
        assert note is not None
        assert "Enterprise" in note.editions

    def test_extracts_impact_from_table(self):
        note = self.parser.parse(
            SAMPLE_HTML,
            url="https://example.com",
            category="Apex",
            subcategory="Language",
        )
        assert note is not None
        assert "Available to all orgs" in note.impact

    def test_sets_version(self):
        note = self.parser.parse(
            SAMPLE_HTML,
            url="https://example.com",
            category="Apex",
            subcategory="",
            version="Spring '26",
        )
        assert note is not None
        assert note.version == "Spring '26"

    def test_sets_url(self):
        url = "https://help.salesforce.com/s/articleView?id=release-notes.rn_apex.htm"
        note = self.parser.parse(SAMPLE_HTML, url=url, category="Apex", subcategory="")
        assert note is not None
        assert note.url == url

    def test_empty_html_returns_none_or_minimal(self):
        # Should either return None or a note with very little content
        note = self.parser.parse(EMPTY_HTML, url="https://example.com", category="X", subcategory="")
        # We allow either None or a note – just should not raise
        # If it returns a note, feature_name should be something
        if note is not None:
            assert isinstance(note.feature_name, str)

    def test_default_category_on_empty_string(self):
        note = self.parser.parse(
            SAMPLE_HTML,
            url="https://example.com",
            category="",
            subcategory="",
        )
        assert note is not None
        assert note.category == "General"
