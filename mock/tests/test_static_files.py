import os
import re
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings

from mock.core.static_storage import VersionedStaticFilesStorage

from .support import setUpModule  # noqa: F401  (blocks the real Gemini in this file)


class StaticFileTests(TestCase):
    def test_link_changes_when_the_file_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = VersionedStaticFilesStorage(location=folder, base_url='/static/')
            file = Path(folder, 'a.css')
            file.write_text('old')
            old = storage.url('a.css')
            self.assertRegex(old, r'^/static/a\.css\?v=\w{8}$')
            self.assertEqual(storage.url('a.css'), old)
            file.write_text('new')
            os.utime(file, (1, 1))
            self.assertNotEqual(storage.url('a.css'), old)
            self.assertEqual(storage.url('missing.css'), '/static/missing.css')
            self.assertNotIn('?v=', storage.url('../outside.css'))

    @override_settings(DEBUG=True)
    def test_every_page_links_versioned_css_and_js(self):
        for page in ('landing', 'about', 'blog', 'contact', 'faq', 'guide', 'pricing', 'privacy', 'terms',
                     'testimonials', 'login', 'signup', 'interview_form', 'interview_start', 'feedback'):
            html = self.client.get(f'/{page}/', follow=True).content.decode()
            links = re.findall(r'"(/static/[^"]+\.(?:css|js)[^"]*)"', html)
            self.assertTrue(links, page)
            for link in links:
                self.assertRegex(link, r'\?v=\w{8}$', page)
