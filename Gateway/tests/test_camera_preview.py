import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from Gateway.app.ai import preview


class CameraPreviewTests(unittest.TestCase):
    def save_detection(self, path, age):
        captured_at = (datetime.now(timezone.utc) - age).isoformat()
        path.write_text(json.dumps({
            'image': 'data:image/jpeg;base64,example', 'people': [{'status': 'known'}],
            'captured_at': captured_at, 'status': 'known',
        }), encoding='utf-8')
        return captured_at

    def test_empty_capture_preserves_person_photo_without_refreshing_its_age(self):
        with TemporaryDirectory() as directory, patch.object(
                preview, 'PREVIEW_FILE', Path(directory) / 'preview.json'):
            stamp = self.save_detection(preview.PREVIEW_FILE, timedelta(minutes=4))
            for status in ('processing', 'no_person', 'recognition_error'):
                preview.publish_preview(None, status)
                data = json.loads(preview.PREVIEW_FILE.read_text(encoding='utf-8'))
                self.assertIsNotNone(data['image'])
                self.assertEqual(data['captured_at'], stamp)
                self.assertEqual(data['status'], status)

    def test_photo_stays_until_marked_seen(self):
        with TemporaryDirectory() as directory, patch.object(
                preview, 'PREVIEW_FILE', Path(directory) / 'preview.json'):
            stamp = self.save_detection(preview.PREVIEW_FILE, timedelta(hours=3))
            self.assertIsNotNone(preview.read_preview()['image'])
            self.assertFalse(preview.dismiss_preview('older-photo'))
            self.assertIsNotNone(preview.read_preview()['image'])
            self.assertTrue(preview.dismiss_preview(stamp))
            data = preview.read_preview()
            self.assertIsNone(data['image'])
            self.assertIsNone(data['captured_at'])
            self.assertEqual(data['people'], [])
            self.assertEqual(data['status'], 'waiting')
