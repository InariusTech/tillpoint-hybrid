# The app reads settings from config.py, which is never committed.
# Tests use the example file so they run on a fresh clone.
import os
import shutil
import sys
import tempfile

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_tmp = tempfile.mkdtemp()
shutil.copy(os.path.join(_root, "config.example.py"), os.path.join(_tmp, "config.py"))
sys.path.insert(0, _tmp)
sys.path.insert(0, _root)
