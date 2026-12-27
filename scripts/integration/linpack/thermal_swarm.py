"""Compatibility entry point. The board service owns the curve."""
from thermal_ramp import controller
import sys
if __name__=="__main__":
    sys.exit(controller(int(sys.argv[1]),list(map(int,sys.argv[2:]))))
