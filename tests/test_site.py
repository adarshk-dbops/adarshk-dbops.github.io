"""Meaningful publication checks: links, document structure, feeds, and private data."""
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.ids = []
        self.h1_count = 0
        self.images = []
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'html': self.lang = a.get('lang')
        if tag == 'h1': self.h1_count += 1
        if 'id' in a: self.ids.append(a['id'])
        if tag == 'img': self.images.append(a)
        if tag in ('a', 'link') and 'href' in a: self.links.append(a['href'])
        if tag in ('img', 'script') and 'src' in a: self.links.append(a['src'])


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build.build()
        cls.root = build.OUTPUT
        cls.pages = {}
        for file in cls.root.rglob('*.html'):
            page = Page()
            page.feed(file.read_text(encoding='utf-8'))
            cls.pages[file] = page

    def test_publication_has_home_article_and_not_found(self):
        self.assertEqual(len(self.pages), len(build.load_posts()) + 2)
        self.assertTrue((self.root / 'index.html').is_file())
        self.assertTrue((self.root / 'posts/oracle-autonomous-database-19c/index.html').is_file())
        self.assertTrue((self.root / '404.html').is_file())

    def test_every_internal_link_and_fragment_resolves(self):
        for origin, page in self.pages.items():
            for href in page.links:
                target = urlsplit(href)
                if target.scheme or target.netloc: continue
                if not target.path:
                    file = origin
                else:
                    file = (self.root / unquote(target.path).lstrip('/')) if target.path.startswith('/') else origin.parent / unquote(target.path)
                    if target.path.endswith('/') or file.is_dir(): file = file / 'index.html'
                self.assertTrue(file.is_file(), f'Broken link {href} from {origin.name}')
                if target.fragment and file in self.pages:
                    self.assertIn(unquote(target.fragment), self.pages[file].ids, f'Broken anchor {href}')

    def test_accessible_structure(self):
        for file, page in self.pages.items():
            self.assertEqual(page.h1_count, 1, str(file))
            self.assertEqual(page.lang, 'en')
            self.assertEqual(len(page.ids), len(set(page.ids)), f'Duplicate IDs in {file}')
            for image in page.images: self.assertTrue(image.get('alt'))
            self.assertIn('#main', page.links)

    def test_no_private_infrastructure_files_or_values(self):
        for file in self.root.rglob('*'):
            if not file.is_file(): continue
            self.assertNotIn(file.suffix, ['.pem', '.key', '.tfstate', '.tfplan', '.py', '.md'])
            text = file.read_text(encoding='utf-8')
            self.assertNotRegex(text, r'ocid1\.[a-z]+\.|BEGIN (RSA )?PRIVATE KEY|(?:\d{1,3}\.){3}\d{1,3}|C:\\Users\\')

    def test_feed_sitemap_and_svg_are_valid_xml(self):
        for file in [self.root / 'feed.xml', self.root / 'sitemap.xml', *list((self.root / 'assets').glob('*.svg'))]:
            ET.parse(file)

    def test_article_contains_the_requested_introduction_and_controls(self):
        text = (self.root / 'posts/oracle-autonomous-database-19c/index.html').read_text(encoding='utf-8')
        for phrase in ['continuous learning', 'Site Reliability Engineers', 'Always Free tier', 'production', 'sensitive', 'private remote state']:
            self.assertIn(phrase, text)
        self.assertNotIn('```mermaid', text)
        self.assertIn('diagram-mobile', text)
        self.assertIn('Content-Security-Policy', text)

    def test_raw_html_is_not_trusted(self):
        rendered, _ = build.render_article('<script>alert(1)</script>\n\n[unsafe](javascript:alert(1))')
        self.assertNotIn('<script>', rendered)
        self.assertNotIn('href="javascript:', rendered)


if __name__ == '__main__':
    unittest.main()
