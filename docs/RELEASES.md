# Engine releases

The engine runs in three places: the studio PC, Modal, and the Claude cloud routine. A style or rule only counts as released when
all of them can be told apart by version, and HQ sends a job only to a computer that proved it has that version.

## The rules
1. **GitHub is the only source.** A change counts once its code, rules (`.claude/skills`), fonts, sounds, catalog entry, tests and
   `release/manifest.json` are in one commit. Private files (own sounds, commercial fonts) never go to GitHub: their checksums are
   in `release/assets.lock.json`, the files in private storage under that checksum.
2. **A release is one commit.** Its ID is the tag `engine-YYYY.MM.DD-n`. Tags are never moved.
3. **Nothing goes live by itself.** Deploying gives a release its own Modal app next to the active one. The owner makes it active
   in HQ (Editor > Settings > Engine). Going back is the same switch.
4. **A job keeps its version.** HQ freezes the release, option versions and what the look needs in the job (`engine` block). A
   computer with another version, or without e.g. the cutout model, refuses it and tells HQ why. It never makes a lesser version.
5. **Work in progress is never touched.** The PC renders from `engine-runtime`, not from the development folder.

## Making a release
| Step | Command |
|---|---|
| 1. Work on a branch, with all files the change needs | |
| 2. New private file: add it to `release/assets.lock.json` (path, sha256, size, feature) | |
| 3. Update the manifest | `p1m release manifest --write` |
| 4. Test, commit, push | `pytest -q` (also runs on GitHub: `engine-ci`) |
| 5. Put it on Modal beside the active one and test it there | `python cloud/modal/release.py stage --clip <private clip>` (Modal tool's Python), or Actions > `engine-release` |
| 6. **Look at the test videos** in `.tmp/releases/<commit>/` | |
| 7. Tag it | `git tag engine-2026.12.29-1 <commit>`, push the tag |
| 8. Hand it to HQ, on the studio PC (it has the style previews) | `python cloud/modal/release.py register --previews <dev folder>/catalog` (engine Python). After a run on Actions first `release.py check` |
| 9. The owner approves: HQ > Editor > Settings > Engine > Make active | |
| 10. The PC follows by itself between two jobs. Check that the Engine page says "Up to date" | |

`catalog/options.json` goes to HQ only with a release that passed (`register` sends it). Never run `p1m catalog --publish` for a style
that has no active release.

## Going back
HQ > Editor > Settings > Engine > **Go back**. New jobs use the earlier release at once: its Modal app is still there, and the PC still has
its folder. Running and queued jobs finish on the version they were sent with. `modal app rollback` is not used (it needs a bigger plan).
If a release doesn't start on the PC three times in a row, the launcher returns to the previous one by itself.

## Checks
- `p1m release check [--deep]`: which version this is, whether every file is there and unchanged, and what this computer can make.
- `p1m release job <payload.json>`: may this job run here? Exit code 4 = no, with the reason.
- `p1m release smoke <clip> --out <folder>`: three short real videos (standard, Every Word, own colour) and what is wrong with them.
- `python cloud/modal/release.py check`: the same from inside a rented computer. A finished deploy proves nothing; this does.

## The PC
`scripts/setup_runtime.ps1 -Data <development folder> -Sha <commit>` creates `engine-runtime` (own clone, private files, one folder per
release). `-Install` makes the render worker start from there. Nothing is deleted from it automatically.

## The Claude cloud routine
It has no graphics card and none of the private sounds, so by rule 4 it can't make the current styles. It checks out the job's exact commit
and runs `p1m release job`; HQ doesn't send versioned jobs to it unless a verified run said it can.

## GitHub Actions: what the owner sets up once
Repo > Settings > Environments > New environment `engine-staging` (tick "Required reviewers" and add yourself). In it: secrets
`MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET` (a Modal token made for this). Without them, releases are made from the studio PC with the same commands.
