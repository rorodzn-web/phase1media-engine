"""Engine releases: one version on GitHub, and proof of what each computer really runs (docs/RELEASES.md).

A release is a commit. `release/manifest.json` (generated, committed) says which styles, caption styles, placements and
effects that commit has, a version for each, and what a computer needs to make it. `release/assets.lock.json` lists the
files that can't be on the public GitHub (the owner's sounds and fonts) and the model weights, each with its checksum.

Standard library only: the small Modal containers, the PC's launcher and GitHub Actions use it without the engine.

    python -m p1m.release manifest [--write]     is the committed manifest up to date? / rebuild it
    python -m p1m.release check [--deep]         what this computer runs, what it can make, what is wrong
    python -m p1m.release job <payload.json>     may this computer make this job?
    python -m p1m.release assets push|pull|verify --store <folder>
"""
from .core import (ROOT, Incompatible, block_for, build_manifest, check, check_job, git_sha, install_assets,
                   load_manifest, manifest_digest, push_assets)

__all__ = ["ROOT", "Incompatible", "block_for", "build_manifest", "check", "check_job", "git_sha", "install_assets",
           "load_manifest", "manifest_digest", "push_assets"]
