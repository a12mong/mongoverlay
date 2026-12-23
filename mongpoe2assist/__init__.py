"""mongpoe2assist: helper for Path of Exile 2 that only looks at the screen."""
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')      # more of them are no faster here and take time from the game; to be set before numpy is loaded

__version__ = '0.3.0'
