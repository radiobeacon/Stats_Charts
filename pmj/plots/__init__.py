"""Plot registry and built-in plots. Importing this package registers them."""
from .registry import (PLOTS, PlotContext, PlotResult, PlotSpec,
                       available_plots, get_plot, register)
from . import distribution  # noqa: F401  (side effect: fills PLOTS)
from . import extras  # noqa: F401  (Phase 1 optional plots; no scipy import)

__all__ = ["PLOTS", "PlotContext", "PlotResult", "PlotSpec", "register",
           "get_plot", "available_plots"]
