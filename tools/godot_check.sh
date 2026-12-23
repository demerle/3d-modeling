#!/usr/bin/env bash
# godot_check.sh A.glb [B.glb ...]: imports into the check project headless, prints IMPORT_ERRORS/WARNINGS and a CHECK json
# (tris, materials, textures; the texture count leaves out emission). Needs `godot` (4.x) on PATH.
G="$(cd "$(dirname "$0")" && pwd)/godot-check"
args=()
for f in "$@"; do n=$(basename "$f"); cp "$f" "$G/models/$n"; args+=("res://models/$n"); done
log=$(godot --headless --path "$G" --import 2>&1)
echo "IMPORT_ERRORS $(echo "$log" | grep -cE 'ERROR')  IMPORT_WARNINGS $(echo "$log" | grep -cE 'WARNING')"
echo "$log" | grep -E 'ERROR|WARNING' | sort | uniq -c | head -8
godot --headless --path "$G" -s check.gd -- "${args[@]}" 2>&1 | grep -E '^CHECK|ERROR' | head -5
