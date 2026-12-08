# runhere.py - makes every script work however it is started (for example VS Code
# "Run Python File" from a window that has a different folder open).
# Importing it: 1) switches to this project's folder, 2) restarts the script with
# this project's own Python (.venv), where our libraries are installed.
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

_venv = os.path.join(HERE, ".venv")
_venv_python = os.path.join(_venv, "bin", "python")
if os.path.exists(_venv_python) and os.path.realpath(sys.prefix) != os.path.realpath(_venv):
    script = os.path.abspath(sys.argv[0])
    os.execv(_venv_python, [_venv_python, script] + sys.argv[1:])
