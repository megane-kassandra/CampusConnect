"""Moteurs d'analyse faciale (adapter FaceEngine, D5/D7).

- OnnxFaceEngine : SCRFD (détection + 5 points) + MobileFaceNet/ArcFace (embeddings 512-d), via onnxruntime,
  modèles InsightFace « buffalo_sc ». 100 % local : aucune image ne quitte le serveur.
- FakeFaceEngine : tests, sans matériel ni modèle.
"""
import hashlib
import json
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from django.conf import settings

from authentication.domain.exceptions import DomainError

DET_MODEL = "det_500m.onnx"
REC_MODEL = "w600k_mbf.onnx"
MODEL_SHA256 = {
    DET_MODEL: "5e4447f50245bbd7966bd6c0fa52938c61474a04ec7def48753668a9d8b4ea3a",
    REC_MODEL: "9cc6e4a75f0e2bf0b1aed94578f144d15175f357bdc05e815e5c4a02b319eb4f",
}


class FaceEngineUnavailable(DomainError):
    code, http_status = "FACE_ENGINE_UNAVAILABLE", 503
    message = "Modèles faciaux absents : exécutez « python manage.py download_face_models »."


@dataclass
class FaceObservation:
    embedding: np.ndarray      # float32, norme 1
    yaw: float                 # (nez - milieu des yeux) / distance inter-oculaire ; ~0 de face
    det_score: float
    size_px: float             # plus petit côté de la boîte
    sharpness: float           # variance du Laplacien du visage
    brightness: float          # luminance moyenne 0..255


class FaceEngine(ABC):
    model_name = "unknown"
    model_version = "0"

    @abstractmethod
    def observe(self, image_bytes: bytes) -> list:
        """Retourne la liste de TOUS les visages détectés (vide si aucun)."""

    @staticmethod
    def similarity(a, b) -> float:
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


# ------------------------------------------------------------------ ONNX (SCRFD + ArcFace)
_ARCFACE_DST = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                         [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float32)


def _nms(boxes, scores, thresh):
    order = scores.argsort()[::-1]
    keep = []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    while order.size:
        i = order[0]
        keep.append(i)
        xx1, yy1 = np.maximum(x1[i], x1[order[1:]]), np.maximum(y1[i], y1[order[1:]])
        xx2, yy2 = np.minimum(x2[i], x2[order[1:]]), np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0, xx2 - xx1 + 1) * np.maximum(0, yy2 - yy1 + 1)
        iou = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[1:][iou <= thresh]
    return keep


class OnnxFaceEngine(FaceEngine):
    model_name = "insightface-buffalo_sc"
    model_version = "scrfd500m+w600k_mbf"
    DET_SIZE = 640
    DET_THRESH = 0.5

    def __init__(self, models_dir=None):
        import cv2
        import onnxruntime as ort
        self.cv2 = cv2
        directory = models_dir or settings.FACE_MODELS_DIR
        det_path, rec_path = directory / DET_MODEL, directory / REC_MODEL
        if not det_path.exists() or not rec_path.exists():
            raise FaceEngineUnavailable()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.log_severity_level = 3
        self._det = ort.InferenceSession(str(det_path), options, providers=["CPUExecutionProvider"])
        self._rec = ort.InferenceSession(str(rec_path), options, providers=["CPUExecutionProvider"])
        self._lock = threading.Lock()
        self._anchor_cache = {}

    # -- détection
    def _anchors(self, h, w, stride):
        key = (h, w, stride)
        if key not in self._anchor_cache:
            ys, xs = np.mgrid[:h, :w]
            centers = np.stack([xs, ys], axis=-1).reshape(-1, 2).astype(np.float32) * stride
            self._anchor_cache[key] = np.repeat(centers, 2, axis=0)  # 2 ancres par position
        return self._anchor_cache[key]

    def _detect(self, img):
        cv2, size = self.cv2, self.DET_SIZE
        h, w = img.shape[:2]
        scale = size / max(h, w)
        resized = cv2.resize(img, (int(w * scale), int(h * scale)))
        canvas = np.zeros((size, size, 3), dtype=np.uint8)
        canvas[:resized.shape[0], :resized.shape[1]] = resized
        blob = cv2.dnn.blobFromImage(canvas, 1.0 / 128, (size, size), (127.5, 127.5, 127.5), swapRB=True)
        with self._lock:
            outs = self._det.run(None, {self._det.get_inputs()[0].name: blob})
        boxes, scores, kpss = [], [], []
        for idx, stride in enumerate((8, 16, 32)):
            score = outs[idx].reshape(-1)
            bbox = outs[idx + 3].reshape(-1, 4) * stride
            kps = outs[idx + 6].reshape(-1, 10) * stride
            anchors = self._anchors(size // stride, size // stride, stride)
            keep = np.where(score >= self.DET_THRESH)[0]
            if keep.size == 0:
                continue
            a, b, k = anchors[keep], bbox[keep], kps[keep]
            boxes.append(np.stack([a[:, 0] - b[:, 0], a[:, 1] - b[:, 1], a[:, 0] + b[:, 2], a[:, 1] + b[:, 3]], axis=1))
            kpss.append(np.stack([a[:, [0]] + k[:, 0::2], a[:, [1]] + k[:, 1::2]], axis=-1).reshape(-1, 5, 2))
            scores.append(score[keep])
        if not boxes:
            return []
        boxes, scores, kpss = np.concatenate(boxes) / scale, np.concatenate(scores), np.concatenate(kpss) / scale
        return [(boxes[i], float(scores[i]), kpss[i]) for i in _nms(boxes, scores, 0.4)]

    # -- reconnaissance
    def _embed(self, img, kps):
        cv2 = self.cv2
        matrix, _ = cv2.estimateAffinePartial2D(kps.astype(np.float32), _ARCFACE_DST, method=cv2.LMEDS)
        if matrix is None:
            return None
        aligned = cv2.warpAffine(img, matrix, (112, 112), borderValue=0.0)
        blob = cv2.dnn.blobFromImage(aligned, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
        with self._lock:
            vec = self._rec.run(None, {self._rec.get_inputs()[0].name: blob})[0][0]
        return (vec / (np.linalg.norm(vec) + 1e-9)).astype(np.float32)

    def observe(self, image_bytes):
        cv2 = self.cv2
        img = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return []
        h, w = img.shape[:2]
        if max(h, w) > 1600:  # borne la charge et les « bombes de décompression »
            ratio = 1600 / max(h, w)
            img = cv2.resize(img, (int(w * ratio), int(h * ratio)), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        observations = []
        for box, score, kps in self._detect(img):
            embedding = self._embed(img, kps)
            if embedding is None:
                continue
            x1, y1, x2, y2 = [int(v) for v in box]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(img.shape[1], x2), min(img.shape[0], y2)
            crop = gray[y1:y2, x1:x2]
            if crop.size == 0:
                continue
            eye_l, eye_r, nose = kps[0], kps[1], kps[2]
            eye_dist = max(abs(eye_r[0] - eye_l[0]), 1e-6)
            yaw = float((nose[0] - (eye_l[0] + eye_r[0]) / 2) / eye_dist)
            observations.append(FaceObservation(
                embedding=embedding, yaw=yaw, det_score=score, size_px=float(min(x2 - x1, y2 - y1)),
                sharpness=float(cv2.Laplacian(crop, cv2.CV_64F).var()), brightness=float(crop.mean())))
        return observations


# ------------------------------------------------------------------ Faux moteur (tests)
class FakeFaceEngine(FaceEngine):
    """L'« image » est un JSON : {"id": "alice", "yaw": 0.0, "faces": 1, "score": 0.9, ...}."""
    model_name, model_version = "fake", "1"

    @staticmethod
    def vector(identity):
        seed = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:8], "big")
        vec = np.random.default_rng(seed).normal(size=512).astype(np.float32)
        return vec / np.linalg.norm(vec)

    def observe(self, image_bytes):
        try:
            spec = json.loads(image_bytes.decode())
        except Exception:
            return []
        faces = spec.get("faces", 1)
        return [FaceObservation(
            embedding=self.vector(spec["id"] if i == 0 else spec["id"] + str(i)), yaw=float(spec.get("yaw", 0.0)),
            det_score=float(spec.get("score", 0.95)), size_px=float(spec.get("size", 200)),
            sharpness=float(spec.get("sharp", 150)), brightness=float(spec.get("bright", 120))) for i in range(faces)]


@lru_cache(maxsize=1)
def build_engine():
    if settings.FACE_ENGINE == "fake":
        return FakeFaceEngine()
    return OnnxFaceEngine()
