#!/usr/bin/env bash
# Make this checkout a FreeCAD addon for development, the way the Addon Manager would install it:
#   - NodeGraphQt 0.6.44 and Qt.py 2.0.7 (pinned, no deps: FreeCAD brings PySide6 and QtPy)
#     into FreeCAD's AdditionalPythonPackages/py<ver>, which FreeCAD puts on sys.path;
#   - qt_graphkit and graphkit_core there as symlinks to the ../qt-graphkit and ../graphkit-core
#     checkouts (edits take effect; qt-graphkit's model and sources live in graphkit-core, D20);
#   - this repo linked into FreeCAD's Mod dir as qt-graphkit-freecad.
# Usage: scripts/dev-install.sh [--uninstall]
#   FREECAD_USER_DIR  default ~/.local/share/FreeCAD/v1-1
#   FREECAD_PYTHON    default 3.13 (FreeCAD's Python version)
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
user_dir="${FREECAD_USER_DIR:-$HOME/.local/share/FreeCAD/v1-1}"
pyver="${FREECAD_PYTHON:-3.13}"
packages="$user_dir/AdditionalPythonPackages/py${pyver/./}"
mod_link="$user_dir/Mod/qt-graphkit-freecad"
graphkit="$(cd "$here/../qt-graphkit/src/qt_graphkit" && pwd)"
core="$(cd "$here/../graphkit-core/src/graphkit_core" && pwd)"

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -f "$mod_link" "$packages/qt_graphkit" "$packages/graphkit_core"
  rm -rf "$packages"/NodeGraphQt "$packages"/nodegraphqt-*.dist-info \
         "$packages"/Qt.py "$packages"/Qt-stubs "$packages"/Qt_convert_enum.py \
         "$packages"/qt_py-*.dist-info
  echo "removed the addon link, qt_graphkit and graphkit_core links, NodeGraphQt and Qt.py from $packages"
  exit 0
fi

mkdir -p "$packages" "$user_dir/Mod"
uv pip install --quiet --python "$pyver" --target "$packages" --no-deps \
  "NodeGraphQt==0.6.44" "Qt.py==2.0.7"
ln -sfn "$graphkit" "$packages/qt_graphkit"
ln -sfn "$core" "$packages/graphkit_core"
ln -sfn "$here" "$mod_link"
echo "FreeCAD packages: $packages"
ls "$packages"
echo "addon: $mod_link -> $here"
