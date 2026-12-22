"""Double-click to start the TSMod Save Editor (needs Python 3.11 or newer with Tk)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saveeditor.app import main
main()
