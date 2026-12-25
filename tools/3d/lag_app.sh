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
OVELSER=${@:-goblet_squat db_shoulder_press db_curl rdl_db db_lunge db_lateral_raise bb_bench db_bench bb_row db_row bb_deadlift bb_squat kb_swing bulgarian db_bulgarian hip_thrust_db kb_press kb_deadlift db_front_squat db_rear_fly pushup air_squat reverse_lunge glute_bridge plank side_plank pullup dips_chair pushup_incline pushup_decline pushup_diamond pushup_archer pushup_band db_floor_press db_floor_press_1arm pike_pushup band_press band_lateral_raise db_triceps_ext band_triceps_pushdown chinup pullup_band_assist negative_pullup dead_hang db_row_bent kb_row band_row band_pulldown band_face_pull trx_row table_row band_curl superman jump_squat box_jump pistol_box band_squat wall_sit step_up walking_lunge lateral_lunge glute_bridge_1leg rdl_1leg_db band_pullthrough good_morning_band hamstring_slide calf_raise calf_raise_db dead_bug bird_dog hollow_hold leg_raise hanging_knee_raise hanging_leg_raise pallof_press russian_twist_db suitcase_carry ab_wheel_alt jump_rope burpee mountain_climber high_knees thruster_db jumping_jack hip_hinge leg_swing arm_circles band_pull_apart scap_squeeze cat_cow}
for E in $OVELSER; do
  mkdir -p "$TMP/$E"
  "$B" "$HER/rigg3d.py" "$E" "$TMP/$E" $N 720 > "$TMP/$E.log" 2>&1 || { tail -20 "$TMP/$E.log"; exit 1; }
  "$B" "$HER/pakk.py" "$TMP/$E" "$HER/../../app/src/main/assets/figur3d/$E"
  echo "ferdig $E"
done
