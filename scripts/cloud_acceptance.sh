#!/usr/bin/env bash
# Phase1Media engine - P0 cloud acceptance test (docs/INTEGRATION_PLAN.md). Run from the repo root in a cloud
# session; long, so start it in the background and poll the log:
#   nohup bash scripts/cloud_acceptance.sh > cloud_acceptance.log 2>&1 &
# Re-creates the hormozi-dialed edit from fixtures/ (portable bundle), regenerates the V2 plan with the chosen
# chime (P1M_CHIME = jofae | ding_greenvw | glass_ding | bell_short_3_joao | none), renders the final on CPU and
# writes cloud_runs/<stamp>/ (report.md, timings.tsv, render.json, doctor.txt, 540p preview, QA frames).
# report.md is written on every exit, including early failures.
set -uo pipefail
cd "$(dirname "$0")/.."
STAMP=${STAMP:-$(date -u +%Y%m%d-%H%M)}
OUT=cloud_runs/$STAMP
mkdir -p "$OUT"
T="$OUT/timings.tsv"; printf 'stage\tseconds\tstatus\n' > "$T"
FAILED=0
export P1M_SAM2_CPU_MODEL=${P1M_SAM2_CPU_MODEL:-small} P1M_CHIME=${P1M_CHIME:-none}

stage() {  # stage <name> <cmd...>
  local name=$1; shift; local t0; t0=$(date +%s)
  echo "== [$name] $*"
  "$@"; local rc=$?
  printf '%s\t%s\t%s\n' "$name" $(( $(date +%s) - t0 )) "$([ $rc -eq 0 ] && echo ok || echo "FAIL($rc)")" >> "$T"
  [ $rc -eq 0 ] || { echo "!! stage $name failed ($rc)"; FAILED=1; }
  return $rc
}

write_report() {
  [ -n "${REPORTED:-}" ] && return; REPORTED=1
  local result=FAIL
  [ "$FAILED" -eq 0 ] && [ -f "$OUT/render.json" ] && result=PASS
  {
    echo "# Cloud acceptance $STAMP"
    echo
    echo "- commit: $(git rev-parse --short HEAD)  chime: $P1M_CHIME  SAM 2 CPU model: $P1M_SAM2_CPU_MODEL"
    echo "- host: $(nproc) CPU, $(free -g 2>/dev/null | awk '/Mem:/{print $2" GB RAM"}'), $(. /etc/os-release && echo "$PRETTY_NAME")"
    echo "- result: $result"
    echo
    echo '| stage | seconds | status |'
    echo '|---|---|---|'
    tail -n +2 "$T" | awk -F'\t' '{print "| "$1" | "$2" | "$3" |"}'
    if [ -f "$OUT/render.json" ]; then python3 scripts/render_summary.py "$OUT/render.json"; fi
  } > "$OUT/report.md"
  cat "$OUT/report.md"
}
trap write_report EXIT

if [ ! -x .venv/bin/p1m ]; then stage setup bash scripts/setup_cloud.sh || exit 1; fi
# shellcheck disable=SC1091
source .venv/bin/activate
p1m doctor > "$OUT/doctor.txt" 2>&1
stage tests python -m pytest -q -m "not slow" -p no:cacheprovider
stage import p1m bundle import fixtures/hormozi-dialed --force || exit 1
P=projects/hormozi-dialed
stage plan python "$P/make_plan.py" v2 || exit 1
stage revert p1m timeline revert hormozi-dialed 3 || exit 1
stage batch p1m timeline batch hormozi-dialed "$P/plan_premium_v2.json" -m "cloud acceptance V2 (chime=$P1M_CHIME)" || exit 1
VER=$(ls "$P/timelines" | sort | tail -1 | sed 's/^v0*//; s/\.json$//')
stage render p1m render hormozi-dialed --final -v "$VER"
MP4="$P/exports/hormozi-dialed_v$(printf %04d "$VER")_final.mp4"
if [ -f "$MP4" ]; then
  cp "${MP4%.mp4}.render.json" "$OUT/render.json"
  ffmpeg -hide_banner -loglevel error -y -i "$MP4" -vf scale=540:-2 -c:v libx264 -crf 26 -preset veryfast \
    -c:a aac -b:a 128k -movflags +faststart "$OUT/preview_540p.mp4"
  for s in 1.6 12 21.2 29.5; do
    ffmpeg -hide_banner -loglevel error -y -ss "$s" -i "$MP4" -frames:v 1 -vf scale=540:-2 "$OUT/frame_${s}s.jpg"
  done
fi
exit $FAILED
