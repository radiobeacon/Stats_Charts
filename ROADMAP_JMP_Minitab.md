# JMP / Minitab 统计图型复刻 — 差距分析与开发方案

> 版本 v1.2 · 2026-11-27
> 更新：Phase 0 验收 + D2 拍板 + 黄金对照数据集 + 含 scipy exe 实测 +
> n<5 口径决策 + Phase 1 统计层开工（§4 / §8.0 / §11）
> 基线：`jmp_dist.py`（单文件，~1430 行）+ `dist/分布报表生成器.exe`
> 目标：评估「实现所有 JMP / Minitab 统计图型与图表功能」的可行性，量化差距，给出可执行的分阶段方案

---

## 0. 结论先行

**不建议按字面「实现所有功能」立项。** 三个现实约束：

1. **规模**：JMP 18 约 60 个分析平台、图形库约 60 个命名图型；Minitab 约 15 个 Stat 大类、120+ 命令、25 个 Graph 菜单图型，另有各分析内嵌的残差图/控制图约 30 种。去重后约 **70~80 个可辨识图型 + 180+ 分析命令**。这是商业软件数千人年的积累，其中还含 JMP Pro / Minitab 授权算法（SEM、可靠性框图、自动化能力分析）。
2. **交互**：JMP 的核心价值不是「出一张图」，而是 Graph Builder 拖拽、笔刷联动、红色三角动态菜单、数据表与图形双向联动。当前 `matplotlib + Tk → 静态 PNG` 的技术栈做不到，硬做等于换技术栈重来。
3. **回报**：你的数据是 BGA 焊点量测（`X, Y, UNIT #, Ball ID, Ball_Value`，316 个单元）。量产分析日常 90% 的提问集中在 **分布形态 + 过程能力 + 空间位置 + 跨单元稳定性** 这四件事上，对应约 **20~25 个图型**。把这一块做深，比铺开做 80 个半成品有用得多。

**推荐路径**：以「Distribution 平台完整复刻 → 量产/SPC/多单元看板」为主干（Phase 0~2），Phase 3 按需求追加，Phase 4（DOE / 可靠性）明确列为「除非有对应试验数据，否则不做」。

**量化差距**（估算，口径见 §3）：

| 口径 | 现状 | 目标全集 | 覆盖率 |
|---|---|---|---|
| 可辨识图型 | 2 | ~75 | **~3%** |
| 分析平台 / 命令 | 1 | ~180 | **<1%** |
| Distribution 平台内部报表项 | 6 | ~18 | **~33%** |
| **按你当前量产场景加权** | — | — | **~30%** |

前两行看着很吓人，但第四行才是真实体感：现有工具已经能回答「这个单元分布正态吗、Cpk 多少」，缺的是「哪个球、哪个位置、哪个单元、跨批次稳不稳」。

---

## 1. 现状盘点

### 1.1 已实现（可复用资产）

| 层 | 内容 |
|---|---|
| 数据 | `read_csv_table` / `load_dataset`：BOM、UTF-8/GB18030、逗号/分号/Tab、空行空值、无表头、列名自动识别（`Ball_Value`） |
| 统计 | `Stats` dataclass：N、Mean、SD(ddof=1)、SE、Variance、95% CI、CV%、G1 偏度、G2 超额峰度、Min/Q1/Median/Q3/Max、Cp/Cpk、QQ 拟合 R²；`QUANTILE_PCTS` 11 个分位点（与 JMP 一致） |
| 分布 | `t_cdf` / `t_ppf` / `normal_scores`（Blom 位置），纯标准库实现，数值积分校验误差 <1e-8 |
| 图型 | ① Histogram（正态曲线、Mean/Median 竖线、LSL/USL 规格线、自适应 FD 分箱）② Normal Quantile Plot（OLS 拟合线、方程、R²、规格限水平线） |
| 报表 | Quantiles 表、Summary Statistics 表、Assessment 5 行细分判定（Cpk / Normality R² / Skewness / Kurtosis / QQ Tail） |
| 输出 | PNG，1/4K(1920×1080) / 4K；批量 `summary.csv`；Figure 复用，0.6~0.7 s/张 |
| 工程 | Tk GUI（多选文件、目录递归、拖放、预览、进度条）、CLI、配置持久化、PyInstaller 单文件 exe 40MB、零环境（内嵌 VC++/UCRT/Tcl/Tk/字体） |

这是很好的底座——**数据读取容错、报表排版、打包分发、批量性能这四块不用重做**。

### 1.2 架构约束（真正的瓶颈）

- **单文件 + 硬编码布局**：`build_figure()` 一个函数里写死 2×2 `GridSpec`，从数据到画图到排版全耦合。加第 3 个图型就要改函数签名、改布局、改图例逻辑；加到 10 个会失控。
- **单列单组数据模型**：`Dataset` 只有 `values: np.ndarray` + 文件名 + 列名。没有分组列、没有多数值列、没有时间序、没有 X/Y 空间信息（读了但丢掉了）、没有删失标记、没有规格限列属性。JMP 的「By 变量」「X/Y 角色」「Freq」「Weight」全部无法表达。
- **只认正态分布**：QQ 图固定用 Blom 正态分位，拟合只画正态曲线。Weibull / Lognormal / Gamma / Johnson 一律没有。
- **零统计依赖**（指运行时）：刻意避开 scipy/pandas。t 分布手写是合理的权宜之计，但要做 Anderson-Darling、Weibull MLE、控制图常数、回归/ANOVA、ARIMA，继续手写既不现实也不负责任（质量场景里算错比没做更糟）。2026-11-27 更新：scipy 已作为**开发 / 验证依赖**引入，运行时与 exe 仍零统计依赖。
- **静态输出**：只出 PNG，无交互、无笔刷、无图间联动、无矢量导出、无数据表回写。
- **单变量分析**：没有任何比较两个组/两个变量的能力。

### 1.3 技术债优先级

1. 数据模型（决定后面能做什么）— **最高**
2. 图型注册表与布局解耦（决定扩展速度）— **最高**
3. 依赖策略（决定统计正确性与体积）— **高**
4. 报表引擎泛化（现在 Assessment 区块是硬编码字符串列表）— 中

---

## 2. 竞品功能全景

### 2.1 JMP（依据 JMP 18 菜单卡 / 文档库 / 图形库）

| 菜单域 | 主要平台 | 代表图型 |
|---|---|---|
| **分析 > 分布** | Distribution | 直方图、**离群值箱线图**、正态分位数图、**分位数箱线图**、**茎叶图**、**CDF 图**；分位数/汇总统计；检验均值/标准差/**等价性**、置信区间、**预测区间**、**容差区间**、**能力分析**、**连续拟合（Normal/Lognormal/Weibull/Gamma… Fit All + AICc/BIC）**、离散拟合 |
| 分析 > 以 X 拟合 Y | Fit Y by X | 双变量散点、单因子箱线/均值图、t 检验、Logistic、马赛克图、配对图 |
| 分析 > 拟合模型 | Fit Model | 杠杆率图、LS Means 图、MANOVA、残差图；标准最小二乘/逐步/广义回归/混合模型/GLM |
| 预测建模 | Partition / Neural / Bootstrap Forest / Boosted Tree / KNN / Naive Bayes | 分割树、Actual-by-Predicted、模型比较 |
| 专业建模 | 拟合曲线、非线性、高斯过程、时间序列、函数数据分析器 | 曲面刻画器、时间序列图、非参数叠加 |
| 多元 / 聚类 | 多元、PCA、判别、PLS、MCA、因子、MDS、项目分析；层次/K 均值/正态混合/潜在类 | 散点图矩阵、树状图、自组织图、载荷图、典型图 |
| **质量和过程** | 控制图生成器、过程能力、MSA、变异性/计数量具图、Pareto、鱼骨图、管理规格限、OC 曲线 | XBar/R/S/I-MR/P/NP/C/U、CUSUM、EWMA、多元 T²、Goal Plot、目标图、均值图、Pareto、鱼骨 |
| 可靠性和生存 | 寿命分布、以 X 拟合寿命、累积损坏、退化、可靠性增长、生存、参数生存、比例风险 | 比较分布、非参数叠加、MCF、失效图、生存分位数、基线生存、可靠性方框图 |
| **实验设计 DOE** | 筛选/因子/响应曲面/混料/田口/最优设计、功效分析 | 效应图（正态/半正态/Pareto）、主效应/交互作用、残差、等值线/曲面/线框 |
| 图形 | Graph Builder、气泡图、3D 散点、三元图、Cell Plot、刻画器 | 点/平滑/密度椭圆/箱线/线/条/直方/等高线/地图/平行/马赛克/饼/树图/面积/热图 |
| 消费者研究 | Choice / MaxDiff / Uplift / MFA | 因子载荷图、预测刻画器、特征曲线 |

### 2.2 Minitab（依据官方 Features / Graph 菜单 / StatGuide）

| 菜单域 | 主要内容 |
|---|---|
| **图形 > 分布类** | 直方图、**点图**、**茎叶图**、**概率图（多分布 + 置信带）**、**经验 CDF**、**概率分布图**、箱线图 |
| 图形 > 关系类 | 散点图、**分箱散点**、矩阵图、气泡图、**边际图** |
| 图形 > 比较类 | **区间图**、**单值图**、线图、平行坐标图、条形图、饼图 |
| 图形 > 时间类 | 时间序列图、面积图、带连接线散点图 |
| 图形 > 三维类 | 等值线图、3D 散点、3D 曲面 |
| 图形 > 内置图 | **残差四合一**（hist / NPP / vs fits / vs order） |
| 基本统计 | 描述统计、1Z/1t/2t/配对 t、比例、Poisson 率、单/双方差、相关协方差、**正态性检验**、**异常值检验**、Poisson 拟合优度 |
| 回归 / ANOVA | 线性/非线性/Logistic/序数/名义、PLS、正交、Poisson、稳定性研究、最佳子集、逐步、Cox；GLM、混合模型、多重比较、等方差检验、响应预测与优化 |
| **质量工具** | 运行图、**Pareto**、因果图、**量具 R&R（交叉/嵌套/扩展）**、EMP、属性一致性、**过程能力 Sixpack**、正态/非正态/属性/批量能力、**非参数能力**、自动化能力分析、**公差区间**、**抽样验收与 OC 曲线**、**多变异图**、变异性控制图、Box-Cox / Johnson 变换、**个体分布标识** |
| **控制图** | XBar/R/S/XBar-R/XBar-S/I/MR/I-MR/I-MR-R/S、区域、Z-MR；P/NP/C/U/Laney P'/U'；MA/EWMA/CUSUM；T² 广义方差/MEWMA；稀有事件 G/T |
| 可靠性 / 生存 | 参数/非参数分布分析、拟合优度、确切/右删失/左删失/区间删失、加速寿命、寿命数据回归、检验计划、概率单位、Weibayes、保修分析；分布图/概率图/故障图/生存图 |
| 时间序列 | 趋势、分解、移动平均、指数平滑、Winters、ACF/PACF/CCF、ARIMA、Box-Cox、ADF |
| 多变量 / 非参数 / 功效 | PCA、因子、判别、聚类、对应分析、Cronbach α；8 种非参数检验；功效与样本量、功效曲线 |
| 其他 | Assistant 分析助手、模拟与分布、Python/R 集成、宏 |

### 2.3 两家重叠与差异（决定取舍）

- **重叠（必做）**：直方图、箱线图、概率/分位图、经验 CDF、点图、茎叶图、分位数/描述统计、能力分析、控制图、Pareto、残差图、散点/矩阵/箱线比较。
- **JMP 强项**：Graph Builder 交互、分布拟合 Fit All + AICc、多元/聚类/PLS、DOE、可靠性/生存、刻画器。
- **Minitab 强项**：Assistant 引导式分析、Capability Sixpack、量具 R&R/MSA、控制图判异准则齐全、公差区间、抽样验收 OC、非参数能力。
- **对本项目的含义**：**Distribution 平台 + 质量工具/SPC 是两家共同的最小交集，也正是你的场景**。Graph Builder、DOE、机器学习、可靠性属于长尾。

---

## 3. 差距矩阵

覆盖率定义：`✅ 已有` / `🟡 部分` / `⬜ 缺口`；难度按 1（直接画）~5（需新统计引擎）计。
**下表是 2026-11-27 规划时点快照**；截至 2026-11-30 Phase 1 完结，A/B/C 三个 P1 域的图表与报表项已全部接入（实现状态以 §11 为准）。

| # | 功能域 | 目标项数(估算) | 现状 | 覆盖 | 难度 | 优先级 | 主要新增依赖 |
|---|---|---:|---|---|---:|---|---|
| A | 单变量分布（Distribution 平台） | 18 | 🟡 6 项 | 33% | 2 | **P1** | scipy |
| B | 分布拟合 / 拟合优度检验 | 12 | 🟡 1 项 | 8% | 4 | **P1** | scipy |
| C | 区间估计 / 假设检验 | 16 | 🟡 1 项 | 6% | 3 | **P1** | scipy |
| D | 过程能力 | 14 | 🟡 Cp/Cpk | 15% | 4 | **P1** | scipy |
| E | SPC 控制图 | 20 | ⬜ | 0% | 3 | **P2** | scipy |
| F | 分组比较 / 变量关系图 | 18 | ⬜ | 0% | 2 | **P2** | pandas |
| G | 回归 / ANOVA / 残差诊断 | 20 | ⬜ | 0% | 4 | P3 | statsmodels |
| H | 多元 / 聚类 | 12 | ⬜ | 0% | 4 | P3 | scikit-learn |
| I | 时间序列 / 预测 | 10 | ⬜ | 0% | 5 | P3 | statsmodels |
| J | DOE / 可靠性 / 生存 | 25 | ⬜ | 0% | 5 | P4 / 不做 | statsmodels+ |
| K | 通用图形（Graph Builder 类） | 22 | 🟡 2 项 | 9% | 2 | P2~P3 | — |
| L | MSA / 质量工具 | 14 | ⬜ | 0% | 4 | P2（选） | scipy |
| M | 空间 / 晶圆图（半导体特有） | 6 | ⬜ | 0% | 2 | **P2** | numpy |
| N | 交互 / 联动 / 脚本 | — | ⬜ | 0% | 5 | 不做 | 换栈 |
| — | **合计** | **~207** | **8 项** | **~4%** | | | |

> 口径说明：「目标项数」按官方菜单中可独立调用的图型/报表项/命令计数，同一图型在两家重复只算一次；内嵌图（如残差四合一按 4 个子图计 1 项）合并计。这是量级估算，用于排优先级，不作为验收 KPI。

**最刺眼的三处缺口**：

1. **X/Y 坐标被丢掉了** — CSV 里明明有 `X, Y, Ball ID`，却只取了 `Ball_Value`。这是最容易补、收益最高的一项：出一张 Strip/Wafer Map 热图就能直接定位「哪个球偏小」，比看 316 张直方图高效得多。
2. **没有离群值箱线图和 CDF** — JMP Distribution 默认就出这两样，Minitab 也是；现在报表缺了最基础的形态对照。
3. **能力分析只有 Cp/Cpk** — 没有 Pp/Ppk（组内 vs 整体 σ）、没有 DPMO/Sigma 水平、没有非正态能力，也没有 Minitab 的 Sixpack 六联图。质量报告里这些是标配。

---

## 4. 四个必须先拍板的架构决策

### D1 — 源码单文件 vs 包结构

| 选项 | 优点 | 缺点 |
|---|---|---|
| A 坚持单文件 | 符合既有习惯，拷贝即用 | 30 图型后约 5000~7000 行，`build_figure` 无法维护 |
| **B 源码包 + 单文件 exe（推荐）** | 图型可插拔、可单测、多人协作；**交付物仍是单文件 exe** | 源码不再是「一个文件」 |
| C 单文件源码 + 构建期合并 | 两全 | 需维护合并脚本，调试栈行号失真 |

**推荐 B**。你历史上偏好单文件，但那个约束的真实诉求是「交付物好分发」——PyInstaller 已经满足了。内部拆成 `core/ data/ stats/ plots/ reports/ ui/`，每个图型一个文件，构建产物不变。若坚持源码也单文件，退到 C，但至少要做 D2 的注册表改造。

### D2 — 是否引入 scipy / pandas（影响体积与正确性）

| 方案 | 新增依赖 | exe 体积(估) | 首次启动 | 可覆盖到 |
|---|---|---:|---|---|
| A 保持零依赖 | 无 | 40 MB | 10~25 s | 仅 A/K/M 的画图部分；AD 检验、Weibull MLE、控制图常数全靠手写，正确性风险高 |
| **B 引入 scipy（推荐）** | scipy | 90~120 MB | 20~40 s | Phase 1~2 的 90%，含全部统计检验与分布拟合 |
| C scipy + pandas + statsmodels | 3 个 | 150~200 MB | 30~60 s | Phase 1~3 全量 |
| D onedir 分发（可与 B/C 并存） | 同上 | 目录 200 MB+ | 3~8 s | 启动快，但违背「单文件」 |

**推荐 B 起步，Phase 3 时升 C，同时提供 onedir 作为第二产物**。缓解手段：`excludes` 排除 pandas/PyQt/setuptools、UPX、按需 lazy import、`mpl-data` 字体裁剪。

> **2026-11-27 实测（纯净环境，单文件 CLI 出图计时）**：默认版 **40.0 MB /
> 21.8 s**；`PMJ_WITH_SCIPY=1` 试验版 **75.5 MB / 26.6 s**，增量仅
> **+35.5 MB / +4.8 s**，两版 PNG 的 sha256 逐字节一致、无错误日志。
> 上表 90~120 MB / 20~40 s 的估算偏保守，方案 B 的实际代价可接受。
> 当时默认构建的 PYZ 中 scipy 条目为 **0**、交付暂不含 scipy；该状态已在
> §11「默认开启 + 含 scipy 交付」一节被推翻，当前交付已内置 scipy。

> 立场很明确：**质量场景里，统计正确性 > 体积**。t 分布手写是特例，不应推广到 AD 统计量、Weibull 参数化和 Nelson 判异准则。
>
> **已拍板（2026-11-27）**：采用方案 B（引入 scipy），分三步落地 ——
> ① 黄金对照数据集（已完成）；② `pmj/stats/inference.py` 可选运行时门面 +
> 含 scipy exe 实测（已完成）；③ Phase 1 报表接入 AD / Weibull MLE /
> 容差区间时，正式切换到含 scipy 的交付版（已完成 2026-11-30，v1.3.0.0）。详见 §11。

### D3 — 静态 PNG vs 交互式

| 选项 | 结论 |
|---|---|
| **静态报告图（现状延伸，推荐）** | 保住「批量出图 + 塞进 PPT/报告」的定位，实现快、零环境、可复现 |
| 交互式（Plotly / ECharts + 本地服务） | 能实现笔刷、联动、悬停查值，但等于换栈重写，且不再是单文件 exe |

**建议**：静态为主；给「看板模式」加一个轻量 HTML 导出（内嵌图 + 表格 + 简单筛选）作为补充，不追求完整 Graph Builder。

### D4 — 数据模型

当前 `Dataset(values)` → 改为：

```
DataTable
 ├─ columns: {name: np.ndarray}          # 多数值列
 ├─ roles:   {y, x, group, by, time, freq, weight, label}
 ├─ coords:  {X, Y, UNIT, Ball ID}        # 保留空间信息（关键）
 ├─ spec:    {lsl, usl, target, column_property}   # 规格限可挂在列上，不再靠命令行
 └─ meta:    {source_file, encoding, dialect, n}
```

所有图型统一签名 `(ax, table, opts) -> PlotResult`，`opts` 携带 `role`、`spec`、`alpha`、`title`、`theme`、`lang`（图内文案固定英文）。

---

## 5. 图型注册表设计（核心改造）

```python
# plots/registry.py  —— 新增一个图型 = 新增一个文件，不动其他代码
PLOTS: dict[str, PlotSpec] = {}

def register(pid, *, needs=(), tags=(), layout="axes"):
    def deco(fn):
        PLOTS[pid] = PlotSpec(id=pid, fn=fn, needs=set(needs),
                              tags=set(tags), layout=layout)
        return fn
    return deco

# plots/distribution.py
@register("histogram", needs=("y",), tags=("distribution", "jmp", "minitab"))
def histogram(ax, t: DataTable, o: Opts) -> PlotResult:
    ...                       # 现有画法搬进来

@register("outlier_boxplot", needs=("y",), tags=("distribution", "jmp"))
def outlier_boxplot(ax, t, o) -> PlotResult: ...

# reports/distribution.py —— 报表 = 布局描述，不是画图代码
DIST_REPORT = Report(
    id="jmp_distribution",
    grid=(2, 2), width_ratios=(2.62, 1.0),
    cells=[
        Cell("histogram",       (0, 0)),
        Cell("normal_quantile", (1, 0)),
        Table("quantiles",      (0, 1)),
        Table("summary_stats",  (1, 1), extra=["assessment"]),
    ],
    # 可选图型按开关插入（等价 JMP 的红三角选项）
    toggles={"boxplot": "outlier_boxplot", "cdf": "empirical_cdf",
             "stemleaf": "stem_leaf_text", "fit_all": "fit_compare"},
)

render(DIST_REPORT, table, out_path, size=(1920, 1080))
```

配套：`Result` dataclass 统一承载「数值 + 表 + 判定」，让 CLI / GUI / summary.csv / HTML 看板共用同一份计算结果，避免现在「图里的判定」和「CSV 里的数值」两套逻辑。

---

## 6. 分阶段开发方案

> 工作量为量级估算（人日，含统计实现 + 图 + 单测 + 文档），AI 辅助下按约 1/3 折算；不含与 JMP/Minitab 逐项对标的验收时间。

### Phase 0 · 架构重构（3~5 人日）— **必做，先做**

- 拆包：`core / data / stats / plots / reports / ui`
- `DataTable` + 列角色 + 规格限属性；保留 X/Y 空间信息
- 图型注册表 + `Report` 组合器 + 统一主题（英文文案常量集中管理）
- 现有 CLI/GUI 语义 100% 兼容；`jmp_dist.py` 保留为兼容入口
- **验收**：现有全部 CLI 用例 rc=0；316 张批量结果与重构前逐张数值比对（`summary.csv` 全字段一致）；exe 仍为单文件、中文 GUI 与英文图不变

### Phase 1 · Distribution 平台完整复刻（8~12 人日）— **最高 ROI**

补齐 JMP Distribution 红三角 / Minitab 图形+基本统计：

| 类别 | 新增项 |
|---|---|
| 图型 | 离群值箱线图（Tukey 1.5 IQR）、分位数箱线图、茎叶图、经验 CDF（叠加拟合分布）、点图、概率图（多分布 + 置信带） |
| 拟合 | Normal / Lognormal / Weibull / Gamma / Exponential / Smallest Extreme Value；MLE 参数估计；Fit All + AICc/BIC 排序；拟合优度 |
| 检验 | Anderson-Darling（含小样本修正）、Shapiro-Wilk / Ryan-Joiner、单样本 t / z、卡方检验标准差、TOST 等价检验、Grubbs 异常值检验 |
| 区间 | 均值/标准差 CI（可选置信水平）、预测区间（单观测 / 下批均值）、容差区间（正态 + 非参数） |
| 能力 | Cp/Cpk/**Pp/Ppk/Cpm**、Sigma 质量水平、**DPMO（预期/实测）**、非正态能力（Box-Cox / Johnson / 百分位法）、规格限列属性 |
| 报表 | 分位数表可自定义分位点；Assessment 增加「正态性检验 p 值」「最优拟合分布」 |

- 依赖：scipy
- **验收**：黄金对照数据集（见 §8；已建，19 PASS / 1 已接受口径差异）全部通过；`tests/test_inference.py` 已把 `reference_only` 的 AD/Shapiro、Fit All+AICc、Pp/Ppk/DPMO/Cpm、I-MR 常数目标值逐字段对齐；同一 CSV 的关键统计量与 JMP/Minitab 在容差内一致（**JMP/Minitab 对标值待补**）

### Phase 2 · 量产 / SPC / 多单元看板（8~10 人日）— **最贴合现有数据**

| 类别 | 新增项 |
|---|---|
| **空间** | Strip/Wafer Map 热图（X×Y）、等值线图、按 `Ball ID` 标注异常球、单元 Cpk 地图 |
| **多单元** | 316 单元并排箱线图、均值区间图、Cpk 排序条形图、Top-N 异常汇总表 |
| 看板 | 一页式汇总（Mean/SD/Cpk 分布 + 规格超限清单 + 最差单元缩略图） |
| SPC | Run Chart、**I-MR**、XBar-R / XBar-S、P/NP/C/U、CUSUM、EWMA；8 条 Nelson/WECO 判异准则 |
| 能力 | **Capability Sixpack**（Minitab 六联图）、Goal Plot、多变异图 |
| 质量工具 | Pareto 图（按位置/失效模式）、Box-Cox 变换图 |
| 输出 | 看板模式：多页 PNG + 汇总 CSV + 轻量 HTML 索引 |

- 依赖：scipy；控制图常数自实现（d2/c4/A2/D3/D4）避免 statsmodels
- **验收**：用 `units_csv` 316 个文件跑通；能直接指出 `X8_Y6` 之外还有哪些单元异常、异常集中在哪个 X/Y 区域

### Phase 3 · 关系 / 回归 / 多元（10~15 人日）— 按需

散点图 / 分箱散点 / 矩阵图 / 边际图 / 气泡图 / 平行坐标；Fit Y by X（双变量拟合、单因子 ANOVA、t 检验、Logistic、马赛克图）；线性回归 + **残差四合一**；等方差检验、Tukey 多重比较、GLM；相关热图；PCA / 散点图矩阵 / 层次聚类树状图。
依赖升到 C（scipy + pandas + statsmodels，可选 scikit-learn）。

### Phase 4 · DOE / 可靠性 / 生存（15~25 人日）— **建议不做**

效应图（正态/半正态/Pareto）、主效应/交互作用、等值线/曲面、响应优化；寿命分布、Kaplan-Meier、比例风险、加速寿命、退化、检验计划。
**理由**：当前数据是单点量测，没有因子设计矩阵、没有失效时间/删失数据。没有数据源的功能做了也是空壳。等有可靠性试验数据再立项。

---

## 7. 针对现有数据的 Top 10 优先级

按「复用现有 CSV、不需要新增采集字段」+「量产日常提问频率」排序：

| 序 | 功能 | 为什么靠前 |
|---:|---|---|
| 1 | **Strip/Wafer Map 热图** | `X, Y` 已在 CSV 里，只是被丢掉了；一眼定位异常球位置 |
| 2 | 多单元箱线图 + Cpk 排序 | 316 个单元必须能横向比较，现在只能一张张翻 |
| 3 | 离群值箱线图 | JMP Distribution 默认就出，当前报表缺 |
| 4 | 经验 CDF（叠加拟合） | 比直方图更易看规格超限比例 |
| 5 | Anderson-Darling 正态性 p 值 | 现在只有 R² 启发式判定，不是检验 |
| 6 | 多分布拟合 + AICc 选优 | 焊点数据常有轻微偏态，只认正态会误判能力 |
| 7 | Pp/Ppk + DPMO + Sigma 水平 | 质量报告标配 |
| 8 | 非正态能力（Box-Cox / 百分位） | 与 6 配套，避免用错模型算 Cpk |
| 9 | Capability Sixpack | 一页交差，Minitab 用户最熟悉 |
| 10 | I-MR / XBar-R + Nelson 判异 | 有批次/时间数据后立刻可用 |

前 4 项合计约 5~8 人日，就能把「找异常」从翻 316 张图变成看 1 张看板。

---

## 8. 统计正确性保障（质量场景的红线）

### 8.0 已落地（2026-11-27）

`tests/golden/` 已生成 **20 个 case**（17 合成 + 3 真实快照）的黄金集：
`cases/*.csv`、`expected/*.json`、`manifest.json`。权威值由 **scipy 1.18.1**
通过 `pmj/stats/scipy_ref.py` 独立推导；`verify_golden.py` 不依赖 scipy，
`tests/test_golden.py` 提供 pytest 入口。当前 **5474 字段，19 PASS /
1 BOUNDARY / 0 FAIL**，`--check` 逐字节可复现，316 个真实单元与
`baseline_summary.csv` 逐字段 0 差异。

> **重要限定**：本机没有 JMP / Minitab 授权输出，因此每个 expected 里的
> `jmp_reference` / `minitab_reference` 为 `null`。该数据集目前是
> **scipy 权威对照 + 口径快照**，不是「与 JMP/Minitab 对标」。
> 分位数插值、FD 分箱、Assessment 判定文本标记为
> `CONVENTION_SNAPSHOT` / `IMPLEMENTATION_SNAPSHOT`；
> AD 的 p 值三套口径（临界值表 / 表插值 / 固定种子 Monte Carlo）均已在
> manifest 标注与 JMP/Minitab 解析 p 值不同，以 A² 统计量为权威。
>
> **↑ 该限定已于 2026-11-30 部分解除**：列级量（8 个描述统计 + 11 个报表
> 分位数）已用本机 **JMP Pro 16.1.0** 授权版逐 case 取数并填入
> `expected/*.json['jmp_reference']`，分位数口径随之切到 Type 6；
> `minitab_reference` 与平台级 JMP 值仍为 `null`。详见 §11 第五阶段。
> 同日上方的 **5474 字段 / 19 PASS / 1 BOUNDARY** 与
> 「316 单元 `baseline_summary.csv` 逐字段 0 差异」均被更新为
> **5854 字段 / 18 PASS / 2 BOUNDARY** 与「仅 Q1/Q3 变化的重生成基准」。

**已拍板的两项决策**（`manifest.json.decisions`，2026-11-27）：

1. **n<5 的 G1/G2 口径**：保持现有零依赖核心口径，不改统计核心、不改任何
   已验收输出。n≥5 用校正 G1/G2（与 scipy/JMP 一致）；n=4 skew 校正、
   kurt 用原始 g2；n=3 两者用原始 g1/g2；n≤2 为 NaN。Phase 1 报表上 n<5
   的这两行显示 `n/a (N<5)`。`verify_golden.py` 把该差异标为**已接受的**
   `KNOWN_BOUNDARY`，`--strict` 仍可升级为失败。
2. **scipy 运行时打包**：D2 方案 B 可行，实测 40.0 MB / 21.8 s →
   75.5 MB / 26.6 s，出图 PNG 逐字节一致；当时默认交付仍零 scipy（现已切换，见 §11）。

**Phase 1 统计层已开工**：`pmj/stats/inference.py` 作为可选运行时门面，把
`reference_only` 的目标值（AD/Shapiro、5 分布 MLE+AICc、Pp/Ppk/Cpm/DPMO、
I-MR 与 c4/d2 常数）全部对齐，并新增均值/标准差 CI、预测区间、正态容差
区间（初版 Howe 近似，2026-12-01 已换精确 Odeh-Owen 解，见 §11 第六阶段）、
非参数容差区间、单样本 t、迭代 Grubbs，以及能力报告里
组内 σ 与整体 σ 的分离。`tests/test_inference.py` 27 项通过；全量
`pytest tests/ -q` **58 passed**（当前值）。`import jmp_dist` 的 import 链
始终不加载 `inference` / `scipy_ref` / `scipy`（有 subprocess 断言守护），
scipy 只在 `render()` 阶段按需解析。

下面 §8 原计划中「用 JMP / Minitab 跑出基准结果」仍是**待办**。

**建黄金对照数据集**（原计划，部分已完成）：挑 10~15 个代表性 CSV（正态、左偏、重尾、双峰、含离群、全同值、小样本 N<10），用 JMP / Minitab 跑出基准结果，存成 `tests/golden/*.json`，字段含分位数、各统计量、AD/Shapiro p 值、Weibull 参数、Cp/Cpk/Pp/Ppk、控制限。

**易错项清单（逐项写单测）**：

- 分位数定义：**已闭环（2026-11-30）** — 实测 JMP 16 = Type 6（Weibull，
  绘图位置 k/(n+1)），0%/100% 取 min/max；numpy `percentile(method=
  "weibull")` 与之逐点吻合到 ~1e-14。原「JMP 用加权平均插值」的推测不准确。
- G1/G2 取样校正系数（现有实现已校正，保持）
- Anderson-Darling 小样本修正；p 值查表/近似公式
- Weibull 参数化：JMP 用 α(尺度)/β(形状)，scipy 用 `c, loc, scale`，转换别弄反
- σ 的三种估计：`c4` 无偏 / 组内（MR/d2）/ 整体（ddof=1）—— **Cpk 与 Ppk 的分水岭**
- 控制图常数 d2、c4、A2、D3、D4 与 Nelson 8 条准则的边界条件
- Box-Cox λ 搜索与 λ→0 的极限；Johnson 变换选族
- Tukey 须线 1.5×IQR、离群点/极端离群点 3×IQR
- 容差区间的「置信水平 × 覆盖比例」双参数，别和预测区间混

**回归测试**：每次改动跑 `pytest` + 316 张全量批量，输出 `summary.csv` 与基线做全字段 diff；PNG 做尺寸/模式/文件数校验，不要求像素级一致。

---

## 9. 明确不做的边界（以及替代方案）

| 不做 | 原因 | 替代 |
|---|---|---|
| JMP Pro 专属（SEM、可靠性框图、可修复系统仿真、Uplift、FDA） | 授权算法 + 与你场景无关 | 交给 JMP Pro |
| 机器学习全家桶（CART/随机森林/神经网络/梯度提升） | 有 scikit-learn，不该自研 | 导出 CSV 交给 Python 生态 |
| Graph Builder 拖拽、笔刷、图间联动、动态红三角 | 需换 Web 技术栈，等于重做 | 轻量 HTML 看板（静态图 + 筛选） |
| 3D 可旋转图、地图、树图、三元图、Cell Plot | 长尾，量产用不到 | 需要时单独补 |
| JSL 脚本、数据表公式、Excel/SAS/DB 连接 | 属于数据平台而非图型 | CSV 导入即可 |
| MSA 量具 R&R（完整版） | 需要专门的量具研究数据结构（操作员×零件×重复） | 若后续有 GRR 数据，单独立项 |
| 32 位 / Win7 支持 | 内嵌 Python 3.14 运行时硬限制 | 已在 README 声明 |

---

## 10. 里程碑与下一步

| 里程碑 | 交付 | 判定标准 |
|---|---|---|
| M0 | 架构重构 + 图型注册表 | 旧功能零回归，单文件 exe 不变 |
| M1 | Distribution 平台完整版 | 黄金对照集通过；图型从 2 → 14 |
| M2 | 量产看板 + SPC | 316 单元一键出看板；图型 → 26 |
| M3 | 关系/回归/多元（可选） | 图型 → 40 |
| M4 | DOE/可靠性 | **默认不启动** |

**已确认（2026-11-27）**：首期范围 **Phase 0 + 1 + 2**；D2 定为 **引入 scipy（方案 B）**。已完成：黄金对照数据集、含 scipy exe 实测（75.5 MB / 26.6 s，代价可接受）、n<5 的 G1/G2 口径决策、Phase 1 统计层可选后端。运行时正式切换到含 scipy 的交付 exe 已随 Phase 1 图型/报表接入一并完成（见 §11）。

**进度（2026-12-01）**：Phase 2 拆为 **2A 多单元看板**（已完成：`aggregate.py` + `dashboard.py` + CLI `--dashboard`，exe v1.5.0.0，见 §11 第七阶段）与 **2B SPC / Strip-Wafer Map**——其中 **SPC 控制图已完成**（`pmj/stats/spc.py` 零依赖引擎 + `spc_report.py` + CLI `--spc`，I-MR / XBar-R / XBar-S / P / NP / C / U / CUSUM / EWMA + Nelson 8 条，exe v1.6.0.0，见 §11 第八阶段）；**Strip/Wafer Map 热图、Capability Sixpack、Pareto、HTML 索引仍待开始**。

---

## 11. 实施状态

| 阶段 | 状态 | 说明 |
|---|---|---|
| **Phase 0** | **已完成 2026-11-27** | 见下 |
| **Phase 1 准备** | **已完成 2026-11-27** | 引入 scipy + 黄金对照数据集 + 含 scipy exe 实测 + 口径决策，见下 |
| **Phase 1 统计层** | **已完成 2026-11-27** | `inference.py` 可选后端 + `reference_only` 目标值对齐，见下 |
| Phase 1 图型 / 报表 | **默认开启 2026-11-27 → Phase 1 完结 2026-11-30** | **7 项能力默认全开**（概率图 + Fit All 行 + 容差区间行）+ 含 scipy 交付 exe v1.3.0.0；Phase 1 图表与报表项全部接入 |
| 真实 JMP 列级对标 + Type 6 | **已完成 2026-11-30** | exe v1.3.1.0；见 §11 第五阶段 |
| 精确容差因子（Odeh-Owen） | **已完成 2026-12-01** | 报表容差行 Howe → 精确解，对表 57 点 + MC 确证；exe v1.4.0.0；见 §11 第六阶段 |
| Phase 2A 多单元看板 | **已完成 2026-12-01** | `aggregate.py` + `dashboard.py` + CLI `--dashboard`；316 单元一页看板（Cpk 排序 / mosaic / 超限 / 最差表），独立渲染路径不动单单元基线；exe v1.5.0.0；见 §11 第七阶段 |
| Phase 2B SPC 控制图 | **已完成 2026-12-01** | `pmj/stats/spc.py` 零依赖引擎（常数表 + I-MR/XBar-R/S/P/NP/C/U/CUSUM/EWMA + Nelson 8 条）+ `spc_report.py` + CLI `--spc`；独立渲染路径不动单单元基线；exe v1.6.0.0；见 §11 第八阶段 |
| Phase 2B 剩余 | 待开始 | Strip/Wafer Map 热图、Capability Sixpack、Pareto、HTML 索引 |
| Phase 3 | 按需 | — |
| Phase 4 | 默认不启动 | — |

### Phase 0 完成情况

- 源码从 1474 行单文件拆为 `pmj/` 包（20 个模块，分 core / data / stats /
  plots / reports / output / gui / cli）；`jmp_dist.py` 改为兼容入口，
  re-export 原脚本的全部顶层名字。
- `DataTable` 落地：多列、列角色、**保留 `X` / `Y` / `Ball ID` 坐标**、
  规格限属性；`Dataset` 作为兼容视图保留。
- 图型注册表 `@register` + `PlotContext` 共享预计算 + `Report` / `Cell` /
  `render` 组合器；`build_figure` 变成 `render(DIST_REPORT, ctx)` 的薄包装。
  现有 3 个注册图型：`histogram`、`normal_quantile`、`stats_panel`。
- 图上全部固定英文文案集中到 `pmj/core/theme.py` 的 `LABELS`；
  Assessment 判定抽到 `stats/assessment.py`，表格内容生成抽到
  `reports/rows.py`（与排版分离）。`Report.toggles` 已预留给 Phase 1 的可选图型。
- `jmp_dist.spec` 增加 `collect_submodules("pmj")`，交付物仍是 40 MB 单文件 exe。
- **验收结果**：9 组参数/边界用例（含 4K、自定义标题、无规格限、全同值、
  3 点样本、无表头、分号分隔、BOM 空值）新旧 PNG **sha256 全一致**；
  全量 316 张批量 **316/316 逐张 sha256 一致**，`summary.csv` **317 行全字段一致**；
  纯净环境 exe 的 CLI 全用例通过、出图与基线 sha256 一致；exe GUI 截图确认
  预览、中文界面、按钮配色、英文判定均正常。
- 回归基准留在 `tests/baseline_summary.csv`。

### Phase 1 准备完成情况（引入 scipy + 黄金对照数据集）

- 依赖分层：`requirements.txt`（运行时 numpy / matplotlib / Pillow）与
  `requirements-dev.txt`（scipy>=1.17 / pytest）。本机装 scipy 1.18.1
  （Python 3.14 原生 wheel）、pytest 9.2.0。
- `pmj/stats/scipy_ref.py`：scipy 权威参考实现，lazy import、不被运行时
  import，是 Phase 1 委托 scipy 的落点。
- `jmp_dist.spec`：新增 `PMJ_WITH_SCIPY=1` 可选开关（当时默认关闭，仍 40 MB
  单文件 exe）；`collect_submodules("pmj")` 过滤 `scipy_ref`；默认
  excludes 仍含 scipy。**当时尚未实际打包含 scipy 的 exe**（后续实测、打包坑
  与默认切换见 §11）。
- `tests/golden/`：20 case（17 合成 + 3 真实快照）、`expected/*.json`、
  `manifest.json`、`generate_golden.py` / `verify_golden.py`、
  `verification_report.json`；`tests/test_golden.py` 为 pytest 入口。
- **验收**：`--check` 20 case 逐字节可复现；`verify_golden.py` 5474 字段
  → 19 PASS / 1 BOUNDARY / 0 FAIL；pytest 21 passed；316 个真实单元与
  `tests/baseline_summary.csv` 逐字段 0 差异（Phase 0 输出未变）。
- 唯一已知边界：`normal_tiny_n3` 的 skew / kurt（n<5 的 G1/G2 取样校正
  口径不同）。留 Phase 1 决定口径，本轮不修，以守住「输出不变」。
- 结论：现有零依赖统计核心与 scipy 在 1e-8 内一致；scipy 的价值是给
  Phase 1 的新统计量提供可信实现，而不是修 bug。

### Phase 1 统计层完成情况（2026-11-27）

- `pmj/stats/inference.py`：可选运行时门面。提供 `scipy_available()` /
  `require_scipy()`、`normality()` / `fit_all()` / `control_limits()` /
  `capability()`、`intervals()`（均值/标准差 CI、预测区间、Howe 正态容差
  区间（2026-12-01 起已升级为精确 Odeh-Owen 解，见 §11 第六阶段）、
  非参数容差区间与最小样本量）、`one_sample_t()`、迭代 `grubbs()`、
  `extended_stats()`。scipy 通过 `importlib` **按名字**懒加载 `scipy_ref`，
  所以 PyInstaller 静态分析不会把该模块拉进默认构建；无 scipy 环境下调用
  会抛带安装指引的 `RuntimeError`，而不是深层 `ImportError`。
- `pmj/stats/scipy_ref.py`：`normality_tests` / `compute_all` 增加
  `include_mc` 开关（运行时默认关闭 10,000 次 MC，黄金集仍保留）；
  `sigma_level` 在尾部概率下溢/饱和时由 ±inf 改为 NaN，使 JSON 黄金值与
  运行时一致。重生成后 **20 个 expected 文件逐字节不变**。
- `tests/test_inference.py`：20 case 的 `reference_only` 目标值逐字段比对
  + 7 项区间/检验自洽测试 = **27 passed**；全量 `pytest tests/ -q`
  **58 passed**（含后续新增的 10 项展示层/默认开关测试）。另有 subprocess
  断言守护「`import jmp_dist` 不加载 `scipy` / `inference` / `scipy_ref`」。
- `tests/golden/`：manifest 新增 `decisions`（G1/G2 口径、scipy 打包实测）；
  `verify_golden.py` 的 `KNOWN_BOUNDARY` 改述为**已接受的口径差异**并引用
  决策，`--strict` 仍可升级为失败。
- **边界（本阶段）**：新统计量当时尚未接入 CLI / GUI / 报表，默认交付 exe
  的功能与输出完全不变；默认重建版 PYZ 中 scipy 条目 **0**、体积 40.0 MB、
  普通环境出图 sha256 与基线一致。展示层接入见下一节。

> D2 已定。展示层切片 → 默认开启 → 含 scipy 交付 → Phase 1 报表收尾 →
> Phase 1 容差区间收尾 已全部完成，见下四节。
> **Phase 1 图表与报表项已全部接入（2026-11-30 完结，exe v1.3.0.0）。**
> **后续独立排期（不属图表接入）**：① 拿到真实 JMP / Minitab 输出后填
> `jmp_reference` / `minitab_reference`；② 决定 Howe 近似容差因子是否
> 升级为精确 Odeh/Howe 算法；③ Phase 2 的 Wafer Map 看板与 SPC。

### 展示层切片（第一阶段，默认关闭，2026-11-27）

按「最小可见切片」落地，当时**默认关闭、零回归**：

- `Report.toggles` 接入 4 项：`boxplot`（离群值箱线图，Tukey 1.5 IQR）、
  `cdf`（经验 CDF + 正态拟合）、`ad_p`（AD A² 与 p 值）、`ppk`（Pp/Ppk）。
  CLI 新增 `--extras`，GUI 当时不暴露开关。
- 实现边界：`render()` 在 `enabled` 为空时走原绘图代码、一字未改；启用时才
  divert 到 `_render_with_extras()`，动态把左列扩为 3~4 行，右列 `stats_panel`
  通过 `ctx.extra["extra_rows"]` 追加 `Extended Statistics` 区块。
  `pmj/plots/extras.py` 与 `pmj/reports/extras.py` 顶层都不 import scipy，
  `inference` 只在启用时懒加载，subprocess 断言继续守护默认 import 链。
- 回归：新增 `tests/verify_png_baseline.py`（26 张 PNG 的 sha256 基线：
  20 黄金 case + 6 参数变体）与 `tests/test_extras.py`（6 项）；20 个 case
  全开关批量出图 **20/20** 通过；默认路径 **26/26 逐字节一致**；
  `pytest tests/ -q` **54 passed**；`verify_golden.py` 19 PASS /
  1 已接受差异 / 0 FAIL。

### 默认开启 + 含 scipy 交付（第二阶段，2026-11-27）

用户确认后把 4 项扩展能力改为**交付默认**，并正式切到含 scipy 的 exe：

- `resolve_extras(None)` → 全部 4 项；`build_figure` / `process_one` 的
  `extras` 默认值改为 `None`；CLI `--extras` 默认 `None` 并新增
  `--no-extras`（与 `--extras none/off/classic` 等价）。两参数同时给出返回 rc=2。
- GUI 新增默认勾选的「扩展报表」复选框并持久化到 `jmp_dist_config.json`；
  预览与批量导出都走同一开关。无 scipy 时自动取消勾选并回退经典报表。
- `render()` 增加 `scipy_available()` 预检：缺 scipy 时整体回退 classic
  并打印 stderr 提示，因此 `PMJ_WITH_SCIPY=0` 的 40 MB 经典构建仍可正常运行。
- scipy 从开发依赖升为**运行时依赖**（`requirements.txt`）；
  `jmp_dist.spec` 改为默认 `WITH_SCIPY=True`（`PMJ_WITH_SCIPY=0` 才精简）；
  版本资源升 `1.1.0.0`。旧 40 MB exe 归档于 `dist/_archive/`（不入 git）。
- **双基线**：`verify_png_baseline.py` 同时维护 `png_baseline.json`（默认，
  26 张全部变化）与 `png_baseline_classic.json`（与 Phase 1 之前逐字节一致）；
  缺 scipy 时脚本直接报错，避免静默降级污染基线。
- 验证：`pytest tests/ -q` **58 passed**；双基线各 **26/26** 一致；
  20 case 默认 / classic 双模式出图 **20/20**；`verify_golden.py`
  19 PASS / 1 已接受差异 / 0 FAIL；`import jmp_dist` 仍不加载 scipy。
  交付 exe 实机 4 条路径（默认 / `--no-extras` / 子集 / 非法参数）均通过，
  默认与 classic 的 PNG 分别与两套源码基线逐字节一致、无错误日志。
- **打包坑（重要）**：scipy 1.18 的 `scipy._external.array_api_compat` 在
  `from scipy import stats` 时会 `clone_module("numpy")`，遍历 `dir(numpy)`
  触发 `numpy.f2py` 懒加载。spec 原先固定排除 `numpy.f2py` / `numpy.tests`，
  首次含 scipy 的交付版因此默认出图报 `ModuleNotFoundError: numpy.f2py`
  （早期试验版没暴露，是因为当时默认路径根本不调用 scipy）。现改为仅
  `PMJ_WITH_SCIPY=0` 时排除，并显式加 `numpy.f2py` hiddenimport。
- 代价：单张出图（非复用 figure）1.304 s → **1.875 s（+44%）**；exe
  40.0 MB → **75.7 MB**（79,423,925 字节），首次启动 21.8 s → **26.6 s**
  （早期实测值；最终交付版因保留 numpy.f2py 略大 25 KB）。
- **仍未做（该阶段）**：概率图 / Fit All / 容差区间接入、真实 JMP/Minitab 对标值、
  Phase 2 的 Wafer Map 看板与 SPC。

### Phase 1 报表收尾（第三阶段，2026-11-30）

补上概率图与 Fit All 两块，扩展能力从 4 项升到 **6 项**，交付 exe 升 `1.2.0.0`
（同日第四阶段补容差区间后升至 `1.3.0.0`，见下节）。

- **概率图（`probability_plot`）**：对 AICc 最优分布画 JMP 风格概率图 ——
  数据散点 + 拟合分位数线 + 95% 置信带 + 规格线（水平参考线），
  `make_axes_locatable().append_axes("bottom")` 在同一网格单元内切出标准化
  残差带（零线 + ±2 虚线），不侵入相邻单元。
  - **坐标轴口径是关键决策**：x 轴用**标准正态分位 z**（不是线性 percentile），
    拟合分位数函数因此是直线，与 JMP / Minitab 一致；刻度用
    `FixedLocator(tick_z)` + `1%…99%` 文本标签呈现百分位。主轴不再画自己的
    x 标签，百分位刻度只在下方残差带出现一次，避免两个面板之间挤两层文字。
  - 退化样本（常数）画原因占位文本 + `ctx.lo_lim/hi_lim`，不再触发
    `identical low and high ylims` 警告或残缺坐标轴。
- **Fit All 行（`fit_all` → `prob_fit` + `fit_compare`）**：`Extended Statistics`
  追加概率图 Mean / Std Dev + 95% CI、`Best Fit (AICc)`、`-2LogLike`、AICc、
  其余分布按 AICc 升序的对照行、Weibull α / β。`ppk` 行改为与 Cp/Cpk 同规则：
  无规格限时不输出（原先会留两行 NaN）。
- **性能设计**：MLE 拟合贵（~0.6 s/case）而概率图与 Fit All 行需要同一结果，
  因此加两层 LRU memo —— `fit_all_cached()` 以样本 raw bytes 为键、
  `probability_plot_data()` 以 `sha1(bytes)+conf+grid` 为键。默认全开单张
  ~2.2 s（classic ~1.0 s），而不是把两次拟合叠加。
- **布局**：`_extras_grid()` / `_extras_cells()` —— ≤4 图单列堆叠，
  ≥5 图自动双栏，奇数尾图跨列；**跨列只覆盖图区**（`slice(0, ncol)`），
  修正了首版 `slice(None)` 让概率图连统计面板列一起盖住的问题。
  面板 `Extended Statistics` 区块（45 行）用小一号字号（8.4 / 9.7 pt）排布，
  classic 路径（29 行、无该区块）字号与位置完全不变。
  直方图在窄单元（单元宽 < 图宽 45%）改把图例放进坐标区顶部留白（3 列 +
  半透明白底）、标题独占一行 —— 双栏下 5 项单行图例会横穿到标题上；
  判据用**单元占图宽比例**而非绝对像素，所有尺寸的经典宽单元仍走原分支。
- **口径红线**：置信带是 delta 法（Σ = 数值观测 Fisher 信息之逆），
  **只含参数不确定性**、缺 `p(1-p)/n` 次序统计量项，比 JMP 略窄，
  README 明确标注不是 JMP 对标值；黄金集 `jmp_reference` / `minitab_reference`
  仍为 `null`。
- **验证**：`pytest tests/ -q` **64 passed**（新增轴数、z 轴线性、memo 命中、
  AICc 排序、ppk 随规格、双栏排布 5 个用例）；默认基线 26 张全部重刷后
  **26/26** 一致；`png_baseline_classic.json` 在 `--update` 前后 sha256
  不变、且实测 **26/26** 逐字节一致（红线守住）；`verify_golden.py`
  **19 PASS / 1 已接受口径差异 / 0 FAIL**；20 个黄金 case 全开关批量
  **20/20** 通过且无 warning；`import jmp_dist` 仍不加载 scipy。
- **仍未做**：容差区间（Tolerance Interval）报表接入（→ 同日第四阶段完成）、
  真实 JMP / Minitab 对标值、Howe 近似 → 精确 Odeh/Howe 容差因子、
  Phase 2 的 Wafer Map 看板与 SPC。

### Phase 1 容差区间收尾（第四阶段，2026-11-30，Phase 1 完结）

补上第 7 项 `tolerance`，Phase 1 图表与报表项至此**全部接入**，交付 exe 升
`1.3.0.0`。这是 ROADMAP 原计划 Phase 1 的最后一块（D2 备注的「唯一剩余项」）。

- **报表行（3 行，放在 Pp/Ppk 之后）**：
  - `95%/99% Tol Int (Normal, Howe)` = `lower ~ upper`，Howe / Wald-Wolfowitz
    近似因子 `k = √((n-1)(1+1/n)·z²((1+p)/2) / χ²(α, n-1))`；**行标签保留
    "Howe" 字样**，明确不是精确 Odeh/Howe 或非中心 t 方法（口径红线）。
  - `  Howe tolerance factor k`：因子单独成行，便于人工核对 mean ± k·sd。
  - `95%/99% Tol Int (Non-parametric)` = `[min, max]` **行内附实际置信度**
    `(conf xx.x%)`。分布无关区间的置信度 `1 - n·p^(n-1) + (n-1)·p^n` 随 n
    增长极慢（99% 覆盖率下 n=156 仅 **46.3%**，需 n≈630 才达 95%），若只印
    名义值会系统性误导，因此把 Beta(n-1,2) 的实际置信度直接写进数值列。
- **复用现有统计层**：全部数值来自 `inference.intervals()`（Phase 1 统计层
  已实现并有黄金测试锚定），本阶段只做报表接线，零新统计实现。
- **面板密度**：45 → 48 行，扩展区块 8.4 pt 下最后一行未裁切（裁剪图复核），
  暂不需要进一步压缩；若后续再加行需先重排面板。
- **验证**：`pytest tests/ -q` **65 passed**（FEATURE_ORDER 改 7 项、
  resolve_toggles 行序列、新增容差行与 `intervals()` 逐字段一致 +
  非参数置信度 < 0.95 + rows-only 无图断言）；默认基线 26 张重刷
  **26/26**，classic 基线文件 `--update` 前后 sha256 不变、实测 **26/26**；
  黄金 **19 PASS / 1 已接受口径差异 / 0 FAIL**；20 case 全开关批量
  **20/20 无 warning**（`-W error::UserWarning` 下统计）；
  `import jmp_dist` 仍不加载 scipy。
- **exe v1.3.0.0**：79,479,346 字节（比 v1.2 多 3,212 B），实机默认与
  `--no-extras` 出图与两套基线逐字节一致；`--extras tolerance` 单开关只追加
  三行；非法值 rc=2；版本资源 1.3.0.0。
- **Phase 1 后剩余（不属图表接入，后续独立排期）**：真实 JMP / Minitab
  对标值填入 `jmp_reference` / `minitab_reference`；Howe 近似 →
  精确 Odeh/Howe 容差因子；Phase 2 Strip/Wafer Map 看板与 SPC。

### 真实 JMP 列级对标 + 分位数切 Type 6（第五阶段，2026-11-30）

三项独立排期里的 **① 真实 JMP 对标值** 落地（列级部分），并顺带纠正了一个
影响全局的口径错误。

**无头 JMP 的能力边界（本阶段最重要的工程结论）**：`jmp.exe <script.jsl>`
在命令行模式下**不渲染报表**，因此一切「读报表结果树」的操作 —— `dist <<
Report` 后取 `N Items`、`XPath("//NumberColBox")`、
`Get Results Table(Data Table)`、平台 `Save Summary / Save Quantiles /
Save Journal` —— **全部挂起且无任何告警**（`Visible` / `Invisible` /
`Wait(2)` / `Batch Interactive(1)` 均无效，`JMP Alert` 窗口用 UIA 也抓不到
可点按钮）。可用的是纯数据通路：`Open(csv)` → 列 `Get Values` 得到真实
Matrix → JSL 数学函数（`Mean / Std Dev / Min / Max / Quantile`）→
`Save Text File`。取数脚本因此自己实现 JMP 的公式，而不是抄报表。三个
踩过的坑：`Names Default To Here(1)` 必须是脚本**第一条语句**（否则启动即
弹告警、连日志都写不出）；列消息 `c << Get Mean` 返回 `Scriptable[]`
延迟对象、`Char()` 转不出来；**嵌套 `If` 在批处理里会静默不跑**，必须全扁平。

**取数管线**（`tests/jmp_ref/`）：`norm/*.csv`（20 个与黄金集**值完全一致**
的输入，写盘前逐字节校验）→ `jsl/{cid}.jsl` + `jsl/k_{cid}.jsl`（每 case
独立进程，5~6 s，`watchdog.py` 单线程轮询兜掉模态弹窗）→ `jmpout/` +
`kurt/` → `build_jmp_reference.py` 合并为 `jmp_reference.json`（JMP 的 `.`
→ JSON `null`）→ `generate_golden.py` 嵌入 `expected/*.json`。

**分位数口径：Type 7 → Type 6（已拍板，`manifest.decisions.quantile_type6`）**
用真实 JMP 输出对照后发现原 numpy `linear`（Type 7）默认值与 JMP 不一致：
JMP 用 **Type 6（Weibull，p_k = k/(n+1)）**，`normal_n156` 的 11 个报表百分位
（含 0%/100% 边界）与 `method="weibull"` 全部吻合到 ~1e-14，而 Type 7 连
0.5% 都不同。经确认切到 Type 6 与 JMP/Minitab 对齐：`descriptives.Q_METHOD
= "weibull"`，新增 `pctile()` 作为全项目唯一入口，`compute_stats` 的
Q1/Q3、`compute_quantiles` 的 11 个百分位、FD 分箱、箱线图 Tukey 围栏
全部继承；`plots/extras.py` 的水平箱线图改走 `ax.bxp()`（matplotlib 3.11 的
`boxplot()` 既无 `method` 参数、`boxplot(method=)` 也不支持），五数概括由
Type 6 手工组装。`scipy_ref.py` 同步（它不从 core import，用字面量）。

**对标结果（20 case × 19 字段 = 380 列级字段）**：**376 严格一致**，4 处差异
全部落在既有 `KNOWN_BOUNDARY` 分类内、无一新增：
- `normal_tiny_n3` skew / kurt —— n<5 口径（JMP 报校正 G1 `-0.308325` /
  kurt n/a，我们按 2026-11-27 决策报原始 g1/g2），即已拍板项；
- `near_constant` skew / kurt —— 方差 ~1e-12，G1/G2 由求和顺序主导，
  相对差 ~6e-8，是浮点噪声而非公式分歧。

mean / sd / min / max / median 与全部 220 个分位数值 **0 差异**。

**验证与影响**：黄金 **5854 字段 / 18 PASS + 2 BOUNDARY / 0 FAIL**，
`generate_golden.py --check` 逐字节可复现；`pytest -q` **66 passed**（新增
`test_jmp_reference_coverage` 守-reference 完整性、`test_manifest_integrity`
改为断言列级已验证 + 平台级仍 pending，`test_golden` / `test_inference`
两侧都经 `project_to_jmp()` 走真实 JMP 对照）。Type 6 使 3 个 case 的 FD
分箱 −1、箱线图围栏随 IQR 变，default 与 classic 两套 PNG 基线**合法重刷**
并重验 **26/26 一致**；重刷前用 `git stash` 回退三个统计文件确认旧基线
**26/26 逐字节一致**，证明 50 处漂移**只**来自口径切换、无夹带改动。

**316 单元回归基准 `tests/baseline_summary.csv` 同步重生成**：Q1 有 302 个
单元、Q3 有 299 个单元变化（最大 |Δ| 0.29），**其余 12 列逐字节不变**——
Median / Mean / StdDev / Skew / Kurt / Cp / Cpk / R2 都不依赖 Type，这条
「只动两列」的性质由新脚本 `tests/generate_baseline_summary.py
--expect-only Q1,Q3` 强制断言（该脚本按 Phase 0 的列集、四舍五入与
CRLF+BOM 版式复现整个文件，`--check` 式重生成而非手改）。

**exe 重建 v1.3.1.0**：Type 6 改变交付输出（报表分位数表、分位数箱线图、
中位数线以下的面板），必须重打包。归档 v1.3.0.0 至
`dist/_archive/分布报表生成器_v1.3.0.0_type7.exe` 后
`python -m PyInstaller jmp_dist.spec --noconfirm` 重建，实机出图与重刷后的
默认基线逐字节一致。

**红线守住**：平台级 JMP 值（N Items、−2LogLikelihood、AIC/AICc/BIC、
拟合分布参数、Ppk、能力直方图）与全部 Minitab 值**仍为 `null`**，manifest
明写 PENDING 及原因；报告与文档不说「已完成 JMP 对标」，只说
「列级量已用 JMP Pro 16.1.0 验证」。

**仍未做**：平台级 JMP 值（需 GUI 渲染，可考虑手动出 JMP journal 再解析，
或让 JMP 交互式跑一次批处理导出）、Minitab 对标值、精确 Odeh/Howe 容差因子、
Phase 2 Strip/Wafer Map 看板与 SPC。

### 精确双侧正态容差因子（第六阶段，2026-12-01）

三项独立排期里的 **② Howe 近似 → 精确 Odeh/Howe 容差因子** 落地。

**为什么是正确性修复而不只是精度**：Howe / Wald-Wolfowitz 闭式因子在报告
工况点 (n=156, p=0.99, conf=0.95) **反保守** —— 用它算出的区间实际只有
0.9496 的置信度，连名义 0.95 都不满足；误差方向随 n/p 变号
（n=10, p=0.99 时 Howe 反而偏大）。容差因子是报表对外承诺的置信陈述，
这条不能将就。

**实现**（`scipy_ref.tolerance_interval`，`inference.intervals()` 委托，
单一实现，报表与黄金 expected 永不漂移）：利用位置/尺度不变性令
μ=0、σ=1，`U = √n(x̄−μ)/σ ~ N(0,1)` 与 `V = (n−1)S²/σ² ~ χ²(df)` 独立。
覆盖率 `C(k,U,V) = Φ(s+d) − Φ(s−d)`（`s=U/√n`，`d=k√(V/df)`）对 V 严格单调
（`∂C/∂d = φ(s+d)+φ(s−d) > 0`），于是 `{C≥p} ⇔ {V ≥ V*(U)}`，把经典
Odeh-Owen 二重积分降为一重：
`γ(k) = ∫ φ(u)·χ²sf(df·d*(u)²/k², df) du`，其中 `d*(u)` 解
`Φ(s+d)−Φ(s−d)=p`，**与 k 无关，按 (n,p) 缓存**，Brent 求根零积分成本。
400 点 Gauss-Legendre 求积（u ∈ [−9, 6]，尾质量 ~5e-19）。

**开发中抓到的关键 bug**：Newton 解 `d*(u)` 的导数一度写成 CDF
`Φ(−(s+d))`，正确是 PDF `φ(s+d)+φ(s−d)`。s=0 处两者数值巧合所以收敛正常，
掩蔽了错误；s≠0 处迭代停错解，解析报 γ=0.95 而蒙特卡洛（两条独立采样路线）
都给 0.938（差 18 个标准误）。修正后解析与 MC 吻合。教训：**只验证对称点
等于没验证**。

**验证（三重，`tests/test_inference.py`）**：① 公开 Odeh-Owen 精确因子表
57 点（n=5..1000，p=0.90/0.95/0.99，conf=0.95/0.99）逐一吻合到表格三位
小数舍入（≤5e-4）；② 定义方程残差 `|γ(k*)−conf| < 1e-9`；③ 蒙特卡洛
±4 SE。Howe 保留为 `k_howe` 仅作对照，并有方向性守卫测试。

**接线与影响**：`theme.LABELS` 行标签 Howe → **Exact**；`extras._tolerance_rows`
报表行取 `k_exact`；黄金 expected 重生成（新增 `tolerance_interval` 块，
`--check` 逐字节可复现），manifest 新增 `decisions.tolerance_exact_odeh_owen`
与 `field_authority["tolerance_interval.*"]`，`verify_scope.reference_only`
收录该项并说明原因（精确因子只存在于 scipy_ref，零依赖核心无对应实现，
塞进 verify_golden 会破坏其「裸 numpy 目标机」契约；权威性由对表 + MC
在 test_inference 侧锚定）。default PNG 基线 26/26 合法重刷（重刷前
`git stash` 反证 classic 26/26 不受影响）；classic 构建不含容差行，哈希不变。
316 单元基准 `--expect-only Q1,Q3` 0 差异。四件套全绿 + `pytest -q`
**70 passed**（+4）。

**红线**：精确因子解的是「双侧正态容差因子」的数学定义，已被公开权威表与
MC 双重确证，但**与 JMP 报表实现无对照，不宣称 JMP 对标**。

**exe 重建 v1.4.0.0**：精确因子改变交付报表输出（Tol Int 行数值与标签），
必须重打包。归档 v1.3.1.0 → `dist/_archive/分布报表生成器_v1.3.1.0_type6_howe.exe`。

**仍未做**：平台级 JMP 值、Minitab 对标值、
Phase 2 Strip/Wafer Map 看板与 SPC。

---

### 多单元看板（第七阶段 = Phase 2A，2026-12-01）

排期 **③ Phase 2** 拆出的第一刀 2A：把「翻 316 张图找异常」压成「一页看板」。
Phase 2 整体是新的编排路径（多单元聚合 + 看板），既有管线是「单文件 → 单图」，
因此 2A 全部新增、零侵入。

**数据勘察**：`units_csv` 316 个 `X{m}_Y{n}` 单元，每单元 156 个共享 `Ball ID`，
铺在 22×15 mosaic（330 格缺 14 格），共 49,296 个观测。两种正交空间聚合成立：
同 ball 跨单元（异常球，留给后续）、同单元跨 ball（Strip/Wafer Map，留给后续）。
2A 只做单元级问题。

**`pmj/stats/aggregate.py`（零依赖，仅 numpy）**：`UnitRecord`
（name / mosaic mx,my / 复用 `compute_stats` 的 n·mean·sd·cp·cpk / oos_low·high）、
`load_unit`（文件名 `X{m}_Y{n}` 解析坐标，回退 CSV 的 X/Y 列）、`load_units`
（坏文件经 `on_error` 跳过、不终止整块看板）、`rank`、`grid`（按观测坐标稠密化、
缺件 NaN、origin=lower 还原物理布局）、`summarize`。
**口径决策**：Cpk 无法计算（sd≤0）= 「未知」，排序两向都置末，不冒充「最差」
误导处置清单 —— 实现从 `NaN→-inf` 修正为 `(is_nan, ±x)` 元组键。

**`pmj/reports/dashboard.py`**：一页 PNG（顶部指标条 + Cpk 排序条形图含
1.0/1.33/1.67 阈值线 + 单元 Cpk mosaic + 超限 mosaic + Cpk 分布直方图 +
均值±1 StdDev 区间图 + 最差 12 单元表）+ `dashboard_summary.csv`。
文案全进 `theme.LABELS["dashboard"]`、配色进 `PALETTE`；分级阈值与
`assessment` 同源，颜色与文字判定不矛盾。**实机自查修正两处真实缺陷**：
① 排名图前 8 名单元名糊成一团 → 按面板像素高度自适应抽稀；② mosaic 里
「缺件」与「在规格内」都是白色无法区分 → 缺件改深灰 `vacancy`、在规格改
浅蓝 `oos_clean`，三态可分辨。

**接线**：CLI 增 `--dashboard`（批量后追加）/ `--dashboard-only`（只出看板）；
`is_batch` 条件纳入二者，但不改 `--batch` 的单图与 `summary.csv` 逻辑。

**验证**：`tests/test_aggregate.py` 22 例（名称解析、坐标解析、oos 计数、
rank NaN 置末、grid 稠密化与缺件、summarize、看板与 CSV 冒烟、无规格降级、
真实目录存在时校验 316/49296/22×15/缺 14/X8_Y6 最差）。四件套全绿 —— golden
`--check` 逐字节、verify 18 PASS / 2 BOUNDARY / 0 FAIL、PNG default 26/26 +
classic 26/26、316 单元基准 0 差异 —— **证明新增路径零回归**；`pytest -q`
**92 passed**（+22）。

**红线**：看板是统计聚合展示，Cpk/超限沿用既有列级口径，**不新增对外对标宣称**；
真实 JMP/Minitab 平台级值仍 PENDING。

**exe 重建 v1.5.0.0**：`--dashboard` 是交付能力，必须重打包；归档 v1.4.0.0。
单单元报表输出字节级未变（PNG 基线已证），重打包只为附带看板入口。

---

### SPC 控制图（第八阶段 = Phase 2B 控制图，2026-12-01）

**目标**：把 JMP/Minitab 的 SPC 控制图能力落到本项目，作为多单元之外的
「单序列时序判异」入口，与 2A 看板（横向跨单元对比）正交。

**实现**（全部零依赖、纯函数，纪律同 `aggregate.py`——`spc.py` 只 import
numpy/math，绝不碰 matplotlib/scipy，保证裸 numpy 目标机可 import）：

- `pmj/stats/spc.py`
  - **控制图常数表** d2 / d3 / c4 / A2 / A3 / D3 / D4 / B3 / B4，n=2..10，
    取 ASTM E2587 / Montgomery Table VI 表值（业界惯例的 4 位取整）。
  - **图型计算**：`individuals_moving_range`（I-MR）、`xbar_r`、`xbar_s`、
    `p_chart`（可变样本量、逐点 σ、限 clip 到 [0,1]）、`np_chart`、`c_chart`、
    `u_chart`（可变面积、逐点 σ）、`cusum`（双侧表格型，k=0.5σ、h=4σ）、
    `ewma`（**精确随时间收紧**的方差因子 `σ√(λ/(2-λ)(1-(1-λ)^{2i}))`，
    不用稳态极限，避免前若干点过控）。
  - **Nelson 8 条判异** `nelson_rules`：在 `z=(x-center)/σ` 上检测，返回
    `{规则号: [闭合点下标]}`；多条同时命中保留完整归因，`nelson_points`
    折叠成逐点标注给渲染层。**关键口径**：恰在中心线的点不算任何一侧、
    打断同侧 run（严格不等式），因此全零序列只可能触发 R7（内区带）。
- `pmj/reports/spc_report.py`：单单元一页四面板（I / MR / CUSUM / EWMA），
  判异红圈 + 标题下命中点数与规则号汇总，图内全英文取自 `LABELS["spc"]`，
  配色取自 `PALETTE`。**独立新渲染路径**，不 import 单单元报告。
- CLI `--spc`：单单元模式在每个 `{name}_dist.png` 旁追加 `{name}_spc.png`；
  批量模式逐文件追加。`is_batch` 判定不变，不触碰 `summary.csv`。

**口径与 I-MR 权威实现对齐**：`scipy_ref.control_chart` 用数值积分 d2(2)=
1.1283791671；本模块用表值 1.128，二者相对偏差 ~3.4e-4（取整所致），
`sigma_within = MR̄/d2(2)`、`mr_ucl = D4(2)·MR̄ = 3.267·MR̄` 结构完全一致。
`test_imr_matches_scipy_reference` 以 rel=1e-3 锁定。

**测试** `tests/test_spc.py`（33 例）：常数对表逐值 + 内部恒等式
（`A2=3/(d2√n)`、D3/B3 在各自 n 截断处为 0）；I-MR 对 scipy 参考；
Xbar-R/S 限值与常数；四个计数图的违例索引；CUSUM/EWMA 阶跃命中 + 受控零命中
+ EWMA 精确极限从 target 起单调收紧；Nelson 每条构造精确闭合点、受控序列
（seed 36 验证）零命中、全零序列只 R7。

**验证四件套全绿**（证明 SPC 是独立路径、对既有基线零回归）：golden
`--check` 20 例逐字节；verify 18 PASS / 2 BOUNDARY / 0 FAIL；PNG
default 26/26 + classic 26/26；316 单元基准仅 Q1/Q3；`pytest -q`
**125 passed**（+33）。

**exe 重建 v1.6.0.0**：归档 v1.5.0.0 → `_archive/分布报表生成器_v1.5.0.0_dash.exe`。
实机校验：版本资源 `FileVersion/ProductVersion=1.6.0.0`；exe 跑
`normal_n156`（带 `--lsl 40 --usl 65`）default 锚点 `6b0d88b4…c14474`、
classic `3993aba8…dbf13` **逐字节一致**；exe 跑 `--spc` 产出 `normal_n156_spc.png`
与源码渲染（同 name）**逐字节一致 `319b69a6…`**，证明冻结 bundle 即最终源码、
spc 模块在裸 bundle 内可 import；无 error log。

**红线**：SPC 是过程控制展示，控制限/判异沿用标准常数与 Nelson 原文，
**不新增对 JMP/Minitab 的对标宣称**（平台级 JMP SPC 报表值、Minitab 值仍 PENDING）。

**仍未做**：Phase 2B 剩余（Strip/Wafer Map 热图、Capability Sixpack、
Pareto、HTML 索引）、平台级 JMP 值、Minitab 对标值。

---

## 参考来源

- JMP 官方：《分布平台概述》《用于连续变量的选项》《JMP 图形库》《JMP 18 菜单说明》《JMP 文档库》 — jmp.com/support/help
- Minitab 官方：《Minitab 中包括哪些图形?》《功能》 — support.minitab.com / minitab.com/products/minitab/features
- 本项目基线：`jmp_dist.py`、`README_jmp_dist.md`、`jmp_dist.spec`
- 样本数据：`C:/Users/radio/Downloads/JSCK/STRIP-MOSAIC/units_csv/`（316 个 `X*_Y*.csv`，每文件 156 个 Ball_Value）
