#!/bin/sh
# Argus container entrypoint. Run "argus help" for the commands.
set -e
cd /argus

PORT="${ARGUS_PORT:-8000}"
PACK="${CH2_PACK:-/argus/data/uzspace_ch2_new_tashkent_pack}"
FRAMES_DIR=app/data/hires
FRAMES_INDEX=app/data/hires.json

say()  { printf '[argus] %s\n' "$*"; }
step() { printf '\n[argus] == %s ==\n' "$*"; "$@"; }
fail() { printf '[argus] ERROR: %s\n' "$*" >&2; exit 2; }

frame_count() { find "$FRAMES_DIR" -name '*.jpg' 2>/dev/null | wc -l | tr -d ' '; }

need_pack() {
  [ -f "$PACK/02_sentinel2/s2_20230817_10m_6band.tif" ] || fail "the challenge data pack is not mounted.
        Unpack uzspace_ch2_new_tashkent_pack.zip to ./data/uzspace_ch2_new_tashkent_pack/ next to docker-compose.yml."
}

need_cube() {
  [ -f work/ndvi.npy ] && [ -f work/features.npz ] || fail "the time series is not built yet (work/ndvi.npy, work/features.npz).
        Run the full pipeline once:  docker compose run --rm argus pipeline"
}

usage() {
  cat <<'EOF'
Argus: construction change review queue for the New Tashkent pilot area.

  serve                 dashboard on port 8000 (default command)
  frames [N] [--force]  download the sharp imagery once: frames of the top N sites (3D dossier) and the basemap of the whole area
  pipeline              full run from the data pack: time series, cube, features, detection, evidence, dashboard data
  detect                detection and dashboard data only (about a minute; needs the cube from "pipeline")
  inspect LAT LON       rule trace and figure for any point of the pilot area (needs the cube)
  benchmark             classical two-date baselines against the Argus steps on the 26 validation points
  help                  this text

Anything else is run as a command inside the container, e.g. "python src/explore_dev.py".

Mounted by docker-compose.yml:
  ./data        -> /argus/data         the challenge data pack (read-only; for pipeline, detect, inspect)
  ./work        -> /argus/work         intermediates and inspect figures
  ./outputs     -> /argus/outputs      review queue, GeoPackage, metrics, sample check
  ./app/data    -> /argus/app/data     dashboard data and sub-metre frames
  ./docs/audit  -> /argus/docs/audit   evidence sheets for the reference points
EOF
}

cmd="${1:-serve}"
[ $# -gt 0 ] && shift

case "$cmd" in
  serve)
    [ -f app/data/meta.json ] || fail "app/data/meta.json is missing: the dashboard data is not there."
    n=$(frame_count)
    if [ "$n" -gt 0 ]; then say "sub-metre frames: $n (3D dossier available)"
    else say "sub-metre frames: none yet. They arrive with:  docker compose run --rm frames"; fi
    if [ -f app/data/base.json ]; then say "sharp basemap: present (the map needs no internet)"
    else say "sharp basemap: not yet. Until the frames job finishes the map uses online tiles, or Sentinel-2 when offline"; fi
    say "dashboard: http://localhost:${ARGUS_PUBLIC_PORT:-$PORT}   (EN / RU / UZ)"
    touch /tmp/argus.serving
    exec python -m http.server "$PORT" --bind 0.0.0.0 --directory app
    ;;

  healthcheck)
    # Used by the image HEALTHCHECK. Only a container that serves the dashboard is probed.
    [ -f /tmp/argus.serving ] || exit 0
    exec python -c "import socket; socket.create_connection(('127.0.0.1', $PORT), 3).close()"   # a bare connection: nothing is written to the access log
    ;;

  frames)
    n_top=60; force=0
    for a in "$@"; do
      case "$a" in --force) force=1 ;; *[!0-9]*|'') fail "frames: unknown argument '$a'" ;; *) n_top="$a" ;; esac
    done
    # 1. the sharp basemap of the whole area: the larger gain, so it goes first. Finished dates are skipped.
    say "sharp basemap of the whole area on five dates (about 150 MB; minutes on a fast line, longer on a slow one)"
    if [ "$force" -eq 1 ]; then python src/basemap.py --force; else python src/basemap.py; fi
    [ -f app/data/base.json ] && say "basemap ready: reload the dashboard page, the map is sharp now." \
      || say "the basemap was not downloaded (no connection to the imagery archive?). The map keeps using Sentinel-2."
    # 2. sub-metre frames of the top sites, for the 3D dossier. A marker file is written when the download is complete.
    have=$(frame_count)
    if [ -f "$FRAMES_DIR/.complete" ] && [ "$have" -gt 0 ] && [ "$force" -eq 0 ]; then
      say "sub-metre frames already present ($have files)."
    else
      say "sub-metre frames for the top $n_top sites (3D dossier), about 150 MB"
      python src/site_assets.py "$n_top" --no-series
      have=$(frame_count)
      if [ "$have" -eq 0 ]; then
        rm -f "$FRAMES_INDEX"
        fail "no frames were downloaded. Check the internet connection and run 'docker compose run --rm frames' again.
        The dashboard works without them; the 3D dossier is missing."
      fi
      say "frames: $have."
    fi
    [ -f app/data/base.json ] || fail "the basemap is still missing. Run 'docker compose run --rm frames' again when the connection is back."
    say "done. Reload the dashboard page."
    ;;

  pipeline)
    need_pack
    step python src/fetch_series.py
    step python src/build_cube.py
    step python src/features.py
    step python src/detect.py
    step python src/audit_points.py
    step python src/site_assets.py 60
    step python src/export_app.py
    say "pipeline finished. Results: ./outputs, dashboard data: ./app/data"
    ;;

  detect)
    need_pack; need_cube
    step python src/detect.py
    step python src/site_assets.py 0
    step python src/export_app.py
    say "detection finished. Results: ./outputs, dashboard data: ./app/data"
    ;;

  benchmark)
    need_pack; need_cube
    python src/benchmark.py
    ;;

  inspect)
    [ $# -eq 2 ] || fail "usage: inspect LAT LON   (e.g. inspect 41.2907 69.4843)"
    need_pack; need_cube
    python src/inspect_point.py "$1" "$2"
    ;;

  help|-h|--help)
    usage
    ;;

  *)
    exec "$cmd" "$@"
    ;;
esac
