# Real JMP column-level reference extraction

Produces `jmp_reference.json`, the real-software half of the golden dataset
(`tests/golden/expected/*.json['jmp_reference']`).

Source software: **JMP Pro 16.1.0**, `C:/Program Files/SAS/JMPPRO/16/jmp.exe`,
driven headlessly as `jmp.exe <script.jsl>`.

## Pipeline

```
norm/<case>.csv      20 inputs, verified value-identical to
                     tests/golden/cases/<case>.csv before anything is written
  -> jsl/<case>.jsl  n, mean, sd, min, max, median, skew + 11 percentiles
     jsl/k_<case>.jsl  kurtosis (kept separate: it was added after the first pass)
       -> jmpout/<case>.txt, kurt/<case>.txt     key=value|... lines, '.' = n/a
         -> build_jmp_reference.py               -> jmp_reference.json
           -> tests/golden/generate_golden.py --force
```

One JMP process per case (`jsl/` is generated per case on purpose). A single
process handling several cases was tried and silently produced nothing: under
command-line batch execution, accumulated statements - and in particular
nested `If` - make the script stop without any warning.

## What headless JMP can and cannot do

Works: `Open(csv)`, `dt:col << Get Values` (returns a real Matrix), the pure
JSL math functions (`Mean`, `Std Dev`, `Min`, `Max`, `Quantile`), and
`Save Text File`.

Does **not** work - hangs forever with no alert and no output: anything that
reads the *report* object model. `dist << Report` then `N Items`,
`XPath("//NumberColBox")`, `Get Results Table(Data Table)`, and the platform
`Save Summary` / `Save Quantiles` / `Save Journal` messages all block, because
command-line mode never renders a report and the object model resolves through
the render pipeline. `Visible()`, `Invisible`, `Wait(2)` and
`Batch Interactive(1)` do not change this, and UIA cannot find a dismissable
button on the resulting `JMP Alert`.

Consequence: the values here are **recomputed by JSL from JMP's own formulas**,
not copied out of a report window. That is still an external authority for the
formula and the convention, and it is why platform-level numbers (N Items,
-2LogLikelihood, AIC/AICc/BIC, fitted distribution parameters, Ppk, the
capability histogram) remain `null` in the golden files.

Three traps found the hard way:

- `Names Default To Here( 1 )` must be the **first statement** in the script -
  otherwise JMP raises an alert at startup and not even the first log line is
  written.
- A column message such as `c << Get Mean` returns a lazy `Scriptable[]`, and
  `Char()` renders it literally. Always go through `Get Values` to get a Matrix.
- `Skewness()` / `Kurtosis()` are column messages, not matrix functions;
  calling them on a Matrix hangs. The scripts compute the biased moment ratios
  and apply the sample corrections explicitly.

`watchdog.py` is the fallback for modal dialogs that block the batch run:

```
python tests/jmp_ref/watchdog.py <script.jsl> [timeout_s] [done_file]
```

It starts JMP as a child process and polls the desktop every 0.5 s with UIA,
reading and dismissing any `JMP Alert`, exiting early once `done_file` appears.
It must stay single-threaded - `uiautomation` needs `CoInitialize` per thread.

## Re-running

```
python tests/jmp_ref/build_jmp_reference.py     # merge -> jmp_reference.json
python tests/golden/generate_golden.py --force   # embed into expected/*.json
python tests/golden/verify_golden.py            # cross-check against real JMP
```

Regenerating the JSL requires the per-case templates that were used; see
`jsl/normal_n156.jsl` and `jsl/k_normal_n156.jsl` as the canonical shapes.

## Result

380 column-level fields (20 cases x 19) compared against licensed JMP:
**376 agree**. The four exceptions are all pre-existing `KNOWN_BOUNDARY`
items - `normal_tiny_n3` skew/kurt (n<5 convention, decided 2026-11-27) and
`near_constant` skew/kurt (variance ~1e-12, so the moments are dominated by
summation order; the relative gap is ~6e-8). Mean, sd, min, max, median and
all 220 percentile values agree exactly.
