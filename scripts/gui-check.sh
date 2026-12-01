#!/usr/bin/env bash
# Run tests_freecad/gui_check.py in FreeCAD's GUI, offscreen, with a throwaway FreeCAD profile
# (your own settings, recovery files and addons are not touched or used).
#   FREECAD_BIN   default ~/src/FreeCAD/build/release/bin/FreeCAD
#   GK_OUT        where results and the screenshot go (default: a new temp dir)
# Needs scripts/dev-install.sh first (for the packages). Exit status 0 = all checks passed.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
freecad="${FREECAD_BIN:-$HOME/src/FreeCAD/build/release/bin/FreeCAD}"
packages="${FREECAD_USER_DIR:-$HOME/.local/share/FreeCAD/v1-1}/AdditionalPythonPackages/py313"
profile="$(mktemp -d)"
out="${GK_OUT:-$(mktemp -d)}"
trap 'rm -rf "$profile"' EXIT
mkdir -p "$profile/Mod/gk_check" "$profile/AdditionalPythonPackages" "$out"
ln -s "$here" "$profile/Mod/qt-graphkit-freecad"
ln -s "$packages" "$profile/AdditionalPythonPackages/py313"
# InitGui.py runs with separate globals and locals: keep the code in a real module.
cat > "$profile/Mod/gk_check/gk_check_start.py" <<PY
import sys
from PySide6 import QtCore
sys.path.insert(0, "$here/tests_freecad")
def _go():
    import gui_check
    gui_check.main()
QtCore.QTimer.singleShot(4000, _go)
PY
echo "import gk_check_start" > "$profile/Mod/gk_check/InitGui.py"
rm -f "$out/gui-check.txt"
FREECAD_USER_HOME="$profile" GK_OUT="$out" QT_QPA_PLATFORM=offscreen \
  timeout 180 "$freecad" --log-file "$out/freecad.log" >/dev/null 2>&1 || true
if [[ ! -f "$out/gui-check.txt" ]]; then
  echo "no results: see $out/freecad.log"; exit 2
fi
cat "$out/gui-check.txt"
echo "screenshot: $out/freecad-dock.png"
if grep -q '^Err' "$out/freecad.log"; then echo "FreeCAD reported errors:"; grep '^Err' "$out/freecad.log" | head; fi
! grep -q '^FAIL' "$out/gui-check.txt"
