"""GeoStoch-X: Geo-X siting data coupled to the StochasticModel export-hub optimisation."""
import os  # access to environment variables

# MKL's Intel-OpenMP threading layer fails to load in the conda environments
# used here (Windows fatal exception 0xc06d007f on any LAPACK call, e.g.
# numpy.linalg.inv, which matplotlib uses to draw). The sequential layer works
# and numpy's linear algebra here is tiny. Must be set before numpy is imported.
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")  # set it only if it is not already set

__version__ = "1.0.0"  # package version number
