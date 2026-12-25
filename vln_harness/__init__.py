"""Navigation adapters for R2R-CE and RxR-CE."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmarks"))

if os.environ.get("TOPOJEV_PROJECT_ROOT"):
    sys.path.append(os.environ["TOPOJEV_PROJECT_ROOT"])
