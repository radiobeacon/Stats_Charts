"""Plot registry and built-in plots. Importing this package registers them."""
from .registry import (PLOTS, PlotContext, PlotResult, PlotSpec,
                       available_plots, get_plot, register)
from . import distribution  # noqa: F401  (side effect: fills PLOTS)

__all__ = ["PLOTS", "PlotContext", "PlotResult", "PlotSpec", "register",
           "get_plot", "available_plots"]
