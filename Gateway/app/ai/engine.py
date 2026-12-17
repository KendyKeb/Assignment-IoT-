"""Door-triggered webcam analysis. No face names/images are stored in telemetry.

Each detected person is verified separately against the local gallery.
Failure to verify cannot be treated as identity proof or used to unlock a door.
"""
from __future__ import annotations
import logging
import sys
import time
from dataclasses import dataclass
from typing import Any

from Gateway.app.ai.preview import publish_preview

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class AiOutcome:
    identity_status: str
    person_count: int
    reason: str


def decide_status(samples: list[tuple[int, str, str]], min_known_frames: int = 2) -> AiOutcome:
    """Samples: (person_count, frame_status, reason); conservative across frames."""
    if not samples:
        return AiOutcome('recognition_error', 0, 'no_frames')
    count = max(s[0] for s in samples)
    if any(s[1] == 'recognition_error' for s in samples):
        return AiOutcome('recognition_error', count, 'frame_analysis_failed')
    if count == 0:
        return AiOutcome('no_person', 0, 'person_not_detected')
    for sample in samples:
        if sample[1] == 'unverified':
            return AiOutcome('unverified', count, sample[2])
    known = sum(s[1] == 'known' for s in samples)
    if known >= min_known_frames:
        return AiOutcome('known', count, 'repeated_face_verification')
    return AiOutcome('unverified', count, 'insufficient_confirmed_frames')


class CameraAiEngine:
    def __init__(self, settings: dict[str, Any], person_detector=None, face_verifier=None, capture_factory=None):
        self.cfg = settings
        self._person = person_detector
        self._face = face_verifier
        self._capture_factory = capture_factory
        self.person_results = []

    def _initialize(self) -> None:
        if self._person is None:
            from Gateway.app.ai.person import YoloPersonDetector
            self._person = YoloPersonDetector(self.cfg['yolo_model'], self.cfg['person_confidence'])
        if self._face is None:
            from Gateway.app.ai.face import FaceVerifier
            self._face = FaceVerifier(self.cfg['yunet_model'], self.cfg['sface_model'],
                                      self.cfg['gallery_path'], self.cfg['face_threshold'])

    def analyze_frame(self, frame: Any) -> tuple[int, str, str]:
        self.person_results = []
        persons = self._person.detect(frame)
        if not persons:
            return 0, 'no_person', 'person_not_detected'
        faces = self._face.faces(frame)
        assigned_faces = [[] for person in persons]
        for face in faces:
            x, y, width, height = [float(value) for value in face[:4]]
            cx, cy = x + width / 2, y + height / 2
            candidates = [index for index, person in enumerate(persons)
                          if person.x1 <= cx <= person.x2 and person.y1 <= cy <= person.y2]
            if candidates:
                # Give an overlapping face to one person box, using YOLO confidence.
                owner = max(candidates, key=lambda index: persons[index].confidence)
                assigned_faces[owner].append(face)
        for person, local_faces in zip(persons, assigned_faces):
            status, reason = self._face.verify(frame, person, local_faces)
            self.person_results.append({
                "box": [person.x1, person.y1, person.x2, person.y2],
                "status": status, "reason": reason,
            })
        for result in self.person_results:
            if result["status"] != "known":
                return len(persons), result["status"], result["reason"]
        return len(persons), 'known', 'faces_verified'

    def analyze(self) -> AiOutcome:
        """Capture a short burst on trigger; release camera in all cases."""
        self.person_results = []

        def finish(outcome: AiOutcome) -> AiOutcome:
            publish_preview(None, outcome.identity_status, outcome.reason)
            return outcome

        publish_preview(None, "processing")
        try:
            self._initialize()
            if self._capture_factory is None:
                import cv2
                capture = cv2.VideoCapture(int(self.cfg['camera_index']),
                                           cv2.CAP_DSHOW if sys.platform == 'win32' else cv2.CAP_ANY)
            else:
                capture = self._capture_factory()
            try:
                if not capture.isOpened():
                    return finish(AiOutcome('recognition_error', 0, 'camera_unavailable'))
                samples = []
                for i in range(int(self.cfg['sample_frames'])):
                    ok, frame = capture.read()
                    if not ok or frame is None:
                        return finish(AiOutcome('recognition_error', 0, 'camera_read_failed'))
                    try:
                        samples.append(self.analyze_frame(frame))
                        if self.person_results:
                            publish_preview(frame, "processing", people=self.person_results)
                    except Exception:
                        logger.exception('YOLO/SFace analysis failed')
                        return finish(AiOutcome('recognition_error', 0, 'inference_failed'))
                    if i + 1 < int(self.cfg['sample_frames']):
                        time.sleep(float(self.cfg['frame_spacing_seconds']))
                return finish(decide_status(samples, min_known_frames=int(self.cfg['min_known_frames'])))
            finally:
                capture.release()
        except Exception:
            # Camera/model errors are represented explicitly; never green on exception.
            logger.exception('AI model initialization or camera capture failed')
            return finish(AiOutcome('recognition_error', 0, 'model_initialization_failed'))
