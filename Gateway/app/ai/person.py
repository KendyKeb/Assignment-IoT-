"""YOLOv8n person detection, COCO class 0.  Runs on the PC only."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any

@dataclass(frozen=True)
class PersonBox:
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float

class YoloPersonDetector:
    def __init__(self, model_path: str, confidence: float = 0.5):
        from ultralytics import YOLO  # optional heavy dependency, imported on demand
        model_file = Path(model_path)
        if not model_file.is_file():
            raise FileNotFoundError(f"YOLOv8n weights missing: {model_file}. Run: python -m Gateway.tools.setup_ai_models")
        self.model = YOLO(str(model_file))
        self.confidence = float(confidence)

    def detect(self, frame: Any) -> list[PersonBox]:
        results = self.model.predict(source=frame, classes=[0], conf=self.confidence, verbose=False)
        found: list[PersonBox] = []
        for result in results:
            if result.boxes is None:
                continue
            for xyxy, score in zip(result.boxes.xyxy.cpu().tolist(), result.boxes.conf.cpu().tolist()):
                x1, y1, x2, y2 = [int(round(v)) for v in xyxy]
                found.append(PersonBox(x1, y1, x2, y2, float(score)))
        return found
