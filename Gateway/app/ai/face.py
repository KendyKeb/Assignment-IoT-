"""OpenCV YuNet + SFace: local face enrollment/verification.

This is biometric data. Store templates only locally with explicit consent;
never ship the templates or raw images to GitHub/CoreIOT.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any


def _dependencies():
    import cv2
    import numpy as np
    if not hasattr(cv2, 'FaceDetectorYN') or not hasattr(cv2, 'FaceRecognizerSF'):
        raise RuntimeError('OpenCV build lacks YuNet/SFace: install requirements-ai.txt')
    return cv2, np


class FaceVerifier:
    def __init__(self, yunet_model: str, sface_model: str, gallery_path: str, threshold: float = 0.45):
        cv2, np = _dependencies()
        for path in (yunet_model, sface_model):
            if not Path(path).is_file():
                raise FileNotFoundError(f'Face model missing: {path}. Run: python -m Gateway.tools.setup_ai_models')
        self.cv2 = cv2
        self.np = np
        self.detector = cv2.FaceDetectorYN.create(str(yunet_model), '', (320, 320), score_threshold=0.85)
        self.recognizer = cv2.FaceRecognizerSF.create(str(sface_model), '')
        self.gallery_path = Path(gallery_path)
        self.threshold = float(threshold)
        self.gallery = self._read_gallery()

    def _read_gallery(self) -> dict[str, list[Any]]:
        if not self.gallery_path.exists():
            return {}
        obj = json.loads(self.gallery_path.read_text(encoding='utf-8'))
        if not isinstance(obj, dict) or obj.get('version') != 1 or not isinstance(obj.get('people'), dict):
            raise ValueError('Invalid face gallery format')
        gallery = {}
        for name, embeddings in obj['people'].items():
            if not isinstance(name, str) or not isinstance(embeddings, list):
                raise ValueError('Invalid face gallery entries')
            vectors = []
            for entry in embeddings:
                feature = self.np.asarray(entry, dtype=self.np.float32).reshape(1, -1)
                if feature.size < 32 or not self.np.all(self.np.isfinite(feature)):
                    raise ValueError('Invalid gallery feature')
                vectors.append(feature)
            gallery[name] = vectors
        return gallery

    def faces(self, frame: Any) -> list[Any]:
        h, w = frame.shape[:2]
        self.detector.setInputSize((w, h))
        _ok, faces = self.detector.detect(frame)
        return [] if faces is None else list(faces)

    def feature(self, frame: Any, face: Any):
        cropped = self.recognizer.alignCrop(frame, face)
        return self.recognizer.feature(cropped)

    def enroll_image(self, frame: Any) -> list[float]:
        faces = self.faces(frame)
        if len(faces) != 1:
            raise ValueError('Enrollment photo must contain exactly one detectable face')
        return self.feature(frame, faces[0]).reshape(-1).astype(float).tolist()

    def add_person(self, name: str, vectors: list[list[float]]) -> None:
        if not name or len(name) > 64 or not all(c.isalnum() or c in ' _-' for c in name):
            raise ValueError('name may contain only letters, digits, underscores, dashes and spaces')
        if not 1 <= len(vectors) <= 10:
            raise ValueError('provide 1..10 consented reference images')
        current = {k: [v.reshape(-1).tolist() for v in values] for k, values in self.gallery.items()}
        current[name] = vectors
        self.gallery_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.gallery_path.with_suffix(self.gallery_path.suffix + '.tmp')
        try:
            with temp.open('w', encoding='utf-8') as stream:
                json.dump({'version': 1, 'people': current}, stream, ensure_ascii=False)
            os.replace(temp, self.gallery_path)
        finally:
            if temp.exists():
                temp.unlink()
        self.gallery = self._read_gallery()

    def verify(self, frame: Any, person: Any, faces: list[Any]) -> tuple[str, str]:
        """Return (status, reason). No identity names leave this module."""
        # Match face center to one YOLO person box (strict, conservative).
        inside = []
        for face in faces:
            x, y, width, height = [float(v) for v in face[:4]]
            cx, cy = x + width / 2, y + height / 2
            if person.x1 <= cx <= person.x2 and person.y1 <= cy <= person.y2:
                inside.append(face)
        if len(inside) != 1:
            return 'unverified', 'face_not_visible_or_ambiguous'
        self.gallery = self._read_gallery()
        if not self.gallery or not any(self.gallery.values()):
            return 'unverified', 'no_consented_enrollment'
        feature = self.feature(frame, inside[0])
        score = max(
            float(self.recognizer.match(feature, ref, self.cv2.FaceRecognizerSF_FR_COSINE))
            for vectors in self.gallery.values() for ref in vectors
        )
        return ('known', 'face_verified') if score >= self.threshold else ('unverified', 'no_gallery_match')
