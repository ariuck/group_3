from django.test import TestCase


class KimchiIndexTests(TestCase):
    def test_index(self):
        r = self.client.get("/kimchi/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["app"], "kimchi")
