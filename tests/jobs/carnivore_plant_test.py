#!/usr/bin/env python3
"""#1599: a link that has a dragonfly or a scorpion eating a plant is never built."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'jobs'))
import autogen
plant = {'g': 'Plants', 'latin': 'Artemisia filifolia'}
assert not autogen.plausible({'g': 'Insects', 'latin': 'Argia vivida', 'order': 'Odonata'}, plant)
assert autogen.plausible({'g': 'Insects', 'latin': 'Apis mellifera', 'order': 'Hymenoptera'}, plant)
print('ok')
