#!/usr/bin/env python3
import datetime
from email.message import Message
import json
import os
import struct
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "jobs"))
import photo_registry
import wm


class PhotoRegistryTests(unittest.TestCase):
    def test_expiring_negative_cache_uses_capped_backoff(self):
        now = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)
        permanent = photo_registry.negative_entry("nophoto", 1, now)
        transient = photo_registry.negative_entry("network", 8, now)
        self.assertEqual(permanent["expiresAt"], "2025-01-31T00:00:00+00:00")
        self.assertEqual(transient["expiresAt"], "2025-01-08T00:00:00+00:00")
        self.assertTrue(photo_registry.cache_active(permanent, now))
        self.assertFalse(photo_registry.cache_active(permanent, now + datetime.timedelta(days=31)))
        self.assertFalse(photo_registry.cache_active("nophoto", now))

    def test_failure_classification_keeps_transient_errors_out_of_permanent_cache(self):
        self.assertEqual(photo_registry.failure_class("nophoto"), "permanent")
        self.assertEqual(photo_registry.failure_class("notphoto"), "permanent")
        self.assertEqual(photo_registry.failure_class("network"), "transient")
        self.assertEqual(photo_registry.failure_class("source-rejected"), "transient")
        self.assertEqual(photo_registry.failure_class("", 404), "permanent")
        self.assertEqual(photo_registry.failure_class("", 503), "transient")

    def test_image_metadata_comes_from_signature_not_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "image.jpg")
            with open(path, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + struct.pack(">II", 23, 17))
            self.assertEqual(photo_registry.image_info(path), ("image/png", (23, 17)))

    def test_species_pictures_by_species_id_are_checked_without_the_title_lists(self):   # #934: the title lists are gone; no list at all means no species pictures
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "repo")
            os.makedirs(os.path.join(root, "lib"))
            photos = os.path.join(root, "photos")
            os.makedirs(os.path.join(photos, "places"))
            with open(os.path.join(photos, "places", "places.json"), "w", encoding="utf-8") as f:
                json.dump({}, f)
            row = {"f": "0123456789ab.webp", "a": "Photographer", "l": "CC BY 4.0", "lu": "https://creativecommons.org/licenses/by/4.0",
                   "p": "https://commons.wikimedia.org/wiki/File:File.jpg", "wiki": "Verified species"}
            by_id = os.path.join(photos, "species_pictures.json")
            with patch.object(photo_registry, "__file__", os.path.join(root, "lib", "photo_registry.py")):
                with open(by_id, "w", encoding="utf-8") as f:
                    json.dump({"verified-species": row}, f)
                photo_registry.validate()
                os.remove(by_id); photo_registry.validate()   # a tree with no species list validates (nothing to check)
                with open(by_id, "w", encoding="utf-8") as f:
                    json.dump({"verified-species": row}, f)
                row["a"] = "Unknown author"
                with open(by_id, "w", encoding="utf-8") as f:
                    json.dump({"verified-species": row}, f)
                with self.assertRaisesRegex(ValueError, "verified-species: species photo metadata is missing an explicit author"):
                    photo_registry.validate()

    def test_place_pictures_are_checked_from_their_record_files(self):   # #2020: no combined places.json once the records exist
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "repo"); os.makedirs(os.path.join(root, "lib")); os.makedirs(os.path.join(root, "photos", "places"))
            rec = os.path.join(root, "photos", "place-records", "aa"); os.makedirs(rec)
            with open(os.path.join(rec, "aapark.json"), "w", encoding="utf-8") as f: json.dump({"pic": {"f": "aapark.jpg"}}, f)
            with patch.object(photo_registry, "__file__", os.path.join(root, "lib", "photo_registry.py")):
                with self.assertRaises(ValueError): photo_registry.validate()   # the record names a picture that is not there: it is read, and the missing file is found

    def test_wikimedia_retry_after_is_bounded(self):
        headers = Message()
        headers["Retry-After"] = "301"
        error = urllib.error.HTTPError("https://en.wikipedia.org/api", 429, "throttled", headers, None)
        with patch.object(wm.urllib.request, "urlopen", side_effect=error), patch.object(wm.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "retry-after exceeds bounded wait"):
                wm.get("https://en.wikipedia.org/api")


class MissingStatusSchemaTests(unittest.TestCase):
    def test_the_schema_allows_exactly_the_permanent_statuses(self):
        """A status a job can write (PERMANENT) must be one the schema accepts, or its data pull request fails validation (wrongpage, 14 Nov)."""
        schema = json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "build", "schemas", "photo-missing.schema.json")))
        self.assertEqual(set(schema["additionalProperties"]["properties"]["status"]["enum"]), set(photo_registry.PERMANENT))

    def test_place_credit_pages_may_be_on_inaturalist(self):
        """iNaturalist place pictures (#675) credit a photo page on www.inaturalist.org; the validator must accept it and still refuse other hosts."""
        ok = photo_registry.safe_https("https://www.inaturalist.org/photos/123", photo_registry.PLACE_CREDIT_HOSTS)
        bad = photo_registry.safe_https("https://example.com/photos/123", photo_registry.PLACE_CREDIT_HOSTS)
        self.assertTrue(ok)
        self.assertFalse(bad)


if __name__ == "__main__":
    unittest.main()
