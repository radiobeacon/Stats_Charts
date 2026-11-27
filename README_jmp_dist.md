# 分布报表生成器（Histogram + Normal Quantile Plot）

读取焊点量测 CSV，用 `Ball_Value` 生成 JMP `Distribution` 风格的
**直方图 + Normal Quantile Plot** 报表图，输出固定尺寸 PNG。

交付物就是 **`dist/分布报表生成器.exe` 这一个文件**（约 40 MB）。
把它单独拷到别的电脑即可运行，不需要带上本目录下的任何其他文件。

---

## 一、直接用 exe（推荐）

双击 `dist/分布报表生成器.exe`

三种载入数据的方式：

1. **选择文件** —— 弹出文件对话框，按住 `Ctrl` / `Shift` 可多选
2. **选择目录** —— 自动递归收集该目录及子目录下全部 CSV
3. **拖放** —— 把 CSV 文件或文件夹直接拖到 exe 图标上（可同时拖多个）

载入后左侧会列出文件名，点某个文件名即切换预览。右侧实时显示图表。

设置好 LSL / USL 后点 **生成全部图片**，图片输出到 `dist_out` 目录，
批量时同目录还会生成 `summary.csv` 汇总表。

> 首次启动实测约 22 秒（单文件 exe 需把运行时解压到临时目录，
> 还会生成 matplotlib 字体缓存）。若改用含 scipy 的试验版 exe 约 27 秒，
> 体积 75.5 MB，代价与构建方式见第七节。

界面里的 LSL / USL / 尺寸 / 复选框设置会记住，下次打开保持上次状态
（保存在 exe 同目录的 `jmp_dist_config.json`；若目录只读则自动跳过，不影响使用）。

---

## 二、目标电脑要求（零环境）

| 项目 | 要求 |
|---|---|
| 操作系统 | **Windows 10 / 11 64 位**，或 Windows Server 2016 及以上 |
| Python | **不需要**，运行时已内嵌 |
| VC++ 运行库 | **不需要**，`VCRUNTIME140` / `MSVCP140` / `UCRT` 已内嵌 |
| .NET / Java / 其他 | 不需要 |
| 联网 | 不需要，全程离线 |
| 安装 / 管理员权限 | 不需要，双击即用；建议放在可写目录 |
| 磁盘 | 约 40 MB（exe）+ 临时解压空间约 150 MB |

**不支持**：Windows 7 / 8.1、32 位 Windows（内嵌的 Python 3.14 运行时已放弃这些系统）。

exe 内已打包：Python 3.14 运行时、numpy、matplotlib、Pillow、Tcl/Tk、
VC++ 与 UCRT 运行库、matplotlib 的完整 `mpl-data`（含 40 个字体文件）。
中文使用系统自带「微软雅黑」，Windows 10/11 均自带，无需另装字体。

程序只会在两处写文件：exe 同目录的 `jmp_dist_config.json`（设置）与
`jmp_dist_error.log`（仅异常时），以及你指定的输出目录里的 PNG / `summary.csv`。

> **安全软件提示**：PyInstaller 单文件程序属于自解压型 exe，个别杀毒软件
> 会误报。若 Windows Defender 拦截，选「仍要运行」或把该 exe 加入排除项即可。
> 本程序不联网、不写注册表、不访问系统目录。

---

## 三、命令行（适合脚本批处理）

```
分布报表生成器.exe -i X1_Y1.csv -o X1_Y1_dist.png --lsl 40 --usl 65

分布报表生成器.exe -i D:\data\units_csv -o D:\data\dist_out --batch --lsl 40 --usl 65
```

| 参数 | 说明 |
|---|---|
| `-i, --input` | CSV 文件，或包含 CSV 的目录（递归） |
| `-o, --output` | 输出图片路径；批量时为输出目录 |
| `-c, --column` | 数值列名，默认自动识别 `Ball_Value` |
| `--lsl / --usl` | 下/上规格限，给了才算 Cp / Cpk |
| `--bins` | 直方图分箱数，默认自动（Freedman-Diaconis，限制 6~24） |
| `--size` | `1/4K`(1920×1080，默认) / `4K`(3840×2160) / `1920x1080` 等 |
| `--batch` | 输入为目录时批量处理 |
| `--title` | 自定义图表标题 |
| `--extras` | 可选报表项，逗号分隔：`boxplot,cdf,ad_p,ppk,all`（默认全部关闭，详见第四节末） |

退出码：`0` 成功，`2` 输入路径不存在或没有找到 CSV。
命令行模式下出错只返回退出码，不弹窗，不会卡住批处理脚本。

---

## 四、图里有什么

- **直方图** — 叠加正态曲线、Mean / Median 竖线、LSL / USL 规格线
- **Normal Quantile Plot** — 散点 + 最小二乘拟合线，附拟合方程与 R²，
  规格限以水平线标出（尾部偏离一眼可见）
- **Quantiles** — minimum / 0.5% / 2.5% / 10% / 25% / 50% / 75% / 90% /
  97.5% / 99.5% / maximum
- **Summary Statistics** — N、Mean、Std Dev、Std Err、95% CI、Variance、
  CV%、Skewness、Kurtosis、Min/Max，以及 Cp / Cpk
- **Assessment** — 5 行细分判定：`Cpk Rating`、`Normality (R²)`、
  `Skewness`、`Kurtosis`、`QQ Tail`（规则见第六节）

> **图片内所有文字均为英文**（标题、坐标轴、图例、分位数表、统计表、
> 判定结论、页脚），便于直接放进英文报告或 PPT。GUI 操作界面仍为中文。
> 注意：`--title` 自定义标题会原样输出，若填中文则图中会出现中文；
> 同理，`UNIT` 来自 CSV 里的 `UNIT #` 列，一般也是英文编号。

批量输出的 `summary.csv`（UTF-8 BOM，Excel 直接打开）含每个 UNIT 的全部
统计量与 Cpk，排序一下就能找出最差的单元。

### 可选报表项（Phase 1 切片，默认关闭）

`--extras` 按需开启 4 项，**默认全部关闭**，所以现有报表与 PNG 逐字节不变：

| 开关 | 新增内容 |
|---|---|
| `boxplot` | 离群值箱线图（Tukey 1.5×IQR，标题标出离群点数量） |
| `cdf` | 经验 CDF 阶梯线 + 正态拟合 CDF + 规格线 |
| `ad_p` | `Extended Statistics` 两行：Anderson-Darling A² 与 AD p 值 |
| `ppk` | `Extended Statistics` 两行：Pp / Ppk（整体 σ 口径） |

```
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65 --extras all
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65 --extras boxplot,ppk
```

- **需要 scipy**：这几项通过 `pmj/stats/inference.py` 懒加载，源码环境需装
  `requirements-dev.txt`。当前交付的 `dist/分布报表生成器.exe`（40 MB，不含
  scipy）是改版前构建的，**没有该参数**；等正式切到含 scipy 的构建后开放。
- **AD p 值口径**：scipy 表插值 p 值（上限 0.15），**不等于** JMP/Minitab 的
  Stephens 解析 p 值；以 A² 统计量为权威，详见 `tests/golden/manifest.json`。
- **Pp/Ppk 口径**：整体 σ，与报表现有 Cp/Cpk 的 σ 定义不同，不要直接比较数值。
- 开启后左列从 2 行变为 3~4 行，右侧表格追加 `Extended Statistics` 区块；
  默认关闭时 `python tests/verify_png_baseline.py` 的 26 张 PNG sha256 全部一致。
  开启效果见示例图 `out/normal_n156_extras.png`。

---

## 五、输入格式

必需的只有数值列 `Ball_Value`，其余列忽略：

```
X,Y,UNIT #,Ball ID,Ball_Value
1,1,X1_Y1,A1,50.19
1,1,X1_Y1,A2,56.15
```

自动兼容：BOM、UTF-8 / GB18030 编码、逗号 / 分号 / Tab 分隔、空行、
空值、数字带空格、无表头文件。列名大小写不敏感。

---

## 六、Assessment 判定规则（图上为英文）

Assessment 区块最多 5 行，从**四个独立角度**描述分布形态，而不只是给一句"偏离"。
不填 LSL/USL 时 `Cpk Rating` 不显示，其余 4 行照常输出。

**Cpk Rating**（能力）

| 条件 | 图上显示 |
|---|---|
| Cpk < 1.0 | `Poor (<1.0)` |
| 1.0 ≤ Cpk < 1.33 | `Marginal (1.0~1.33)` |
| 1.33 ≤ Cpk < 1.67 | `Good (1.33~1.67)` |
| Cpk ≥ 1.67 | `Excellent (>=1.67)` |

**Normality (R²)** —— QQ 拟合优度，细分为 5 档，值后附实际 R²

| R² | 图上显示 |
|---|---|
| ≥ 0.995 | `Very close to normal` |
| 0.99 ~ 0.995 | `Approximately normal` |
| 0.98 ~ 0.99 | `Slight deviation` |
| 0.95 ~ 0.98 | `Moderate deviation` |
| < 0.95 | `Significant deviation` |

例如 `Approximately normal (0.9947)`。

**Skewness** —— 偏斜方向与程度（取样校正后的 G1）

| \|skew\| | 图上显示 |
|---|---|
| < 0.5 | `Near symmetric` |
| 0.5 ~ 1.0 | `Moderately right-skewed` / `Moderately left-skewed` |
| ≥ 1.0 | `Strongly right-skewed` / `Strongly left-skewed` |

**Kurtosis** —— 尾部厚薄（超额峰度 G2，正态 = 0）

| kurt | 图上显示 |
|---|---|
| > 0.5 | `Heavy tails` |
| −0.5 ~ 0.5 | `Normal tails` |
| < −0.5 | `Light tails` |

**QQ Tail** —— 哪一侧尾部偏离拟合线

取最极端 5% 点的平均残差，超过 ±0.2σ 判为偏离：
`Tails follow fit` / `Left tail below fit` / `Right tail above fit` /
`Both tails below fit` / `Both tails above fit` / `Tails deviate (S-shape)`。
用均值而非中位数，是因为少数异常球正是要捕捉的信号。

> 这样能区分两类「能力不足」：Cpk 低但形态正常（均值偏离规格中心），
> 与形态本身异常（偏斜、重尾、单侧拖尾）。例如 `X8_Y6` 的 Cpk=0.584，
> 却是 `Near symmetric / Normal tails`，说明问题在均值偏移而非分布形状。

---

## 七、从源码运行（开发用）

```
python jmp_dist.py                     # 打开界面
python jmp_dist.py -i X1_Y1.csv        # 带文件直接打开界面
```

**运行时**依赖：`numpy`、`matplotlib`、`tkinter`（Python 自带）、`Pillow`
（见 `requirements.txt`）。交付的 exe **仍不打包 scipy / pandas** ——
t 分布分位数与 CDF 在 `pmj/stats/distributions.py` 内实现，与
`scipy.stats.t` 的偏差 < 1e-10（黄金对照集实测）。

**开发 / 验证**依赖：`scipy>=1.17`、`pytest`（见 `requirements-dev.txt`）。
`jmp_dist.spec` 提供 `PMJ_WITH_SCIPY=1` 开关，可打包含 scipy 的试验版 exe。
Phase 1 新增统计量通过 `pmj/stats/inference.py` 这个**可选运行时门面**调用
scipy：它用 `importlib` 按名字懒加载 `pmj.stats.scipy_ref`，因此默认构建的
import 链完全不碰 scipy；在没有 scipy 的环境里调用会抛出带安装指引的
`RuntimeError`，而不是深层 `ImportError`。现有直方图 / QQ / 表格三项功能
仍全部由零依赖核心计算，输出不变。

### 包结构（Phase 0 重构后）

`jmp_dist.py` 现在是**兼容入口**：把原单文件脚本导出的所有名字
re-export 一遍，因此旧的 `import jmp_dist`、命令行参数、GUI 行为、
输出图片都不变。实现已拆到 `pmj/` 包：

| 模块 | 职责 |
|---|---|
| `pmj/core/config.py` | 尺寸预设、BASE_DPI、配置持久化、错误日志路径 |
| `pmj/core/theme.py` | 调色板、字体、**图上所有固定英文文案** `LABELS` |
| `pmj/data/table.py` | `DataTable`（多列、列角色、`X/Y` 坐标、规格限属性）、`Dataset` 兼容视图 |
| `pmj/data/reader.py` | CSV 容错读取、`load_table` / `load_dataset`、`find_csvs` |
| `pmj/stats/` | t 分布、描述统计、分位数、Assessment 判定 |
| `pmj/stats/scipy_ref.py` | scipy 权威参考实现（开发 / 验证 + Phase 1 后端；仅 `PMJ_WITH_SCIPY=1` 时打进 exe） |
| `pmj/stats/inference.py` | **Phase 1 可选后端门面**：scipy 可用性检测、AD/Shapiro、Fit All+AICc、Pp/Ppk/Cpm/DPMO、容差与预测区间、单样本 t / Grubbs、I-MR 控制限；不接入现有报表时不加载 scipy |
| `pmj/plots/registry.py` | 图型注册表 `PLOTS`、`@register`、`PlotContext` |
| `pmj/plots/distribution.py` | 现有 3 个图型：`histogram` / `normal_quantile` / `stats_panel` |
| `pmj/reports/layout.py` | `Report` / `Cell` / `GridSpecDef` / `render` 组合器 |
| `pmj/reports/rows.py` | 表格行内容生成（与排版分离） |
| `pmj/reports/distribution.py` | `DIST_REPORT` 定义 + `build_figure` 兼容包装 |
| `pmj/output.py` | PNG 导出、`summary.csv`、`process_one` |
| `pmj/gui.py` / `pmj/cli.py` | 中文 GUI、命令行入口 |

关键点：`DataTable` 会保留 CSV 里的 `X`、`Y`、`Ball ID`，并按有效数值行
对齐（`ds.table.coords["coord_x"]` 等），后续做 Strip/Wafer Map 不用再改数据层。
规格限可挂在 `table.spec` 上，命令行 / 界面的值优先覆盖它。

### 新增一个图型

图型通过注册表挂接，新增一个文件即可，不用改 `build_figure`：

```python
from pmj.plots.registry import register, PlotResult

@register("outlier_boxplot", needs=("y",), tags=("distribution", "jmp"))
def outlier_boxplot(ax, ctx) -> PlotResult:
    ax.boxplot(ctx.values, vert=True)
    return PlotResult("outlier_boxplot")
```

`ctx` 是 `PlotContext`，已预计算好 `values`、`stats`、`q`（正态分位）、
`sv`（排序值）、`pad`、坐标轴范围、规格线、`bins`、`title`、`table`，
图型之间不需要互相依赖或重复计算。报表布局是数据：

```python
DIST_REPORT = Report(id="jmp_distribution", grid=GridSpecDef(),
                     cells=[Cell("histogram", (0, 0)), ...],
                     decorations=(draw_header,), toggles={})
```

`Report.toggles` 预留给后续按开关插入箱线图 / CDF 等可选图型。

重新打包 exe（需要 `app.ico` 与 `file_version_info.txt` 同在本目录）：

```
python -m PyInstaller jmp_dist.spec --noconfirm
```

spec 用 `collect_submodules("pmj")` 显式收集全部子模块（排除开发专用的
`scipy_ref`），确保注册表里的图型模块被打进 frozen 包。默认 `excludes` 仍
包含 `scipy`，产物仍是
`dist/分布报表生成器.exe`（约 40 MB，单文件、窗口程序、带图标与版本信息）。

Phase 1 若要把 scipy 作为运行时依赖，用
`PMJ_WITH_SCIPY=1 python -m PyInstaller jmp_dist.spec --noconfirm` 构建试验版：
spec 会收集 scipy 子模块并把它从 excludes 移除。该开关默认关闭。

**2026-11-27 实测**（纯净环境：清空 PYTHON/CONDA/MPL/TCL 变量，PATH 仅
System32，新 USERPROFILE；单文件 CLI 出图计时）：

| 构建 | exe 体积 | 首次启动 | 出图 PNG sha256 |
|---|---:|---:|---|
| 默认（40 MB 交付版） | 40.0 MB | 21.8 s | `95a7985a…` |
| `PMJ_WITH_SCIPY=1` 试验版 | **75.5 MB** | **26.6 s** | `95a7985a…`（**完全一致**） |

增量 **+35.5 MB / +4.8 s**，明显低于早期预估的 90~120 MB / 20~40 s。
PYZ 中确认含 1960 个 scipy 模块条目；两版出图逐字节一致、无错误日志。
试验版目前功能与默认版相同（新统计量尚未接入 CLI/GUI），仅用于验证
打包可行性；正式交付仍是 `dist/分布报表生成器.exe`。

**回归基准**：`tests/baseline_summary.csv` 是重构前 316 个单元的全字段汇总。
改动统计或绘图代码后，跑一次全量批量并与它做全字段 diff。Phase 0 验收时，
重构后的 316 张 PNG 与重构前逐张 sha256 一致，该文件也逐字段一致。

### 黄金对照数据集（Phase 1 准备，2026-11-27）

| 文件 | 用途 |
|---|---|
| `tests/golden/generate_golden.py` | 固定种子生成 20 个 case（17 合成 + 3 真实快照）→ `cases/*.csv` / `expected/*.json` / `manifest.json` |
| `pmj/stats/scipy_ref.py` | 用 scipy 独立推导权威值：t 分布、正态分位、G1/G2、QQ、Shapiro/AD、5 分布 MLE+AICc、Pp/Ppk/DPMO/Cpm、I-MR 与 c4/d2 常数 |
| `tests/golden/verify_golden.py` | 现有实现 vs 黄金值逐字段 diff，**不需要 scipy**；支持 `--case` / `--strict`，输出 `verification_report.json` |
| `tests/test_golden.py` | 现有核心的 pytest 回归入口 |
| `tests/test_inference.py` | Phase 1 可选后端对 `reference_only` 目标值逐字段比对 + 区间/检验自洽测试（27 项） |

形态覆盖：正态基线 / N=8 / N=3、左右偏、重尾轻尾、双峰、离群、全同值、
近常量、低 Cpk 均值偏移、规格限在轴外、单侧与无规格限、
BOM+分号+空值+空行+无表头容错，以及 3 个真实单元快照
（`X1_Y1` / `X8_Y6` / `X10_Y1`）。

权威等级在 `manifest.json` 里分三层：`SCIPY_AUTHORITATIVE`（可独立复算）、
`CONVENTION_SNAPSHOT`（分位数插值 / FD 分箱，口径约定）、
`IMPLEMENTATION_SNAPSHOT`（Assessment 判定文本，防回归）。
**尚未跑 JMP / Minitab**：每个 expected 里 `jmp_reference` /
`minitab_reference` 为 `null`，在拿到真实软件输出前不能称为「与 JMP 对标」。
AD 的 p 值另有三套口径（临界值表 / 表插值 / 固定种子 Monte Carlo），
manifest 明确标注它们与 JMP/Minitab 的解析 p 值不同，以 A² 统计量为权威。

**口径决策（2026-11-27 已拍板，见 `manifest.json` 的 `decisions`）**：
n<5 的 G1/G2 **保持现有零依赖核心口径，不改统计核心、不改任何已验收输出**。
n≥5 用取样校正 G1/G2（与 scipy/JMP 一致）；n=4 skew 校正、kurt 用原始 g2；
n=3 两者都用原始 g1/g2；n≤2 为 NaN。理由：316 个真实单元 n=156 不受影响，
`baseline_summary.csv` 与 316 张 PNG 的 sha256 是已验收基线；且 n<5 的
偏度/峰度无统计意义，scipy 对 n≤4 的峰度直接返回 NaN。Phase 1 报表改造时
n<5 的这两行显示 `n/a (N<5)` —— 这是展示层规则。`verify_golden.py` 把该
差异标为 `KNOWN_BOUNDARY`（已接受的口径差异），`--strict` 仍可强制升级为失败。

当前结果：20 case / **5474 字段 → 19 PASS、1 已接受口径差异、0 FAIL**；
`--check` 20 case 逐字节可复现；`pytest tests/ -q` **54 passed**（21 现有核心
+ 27 Phase 1 后端 + 6 展示层开关）；316 个真实单元统计量与 `baseline_summary.csv` 逐字段
0 差异（输出未变）。`tests/test_inference.py` 另把 `reference_only` 的目标值
（AD/Shapiro、5 分布 MLE+AICc、Pp/Ppk/DPMO/Cpm、I-MR 常数、t 分布、QQ）
全部对上，证明 `pmj/stats/inference.py` 可作为 Phase 1 实现基准。

```
python tests/golden/generate_golden.py --check   # 复现性自检（需 scipy）
python tests/golden/verify_golden.py            # 回归门禁（不需 scipy）
python tests/verify_png_baseline.py             # 26 张 PNG 逐字节回归（不需 scipy）
python -m pytest tests/ -q                      # 全量回归（54 项）
```

---

## 八、性能

1/4K 单张约 0.6~0.7 秒（不含首次启动的解压时间）。批量模式复用同一个
Figure 对象，比逐张新建快约 3 倍；316 个单元的目录约 3.5 分钟。
界面有进度条，完成后可直接打开输出目录。

---

## 九、排错

若双击启动时异常退出，会自动在 exe 同目录写 `jmp_dist_error.log` 并弹窗提示。
把该日志发来即可定位问题。命令行模式下不弹窗，请看出错信息与退出码。
