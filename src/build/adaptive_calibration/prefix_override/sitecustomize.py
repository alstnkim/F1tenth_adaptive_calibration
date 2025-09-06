import sys
if sys.prefix == '/usr':
    sys.real_prefix = sys.prefix
    sys.prefix = sys.exec_prefix = '/home/breath/f1tenth_ws/src/install/adaptive_calibration'
