"""Enroll webcam captures using the existing local face verifier."""
import base64
import binascii
from pathlib import Path
from threading import Lock

from Gateway.app.ai.face import FaceVerifier
from Gateway.config.runtime import ROOT, get_settings

LOCK = Lock()


def enroll_capture(request: dict) -> int:
    if not isinstance(request, dict):
        raise ValueError("Invalid enrollment request.")
    name = request.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 64:
        raise ValueError("Enter a name of at most 64 characters.")
    name = name.strip()
    if not all(char.isalnum() or char in " _-" for char in name):
        raise ValueError("Names may contain only letters, digits, spaces, underscores or hyphens.")
    if request.get("consent") is not True:
        raise ValueError("The person in the photos must give consent.")
    images = request.get("images")
    if not isinstance(images, list) or not 1 <= len(images) <= 5:
        raise ValueError("Capture between 1 and 5 photos.")

    ai = get_settings(require_password=False)["ai"]
    paths = [str(ROOT / Path(ai[key])) for key in ("yunet_model", "sface_model", "gallery_path")]
    with LOCK:
        verifier = FaceVerifier(*paths, ai["face_threshold"])
        vectors = []
        for index, image in enumerate(images, start=1):
            if not isinstance(image, str) or not image.startswith("data:image/jpeg;base64,"):
                raise ValueError("Photos must be JPEG.")
            try:
                raw = base64.b64decode(image.split(",", 1)[1], validate=True)
            except (ValueError, binascii.Error):
                raise ValueError("A photo is corrupted.") from None
            frame = verifier.cv2.imdecode(verifier.np.frombuffer(raw, dtype=verifier.np.uint8),
                                          verifier.cv2.IMREAD_COLOR)
            if frame is None or max(frame.shape[:2]) > 1920:
                raise ValueError("A photo is invalid or too large.")
            try:
                vectors.append(verifier.enroll_image(frame))
            except ValueError:
                raise ValueError(f"Photo {index} must show exactly one clear face. Please retake it.") from None
        verifier.add_person(name, vectors)
    return len(vectors)
