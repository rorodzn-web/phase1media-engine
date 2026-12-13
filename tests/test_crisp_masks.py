"""Crisp masks (2026-12-12): head close-up crop planning and the crisp matte (no GPU, synthetic masks)."""
import numpy as np

from p1m.masking.head_pass import head_box, plan_chunks
from p1m.masking.refine import crisp_matte, refine
from p1m.timeline.schema import MaskRefine


def person(h=1280, w=720, cx=360, top=300, head_r=90):
    """Synthetic subject: a round head on wide shoulders."""
    yy, xx = np.mgrid[0:h, 0:w]
    head = (xx - cx) ** 2 + (yy - (top + head_r)) ** 2 < head_r ** 2
    body = (yy > top + 2 * head_r - 10) & (np.abs(xx - cx) < 260)
    return (head | body).astype(np.float32)


def test_head_box_wraps_the_head_with_room_for_hair():
    m = person()
    x0, y0, x1, y1 = head_box(m, 1080, 1920)
    assert 0 < x0 < 360 / 720 < x1 < 1
    assert y0 < 300 / 1280 < y1                 # starts above the crown
    assert (x1 - x0) < 0.7                      # a close-up, not the whole frame


def test_head_box_none_without_a_subject():
    assert head_box(np.zeros((1280, 720), np.float32), 1080, 1920) is None


def test_plan_chunks_splits_on_gaps_and_length():
    b = (0.3, 0.1, 0.7, 0.5)
    boxes = [b] * 50 + [None] * 3 + [b] * 10
    ch = plan_chunks(boxes, max_len=45)
    assert [(c["f0"], c["f1"]) for c in ch] == [(0, 45), (45, 50), (53, 63)]


def test_plan_chunks_splits_when_the_head_moves_a_lot():
    boxes = [(0.1 + 0.02 * i, 0.1, 0.4 + 0.02 * i, 0.5) for i in range(30)]
    ch = plan_chunks(boxes)
    assert len(ch) > 1


class FakeSeq:
    def __init__(self, p, head=None):
        self.p, self.head = p, head

    def at(self, t, temporal=0.5):
        return self.p

    def index(self, t):
        return 0


class FakeHead:
    def __init__(self, hp, box):
        self.hp, self.box = hp, box

    def at(self, i):
        return (self.hp, self.box) if i == 0 else None


def soft_edge_mask():
    """Low-res probability with a wide unsure band (like an enlarged SAM 2 mask)."""
    x = np.linspace(-1, 1, 180, dtype=np.float32)
    row = 1 / (1 + np.exp(-x * 6))
    return np.tile(row, (320, 1))


def test_crisp_matte_has_a_narrower_edge_than_soft():
    p = soft_edge_mask()
    frame = np.full((1920, 1080, 3), 128, np.uint8)
    M = np.array([[1, 0, 0], [0, 1, 0]], np.float64)
    crisp = crisp_matte(FakeSeq(p), 0, M, 1080, 1920, frame, edge=0)
    import cv2
    soft = refine(cv2.resize(p, (1080, 1920)), None, edge=0, feather=1.0)
    band = lambda a: int(((a > 0.05) & (a < 0.95)).sum())  # noqa: E731
    assert band(crisp) < 0.5 * band(soft)


def test_crisp_matte_uses_the_head_close_up_inside_its_crop():
    p = np.zeros((320, 180), np.float32)                  # main mask: nothing
    hp = np.ones((200, 200), np.float32)                  # close-up: all subject
    seq = FakeSeq(p, FakeHead(hp, [0.25, 0.25, 0.75, 0.5]))
    frame = np.zeros((1920, 1080, 3), np.uint8)
    M = np.array([[1, 0, 0], [0, 1, 0]], np.float64)
    a = crisp_matte(seq, 0, M, 1080, 1920, frame, edge=0, temporal=0)
    assert a[700, 540] > 0.95                              # centre of the crop
    assert a[100, 100] < 0.05                              # outside it


def test_mask_refine_defaults_to_crisp():
    r = MaskRefine()
    assert r.mode == "crisp" and r.feather == 0.0 and r.temporal == 0.25
    assert MaskRefine(mode="soft", temporal=0.5, feather=1.0).mode == "soft"
