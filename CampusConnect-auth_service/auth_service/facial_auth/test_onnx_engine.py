"""Test du VRAI moteur (SCRFD + ArcFace). Ignoré si les modèles ne sont pas téléchargés."""
import cv2
import numpy as np
import pytest
from django.conf import settings

from facial_auth.engines import DET_MODEL, REC_MODEL, OnnxFaceEngine

pytestmark = pytest.mark.skipif(
    not ((settings.FACE_MODELS_DIR / DET_MODEL).exists() and (settings.FACE_MODELS_DIR / REC_MODEL).exists()),
    reason="modèles absents : python manage.py download_face_models")


def _jpeg(img):
    return cv2.imencode(".jpg", img)[1].tobytes()


@pytest.fixture(scope="module")
def engine():
    return OnnxFaceEngine()


@pytest.fixture(scope="module")
def portrait():
    from skimage import data
    return cv2.cvtColor(data.astronaut(), cv2.COLOR_RGB2BGR)


def test_detects_exactly_one_face_with_normalized_embedding(engine, portrait):
    faces = engine.observe(_jpeg(portrait))
    assert len(faces) == 1
    f = faces[0]
    assert f.embedding.shape == (512,) and abs(np.linalg.norm(f.embedding) - 1) < 1e-4
    assert f.det_score > 0.6 and abs(f.yaw) < 0.3


def test_same_face_under_different_conditions_is_similar_and_stranger_is_not(engine, portrait):
    base = engine.observe(_jpeg(portrait))[0]
    darker = engine.observe(_jpeg(cv2.convertScaleAbs(portrait, alpha=0.8, beta=-15)))[0]
    resized = engine.observe(_jpeg(cv2.resize(portrait, (400, 400))))[0]
    assert engine.similarity(base.embedding, darker.embedding) > 0.6
    assert engine.similarity(base.embedding, resized.embedding) > 0.6
    stranger = np.random.default_rng(1).normal(size=512).astype(np.float32)
    assert engine.similarity(base.embedding, stranger) < settings.FACE_THRESHOLD


def test_no_face_in_noise_and_unreadable_image(engine):
    noise = np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)
    assert engine.observe(_jpeg(noise)) == []
    assert engine.observe(b"not an image") == []


def test_mirrored_face_flips_yaw_sign_consistently(engine, portrait):
    a = engine.observe(_jpeg(portrait))[0]
    b = engine.observe(_jpeg(cv2.flip(portrait, 1)))[0]
    assert abs(a.yaw + b.yaw) < 0.12   # le retournement horizontal inverse le signe
