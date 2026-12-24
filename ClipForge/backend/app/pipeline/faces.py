"""Face detection: OpenCV YuNet (MIT, bundled ONNX), Haar cascade fallback."""
from __future__ import annotations

import os
import threading

import cv2
import numpy as np

from ..config import ASSETS_DIR

YUNET = ASSETS_DIR / "face_detection_yunet_2023mar.onnx"
_tls = threading.local()
cv2.setLogLevel(2) if hasattr(cv2, "setLogLevel") else None
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")


def backend_name() -> str:
    return "YuNet (OpenCV DNN)" if YUNET.exists() else "Haar cascade (OpenCV)"


def _detector(w: int, h: int):
    d = getattr(_tls, "det", None)
    if YUNET.exists():
        if d is None or getattr(_tls, "kind", "") != "yunet":
            # OpenCV's native path reader cannot open all Windows Unicode paths.
            weights = np.frombuffer(YUNET.read_bytes(), dtype=np.uint8)
            d = cv2.FaceDetectorYN.create("onnx", weights, np.empty(0, np.uint8), (w, h), 0.6, 0.3, 50)
            _tls.det, _tls.kind = d, "yunet"
        d.setInputSize((w, h))
        return d
    if d is None:
        d = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
        _tls.det, _tls.kind = d, "haar"
    return d


def detect(frame_bgr: np.ndarray) -> list[dict]:
    """Return faces as normalized boxes: x, y, w, h (0..1), score, mouth (x,y)."""
    h, w = frame_bgr.shape[:2]
    det = _detector(w, h)
    out: list[dict] = []
    if getattr(_tls, "kind", "") == "yunet":
        _, faces = det.detect(frame_bgr)
        if faces is None:
            return out
        for f in faces:
            x, y, fw, fh = map(float, f[:4])
            mouth_x = (f[10] + f[12]) / 2
            mouth_y = (f[11] + f[13]) / 2
            out.append({"x": x / w, "y": y / h, "w": fw / w, "h": fh / h, "score": float(f[14]),
                        "mx": float(mouth_x) / w, "my": float(mouth_y) / h})
    else:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        rects = det.detectMultiScale(gray, 1.15, 5, minSize=(24, 24))
        for (x, y, fw, fh) in rects:
            out.append({"x": x / w, "y": y / h, "w": fw / w, "h": fh / h, "score": 0.8,
                        "mx": (x + fw / 2) / w, "my": (y + fh * 0.78) / h})
    return [f for f in out if f["w"] > 0.01 and f["h"] > 0.01]
