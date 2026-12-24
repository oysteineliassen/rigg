#!/bin/bash
# Rendrer 3D-animasjonene og pakker dem som bilder i appen (app/src/main/assets/figur3d/<øvelse>/NN.webp).
# Bruk: tools/3d/lag_app.sh [øvelse ...]   (uten argumenter: alle). Krever Blender-modulen (bpy) i B3D-venv.
# Ca. 12 minutter per øvelse på fire kjerner. På GitHub går alle samtidig: start byggjobben med "rendre".
# FORTSETT=1 hopper over bilder som er ferdige etter et avbrudd.
set -e
HER=$(cd "$(dirname "$0")" && pwd)
B=${B3D:-$HER/b3d}/bin/python
TMP=${TMPDIR:-/tmp}/rigg3d_app
N=49          # bilder fra start til ytterstilling (Figures3d.FRAMES i appen)
OVELSER=${@:-goblet_squat db_shoulder_press db_curl rdl_db db_lunge db_lateral_raise bb_bench db_bench bb_row db_row bb_deadlift bb_squat kb_swing bulgarian db_bulgarian hip_thrust_db kb_press kb_deadlift db_front_squat db_rear_fly pushup air_squat reverse_lunge glute_bridge plank side_plank pullup dips_chair}
for E in $OVELSER; do
  mkdir -p "$TMP/$E"
  "$B" "$HER/rigg3d.py" "$E" "$TMP/$E" $N 720 > "$TMP/$E.log" 2>&1 || { tail -20 "$TMP/$E.log"; exit 1; }
  "$B" "$HER/pakk.py" "$TMP/$E" "$HER/../../app/src/main/assets/figur3d/$E"
  echo "ferdig $E"
done
