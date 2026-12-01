"""Run tests_freecad/test_*.py inside FreeCAD (whose Python has no pytest):

    <freecad>/bin/FreeCADCmd tests_freecad/run.py      # exit status 0 = all passed

Each ``test_*`` function gets a fresh document; failures print their traceback.
"""

import importlib.util
import os
import sys
import traceback
from pathlib import Path

import FreeCAD as App

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
failed = passed = 0
for path in sorted(here.glob("test_*.py")):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in sorted(n for n in dir(module) if n.startswith("test_")):
        doc = App.newDocument("graphkit_test")
        try:
            getattr(module, name)(App, doc)
            passed += 1
            print(f"PASS {path.stem}.{name}")
        except Exception:  # noqa: BLE001 - report and go on
            failed += 1
            print(f"FAIL {path.stem}.{name}")
            traceback.print_exc()
        finally:
            App.closeDocument(doc.Name)
print(f"{passed} passed, {failed} failed")
sys.stdout.flush()
os._exit(1 if failed else 0)
