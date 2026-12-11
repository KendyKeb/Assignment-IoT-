"""Fetch official ONNX models from OpenCV Zoo and YOLOv8n from Ultralytics.

Downloads only when explicitly run; keep model binaries out of Git.
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from urllib.request import urlopen

from Gateway.config.runtime import ROOT

OUT = ROOT / 'Gateway' / 'models'
OPEN_CV = {
    'face_detection_yunet_2023mar.onnx': 'https://github.com/opencv/opencv_zoo/raw/refs/heads/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx',
    'face_recognition_sface_2021dec.onnx': 'https://github.com/opencv/opencv_zoo/raw/refs/heads/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx',
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, url in OPEN_CV.items():
        dest = OUT / filename
        if dest.is_file() and dest.stat().st_size > 100_000:
            print(f'[EXISTS] {dest}')
            continue
        tmp = dest.with_suffix('.partial')
        try:
            print(f'[FETCH] {filename} from OpenCV Zoo')
            with urlopen(url, timeout=60) as resp, tmp.open('wb') as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            if tmp.stat().st_size < 100_000:
                raise RuntimeError('Downloaded file too small (maybe a Git LFS pointer)')
            os.replace(tmp, dest)
        finally:
            if tmp.exists():
                tmp.unlink()
        print(f'[OK] {filename} sha256={hashlib.sha256(dest.read_bytes()).hexdigest()}')
    import cv2
    cv2.dnn.readNetFromONNX(str(OUT / 'face_detection_yunet_2023mar.onnx'))
    cv2.dnn.readNetFromONNX(str(OUT / 'face_recognition_sface_2021dec.onnx'))
    print('[OK] OpenCV ONNX load check')

    from ultralytics import YOLO
    old = Path.cwd()
    try:
        os.chdir(OUT)
        YOLO('yolov8n.pt')  # downloads official pretrained weights when missing
    finally:
        os.chdir(old)
    dest = OUT / 'yolov8n.pt'
    if not dest.is_file():
        raise RuntimeError('YOLOv8n weights missing after installation')
    print(f'[OK] YOLOv8n {dest}, {dest.stat().st_size} bytes')


if __name__ == '__main__':
    main()
