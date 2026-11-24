"""The Remotion preview must frame shots exactly like the final renderer: compare camera.ts with camera.py."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from p1m.render.camera import affine_for, ease

ROOT = Path(__file__).resolve().parents[1] / "remotion"
# prefer the project-local tsx (remotion devDependency), then a global one
runner = shutil.which("tsx", path=str(ROOT / "node_modules" / ".bin")) or shutil.which("tsx")


@pytest.mark.skipif(runner is None, reason="tsx not installed (cd remotion && npm install)")
def test_camera_ts_matches_python():
    out = json.loads(subprocess.run([runner, "camera.parity.ts"], cwd=ROOT, capture_output=True, text=True,
                                    check=True).stdout)
    xs = [0, 0.1, 0.33, 0.5, 0.77, 0.99, 1]
    for k in ("linear", "ease_in", "ease_out", "ease_in_out", "ease_out_back", "spring", "hold"):
        assert np.allclose(out[k], [ease(k, x) for x in xs], atol=1e-9), k
    cases = [((1920, 1080, 1080, 1920), (0.5, 0.5), 1.0, (0.5, 0.4), "cover"),
             ((1920, 1080, 1080, 1920), (0.3, 0.5), 1.3, (0.5, 0.36), "cover"),
             ((3840, 2160, 1080, 1350), (0.6, 0.4), 1.7, (0.1, 0.9), "cover"),
             ((1920, 1080, 1080, 1920), (0.5, 0.5), 1.0, (0.5, 0.5), "contain"),
             ((1920, 1080, 1080, 1920), (0.5, 0.5), 1.4, (0.3, 0.45), "contain"),
             ((1920, 1080, 1080, 1920), (0.5, 0.5), 0.8, (0.5, 0.5), "contain")]
    assert len(out["affine"]) == len(cases)
    for ts, (dims, focus, zoom, anchor, mode) in zip(out["affine"], cases):
        m = affine_for(*dims, focus, zoom, anchor, mode)
        assert np.allclose(ts, [m[0, 0], m[0, 2], m[1, 2]], atol=1e-6)
