"""Consent-required enrollment using local reference photos (not uploaded)."""
from __future__ import annotations
import argparse
from pathlib import Path

from Gateway.app.ai.face import FaceVerifier
from Gateway.config.runtime import ROOT, get_settings


def resolve(root, raw):
    path = Path(raw)
    return str(path if path.is_absolute() else root / path)


def main():
    parser = argparse.ArgumentParser(description='Enroll consenting person into private SFace gallery')
    parser.add_argument('--name', required=True, help='Local label, no names sent to CoreIOT')
    parser.add_argument('--images', required=True, nargs='+', help='1 to 10 consented photos with single clear face')
    parser.add_argument('--consent-confirmed', action='store_true', help='I have explicit permission to enroll this person')
    args = parser.parse_args()
    if not args.consent_confirmed:
        parser.error('--consent-confirmed is required; do not enroll without permission')
    if not 1 <= len(args.images) <= 10:
        parser.error('Use 1..10 images')
    ai = get_settings(require_password=False)['ai']
    verifier = FaceVerifier(resolve(ROOT, ai['yunet_model']), resolve(ROOT, ai['sface_model']),
                            resolve(ROOT, ai['gallery_path']), ai['face_threshold'])
    import cv2
    vectors = []
    for filename in args.images:
        frame = cv2.imread(filename)
        if frame is None:
            parser.error(f'Cannot read image: {filename}')
        vectors.append(verifier.enroll_image(frame))
    verifier.add_person(args.name, vectors)
    print(f'[OK] Stored {len(vectors)} face template(s) for one consenting person locally.')
    print('Private embeddings file:', verifier.gallery_path)
    print('Reference images stay at their original paths; never commit or upload them.')


if __name__ == '__main__':
    main()
