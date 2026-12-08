"""cradlecut: cradle-to-gate carbon of a machined part.

    from cradlecut import estimate
    r = estimate("examples/bracket_eaf_bar.yaml")
    print(r.kg_co2e, r.p5, r.p95)
"""

__version__ = "0.1.0"

from .estimate import BOUNDARY, estimate, load_part  # noqa: E402
from .model import Contribution, Range, Result  # noqa: E402
from .registry import MaterialFactor, Registry  # noqa: E402

__all__ = ["BOUNDARY", "Contribution", "MaterialFactor", "Range", "Registry", "Result",
           "estimate", "load_part", "__version__"]
