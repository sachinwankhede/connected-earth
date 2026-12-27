import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib'))
import outline_check

SQUARE = [[0, 0, 0.1, 0, 0.1, 0.1, 0, 0.1, 0, 0]]
assert not outline_check.too_far(0.05, 0.05, SQUARE)   # inside
assert not outline_check.too_far(0.12, 0.05, SQUARE)   # about 2 km outside
assert outline_check.too_far(0.2, 0.05, SQUARE)        # about 11 km outside: the add step refuses it, as the validator would
assert not outline_check.too_far(0.2, 0.05, None)
print('ok')
