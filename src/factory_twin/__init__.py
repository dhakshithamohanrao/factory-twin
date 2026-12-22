"""A simulated factory, its digital twin and the planners that repair its schedule."""

import os

# NumPy reserves memory for one thread per core when it loads, up to 1 GB on large computers.
# Nothing here needs that. This has to run before NumPy is imported.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
