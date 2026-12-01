# 分布报表生成器（JMP Distribution 风格）

读取焊点量测 CSV，用 `Ball_Value` 生成 JMP `Distribution` 风格的
**直方图 + Normal Quantile Plot + 离群值箱线图 + 经验 CDF + 统计表** 报表图，
输出固定尺寸 PNG。

交付物就是 **`dist/分布报表生成器.exe` 这一个文件**（约 76 MB，已内置 scipy）。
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

> 首次启动实测约 27 秒（单文件 exe 需把运行时解压到临时目录，
> 还会生成 matplotlib 字体缓存；内含 scipy 的交付版比早期 40 MB 版多约 5 秒）。
> 体积与构建方式见第七节。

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
| 磁盘 | 约 76 MB（exe）+ 临时解压空间约 250 MB |

**不支持**：Windows 7 / 8.1、32 位 Windows（内嵌的 Python 3.14 运行时已放弃这些系统）。

exe 内已打包：Python 3.14 运行时、numpy、matplotlib、Pillow、**scipy**、
Tcl/Tk、VC++ 与 UCRT 运行库、matplotlib 的完整 `mpl-data`（含 40 个字体文件）。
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

# 只要一页多单元看板（316 单元 → 一张 dashboard.png + dashboard_summary.csv）
分布报表生成器.exe -i D:\data\units_csv -o D:\data\dist_out --dashboard-only --lsl 40 --usl 65

# 单单元 SPC 控制图（I-MR + CUSUM + EWMA + Nelson 判异 → {name}_spc.png）
分布报表生成器.exe -i X1_Y1.csv --spc -o X1_Y1_dist.png --lsl 40 --usl 65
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
| `--dashboard` | 批量处理结束后追加一页多单元看板 `dashboard.png` 与 `dashboard_summary.csv`（详见第四·五节） |
| `--dashboard-only` | 只生成多单元看板，跳过每个单元的单图与 `summary.csv` |
| `--spc` | 为每个输入 CSV 追加一页 SPC 控制图 `{name}_spc.png`（详见第四·六节） |
| `--title` | 自定义图表标题 |
| `--extras` | 扩展报表项，逗号分隔：`boxplot,cdf,probability,ad_p,ppk,tolerance,fit_all,all`；**默认全部开启**，`none` 关闭（详见第四节末） |
| `--no-extras` | 关闭全部扩展项，回到经典 3 图型（不需要 scipy） |

退出码：`0` 成功，`2` 输入路径不存在 / 没有找到 CSV / 参数非法。
命令行模式下出错只返回退出码，不弹窗，不会卡住批处理脚本。

---

## 四、图里有什么

- **直方图** — 叠加正态曲线、Mean / Median 竖线、LSL / USL 规格线
- **Normal Quantile Plot** — 散点 + 最小二乘拟合线，附拟合方程与 R²，
  规格限以水平线标出（尾部偏离一眼可见）
- **Outlier Box Plot** — Tukey 1.5×IQR 离群值箱线图，标题标出离群点数
- **Empirical CDF** — 经验 CDF 阶梯线 + 正态拟合 CDF + 规格线
- **Probability Plot** — 对 AICc 最优分布的概率图：数据点 + 拟合分位数直线 +
  95% 置信带 + 规格线；横轴是标准正态分位、刻度按百分位标注（1% / 5% /
  10% / 25% / 50% / 75% / 90% / 95% / 99%），下方附标准化残差带（±2 参考线）。
  样本为常数等退化情形画占位说明，不画残缺坐标轴
- **Quantiles** — minimum / 0.5% / 2.5% / 10% / 25% / 50% / 75% / 90% /
  97.5% / 99.5% / maximum
- **Summary Statistics** — N、Mean、Std Dev、Std Err、95% CI、Variance、
  CV%、Skewness、Kurtosis、Min/Max，以及 Cp / Cpk
- **Assessment** — 5 行细分判定：`Cpk Rating`、`Normality (R²)`、
  `Skewness`、`Kurtosis`、`QQ Tail`（规则见第六节）
- **Extended Statistics** — Anderson-Darling A²、AD p 值、Pp / Ppk（整体 σ 口径）、
  95%/99% 容差区间（正态**精确**因子 + 非参数 [min, max] 及其实际置信度）、
  概率图拟合的 Mean / Std Dev 与其 95% CI、`Best Fit (AICc)`、`-2LogLike`、
  AICc 以及其余分布按 AICc 升序的对照行（JMP「Fit All」口径）+ Weibull α / β

> **图片内所有文字均为英文**（标题、坐标轴、图例、分位数表、统计表、
> 判定结论、页脚），便于直接放进英文报告或 PPT。GUI 操作界面仍为中文。
> 注意：`--title` 自定义标题会原样输出，若填中文则图中会出现中文；
> 同理，`UNIT` 来自 CSV 里的 `UNIT #` 列，一般也是英文编号。

批量输出的 `summary.csv`（UTF-8 BOM，Excel 直接打开）含每个 UNIT 的全部
统计量与 Cpk，排序一下就能找出最差的单元。

### 扩展报表项（Phase 1，默认全开）

7 项扩展能力**默认全部启用**：图型开关 3 个（箱线图 / CDF / 概率图），
表格行开关 4 个（AD / Pp·Ppk / 容差区间 / Fit All）。启用后左侧图区自动排布
（≤4 张图单列堆叠；≥5 张自动双栏，奇数时最后一张跨列——概率图带残差带，
正好占满整行），右侧表格追加 `Extended Statistics` 区块。按需精简或回退：

| 开关 | 类型 | 内容 |
|---|---|---|
| `boxplot` | 图型 | 离群值箱线图（Tukey 1.5×IQR，标题标出离群点数量） |
| `cdf` | 图型 | 经验 CDF 阶梯线 + 正态拟合 CDF + 规格线 |
| `probability` | 图型 | 概率图（AICc 最优分布 + 95% 置信带 + 标准化残差带） |
| `ad_p` | 表格行 | Anderson-Darling A² 与 AD p 值 |
| `ppk` | 表格行 | Pp / Ppk（整体 σ 口径；无规格限时不出这两行，与 Cp/Cpk 同规则） |
| `tolerance` | 表格行 | 95%/99% 双侧容差区间：正态**精确**因子区间 + k 因子 + 非参数 [min, max]（行内标出实际达到的置信度） |
| `fit_all` | 表格行 | 概率图 Mean / Std Dev + 95% CI、`Best Fit (AICc)`、`-2LogLike`、AICc、其余分布 AICc 升序、Weibull α / β |

> 开关名与图型名故意解耦：`probability` 是**图**，`fit_all` 才是那批**行**
> （内部行特性名为 `prob_fit` / `fit_compare`）。概率图与 `fit_all` 行共用同一份
> MLE 结果（fit / plot 双 memo），所以默认全开只多算一次拟合。

```
# 默认即全部开启，无需加参数
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65

# 只保留部分
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65 --extras boxplot,ppk

# 只要概率图
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65 --extras probability

# 回到经典 3 图型（与 Phase 1 之前的 PNG 逐字节一致）
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65 --no-extras
python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65 --extras none
```

GUI 的「扩展报表：箱线图 / CDF / 概率图 / 容差区间 / Fit All」复选框默认勾选（单项开关
只在 CLI 提供），设置会被记住；取消勾选等价于 `--no-extras`。

- **需要 scipy**：扩展项通过 `pmj/stats/inference.py` 懒加载，源码环境需装
  `requirements.txt`；**交付 exe 已内置 scipy**。若环境里没有 scipy，
  `render()` 会自动回退到经典 3 图型并在 stderr 打印提示，不会崩溃。
- **AD p 值口径**：scipy 表插值 p 值（上限 0.15），**不等于** JMP/Minitab 的
  Stephens 解析 p 值；以 A² 统计量为权威，详见 `tests/golden/manifest.json`。
- **Pp/Ppk 口径**：整体 σ，与报表现有 Cp/Cpk 的 σ 定义不同，不要直接比较数值。
- **容差区间口径**：正态区间用**精确双侧因子** k —— Odeh-Owen 积分方程
  `γ(k) = ∫φ(u)·χ²sf(df·d*(u)²/k², df) du = conf` 的数值根
  （400 点 Gauss-Legendre 求积 + Brent 求根，`d*(u)` 解
  `Φ(s+d)−Φ(s−d)=p` 并缓存），**不是** Howe / Wald-Wolfowitz 闭式近似。
  已对公开 Odeh-Owen 精确因子表 57 点（n=5..1000，p=0.90/0.95/0.99，
  conf=0.95/0.99）逐一吻合到表格舍入，并经独立蒙特卡洛确证
  （`tests/test_inference.py`）。Howe 近似只在代码里保留为 `k_howe` 作对照：
  在报告工况点 (n=156, p=0.99, conf=0.95) 它**反保守**——实际置信度
  0.9496 < 名义 0.95，这正是 2026-12-01 切换到精确解的原因
  （`manifest.decisions['tolerance_exact_odeh_owen']`）。非参数区间是分布无关的
  [min, max]，其置信度 `1 - n·p^(n-1) + (n-1)·p^n` 随 n 增长很慢
  （99% 覆盖需 n≈630 才达 95% 置信），所以行内直接标出实际置信度，
  避免小样本下被误读为 95%。精确因子解的是「双侧正态容差因子」的数学定义，
  与 JMP 的报表实现无对照，**不宣称 JMP 对标**。
- **概率图置信带口径**：delta 法 `se(Q(p)) = √(gᵀΣg)`，Σ 取数值观测 Fisher
  信息（BFGS 数值 Hessian）之逆，**只含参数不确定性**，不含 JMP 置信带里的
  次序统计量项 `p(1-p)/n`，因此比 JMP 略窄。这是自研口径，**不是 JMP 对标值**。
- **双回归基线**：`tests/verify_png_baseline.py` 同时锁定默认（26 张）与
  classic（26 张）两套 PNG 的 sha256；classic 一套与 Phase 1 之前逐字节一致。
  默认效果见示例图 `out/normal_n156_extras.png`。
- **性能**：7 项默认全开时单张约 **2.2 s**，`--no-extras` 约 **1.0 s**
  （normal_n156、非复用 figure、本机 4 次取均值）。概率图与 Fit All 行共用同一份
  MLE memo，因此相对旧的 4 项版本只增加一次数值 Hessian，而不是两次完整拟合。

---

## 四·五、多单元看板（Phase 2A，`--dashboard` / `--dashboard-only`）

批量目录（例如 `units_csv` 的 316 个 `X{m}_Y{n}` 单元）跑完后追加一页式看板
`dashboard.png` 与逐单元明细 `dashboard_summary.csv`。看板把「翻 316 张图找异常」
压成「看一张图」，图内文字全英文：

- **顶部指标条** — 单元数、观测数、总体均值、平均 Std Dev、Cpk 范围与中位数、
  超限单元数与超限观测数、规格限
- **Cpk 排序条形图** — 最差单元在顶部，标出 1.0 / 1.33 / 1.67 三条评级阈值线；
  单元名按面板高度自动抽稀标注（几百条全标会糊成一团，最差单元由右下表格点名）
- **单元 Cpk mosaic 地图** — 按 CSV 里的物理 X/Y 位置还原阵列，颜色对应 Cpk 评级；
  缺件位置用更深的灰、与「在规格内」明确区分；最差单元打 × 定位
- **超限 mosaic** — 同布局按超限数量红色渐变；缺件 / 在规格 / 超限三态可分辨
- **Cpk 分布直方图** + **均值 ±1 Std Dev 区间图**（按均值排序，看批次漂移）
- **最差 12 单元表** — Unit / Cpk / Mean / StdDev / 超限数，直接是处置清单

口径要点：

- `Cpk` 分级阈值与单单元报表的 Assessment 判定用同一组 1.0 / 1.33 / 1.67，颜色
  与文字判定不会互相矛盾。
- Cpk 无法计算（Std Dev ≤ 0）的单元视为「未知」，排序时一律排在最后，不会冒充
  「最差单元」误导处置。
- mosaic 坐标优先取文件名 `X{m}_Y{n}`，文件名不含时回退到 CSV 的 `X` / `Y` 列。
- 不传 `--lsl/--usl` 时看板仍出，但 Cp/Cpk 与超限列留空并显示英文说明。
- 这是**独立的新渲染路径**，不读取也不改动单单元报表与 `summary.csv` 的任何基线。

```
# 边出每张单图边追加看板
分布报表生成器.exe -i units_csv -o dist_out --batch --dashboard --lsl 40 --usl 65
# 只要看板
分布报表生成器.exe -i units_csv -o dist_out --dashboard-only --lsl 40 --usl 65
```

`units_csv` 316 单元的实际输出示例（最差单元 X8_Y6 已打 × 定位）：

![多单元看板示例](out/dashboard_units_example.png)

---

## 四·六、SPC 控制图（Phase 2B，`--spc`）

给单个（或批量每个）CSV 追加一页 SPC 控制图 `{name}_spc.png`，图内文字全英文：

- **Individuals（I）图** — 单值序列 + 三条限：`CL = 均值`、
  `UCL/LCL = 均值 ± 3·σ_within`，其中 **σ_within = MR̄ / d2(2)**（d2(2)=1.128）。
  Nelson 判异点用红色空心圈标注，标题下方汇总命中点数与规则号
- **Moving Range（MR）图** — 移动极差 + `UCL = D4(2)·MR̄ = 3.267·MR̄`、`CL = MR̄`
- **CUSUM 图** — 双侧表格型 CUSUM（标准建议 `k=0.5σ`、`h=4σ`），以 σ_within 标准化，
  越决策限的点打红圈，判定「小漂移」比 Shewhart 更灵敏
- **EWMA 图** — `λ=0.2`、`L=2.7`，采用**精确随时间收紧**的方差因子
  `σ·√(λ/(2-λ)·(1-(1-λ)^{2i}))`（不是直接套用稳态极限，避免前若干点被过控）

口径与验证：

- **I-MR 的 σ_within 与限值与 scipy 权威参考实现一致**：表值 d2(2)=1.128 对
  scipy 数值积分 1.1283791671 相对偏差约 3.4e-4（业界惯例的表值取整），其余量逐位一致
  （`tests/test_spc.py::test_imr_matches_scipy_reference` 锁定）。
- 控制图常数为 **ASTM E2587 / Montgomery 表值**（n=2..10），`tests/test_spc.py`
  既对表逐值、也用内部恒等式（`A2 = 3/(d2·√n)`）交叉校验。
- **Nelson 8 条判异**（1984 原版）逐条构造命中序列断言精确落点，受控序列零命中；
  命中点若同时触发多条规则，数据层保留完整归因（图上按最强规则红圈）。
- 与看板同为**独立新渲染路径**，不读取也不改动单单元报表与 `summary.csv` 的任何基线。

```
# 单单元
分布报表生成器.exe -i X1_Y1.csv --spc -o X1_Y1_dist.png --lsl 40 --usl 65
# 批量：每出一张单图顺带出一张 SPC
分布报表生成器.exe -i units_csv -o dist_out --batch --spc --lsl 40 --usl 65
```

真实最差单元 X8_Y6 的实际输出（I 图 3 个判异点、触发 R1/R2）：

![SPC 控制图示例](out/spc_unit_example.png)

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

**运行时**依赖：`numpy`、`matplotlib`、`tkinter`（Python 自带）、`Pillow`、
**`scipy>=1.17`**（见 `requirements.txt`）。交付的 exe 已内置 scipy，
不打包 pandas / statsmodels。t 分布分位数与 CDF 仍在
`pmj/stats/distributions.py` 内零依赖实现，与 `scipy.stats.t` 的偏差 < 1e-10
（黄金对照集实测）；scipy 只服务于 7 项扩展报表项。

**开发 / 验证**依赖：`pytest`（见 `requirements-dev.txt`，已含运行时集合）。
Phase 1 扩展统计通过 `pmj/stats/inference.py` 门面调用 scipy：它用
`importlib` 按名字懒加载 `pmj.stats.scipy_ref`，所以 `import jmp_dist` 的
import 链完全不碰 scipy。没有 scipy 时 `render()` 自动回退经典报表，
直接调用 inference API 则抛出带安装指引的 `RuntimeError`。
`--no-extras` 路径不需要 scipy，输出与 Phase 1 之前逐字节一致。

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
| `pmj/stats/scipy_ref.py` | scipy 权威参考实现（开发 / 验证 + Phase 1 后端；含 scipy 构建时打进 exe，默认即是） |
| `pmj/stats/inference.py` | **Phase 1 运行时后端门面**：scipy 可用性检测、AD/Shapiro、Fit All+AICc、Pp/Ppk/Cpm/DPMO、容差与预测区间、单样本 t / Grubbs、I-MR 控制限；默认报表已接入，scipy 只在 `render()` 阶段懒加载 |
| `pmj/plots/registry.py` | 图型注册表 `PLOTS`、`@register`、`PlotContext` |
| `pmj/plots/distribution.py` | 现有 3 个图型：`histogram` / `normal_quantile` / `stats_panel` |
| `pmj/reports/layout.py` | `Report` / `Cell` / `GridSpecDef` / `render` 组合器 |
| `pmj/reports/rows.py` | 表格行内容生成（与排版分离） |
| `pmj/reports/distribution.py` | `DIST_REPORT` 定义 + `build_figure` 兼容包装 |
| `pmj/stats/aggregate.py` | **Phase 2A 多单元聚合核心**：`load_units` / `UnitRecord`（Cpk、超限数、mosaic 坐标）、`rank` / `grid` / `summarize`；零依赖（仅 numpy） |
| `pmj/reports/dashboard.py` | **Phase 2A 一页式多单元看板**：`build_dashboard` / `generate_dashboard`，独立渲染路径，不触碰单单元基线 |
| `pmj/stats/spc.py` | **Phase 2B SPC 引擎**：控制图常数表（d2/c4/A2/A3/D3/D4/B3/B4，n=2..10，ASTM 表值）、I-MR / Xbar-R / Xbar-S / P / NP / C / U / CUSUM / EWMA 计算、Nelson 8 条判异；纯函数、零依赖（仅 numpy），不 import matplotlib/scipy |
| `pmj/reports/spc_report.py` | **Phase 2B 单单元 SPC 一页**：I-MR + CUSUM + EWMA 四面板、判异红圈，`build_spc` / `generate_spc`，独立渲染路径 |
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

`Report.toggles` 已接入 7 项扩展能力（默认全开），启用时左侧图区由
`_extras_grid()` / `_extras_cells()` 动态排布（单列堆叠或双栏 + 奇数尾跨列，
跨列只覆盖图区、不侵入统计面板列）；classic 路径仍走原来的 2×2 布局代码，
一字未改。统计面板的行数由 `build_report_lines()` 决定，超出的扩展区块用
小一号字号排布，保证 `Extended Statistics` 在 1080p 下仍有可读行距。

窄单元（单元宽度 < 图宽 45%，即双栏布局）里直方图图例改为放进坐标区顶部
留白内（3 列、半透明白底），标题独占上方一行；判定用**单元占图宽的比例**
而非绝对尺寸，因此所有尺寸的经典宽单元走原分支、PNG 保持逐字节一致。

重新打包 exe（需要 `app.ico` 与 `file_version_info.txt` 同在本目录）：

```
python -m PyInstaller jmp_dist.spec --noconfirm       # 交付版（默认含 scipy）
PMJ_WITH_SCIPY=0 python -m PyInstaller jmp_dist.spec --noconfirm
                                                      # 经典版（40 MB，无需 scipy）
```

spec 用 `collect_submodules("pmj")` 显式收集全部子模块，确保注册表里的
图型模块被打进 frozen 包；含 scipy 时还会收集 `scipy_ref` 与全部 scipy
子模块，并从 `excludes` 移除 scipy。产物是
`dist/分布报表生成器.exe`（约 76 MB，单文件、窗口程序、带图标与版本信息）。
`PMJ_WITH_SCIPY=0` 构建的经典版在运行期自动回退到 3 图型报表。
注意：scipy 1.18 的 `array_api_compat` 会触发 `numpy.f2py` 懒加载，
所以 `numpy.f2py` / `numpy.tests` **只在经典版构建里排除**，含 scipy 的
交付构建必须保留它们，否则 `from scipy import stats` 会在 frozen 环境中失败。

**2026-11-27 实测**（纯净环境：清空 PYTHON/CONDA/MPL/TCL 变量，PATH 仅
System32，新 USERPROFILE；单文件 CLI 出图计时）：

| 构建 | exe 体积 | 首次启动 | classic 出图 PNG sha256 |
|---|---:|---:|---|
| 经典版（40 MB，Phase 0 交付） | 40.0 MB | 21.8 s | `95a7985a…` |
| **含 scipy 版（当前交付）** | **75.7 MB**（79,423,925 字节） | **26.6 s** | `95a7985a…`（**完全一致**） |

增量约 **+35.7 MB / +4.8 s**，明显低于早期预估的 90~120 MB / 20~40 s。
PYZ 中确认含 1960 个 scipy 模块条目。两版在 `--no-extras` 下出图逐字节一致；
旧版 40 MB exe 已归档在 `dist/_archive/`（不入 git）。

**v1.2.0.0 重建实测（2026-11-30，Phase 1 报表收尾）**：exe **75.8 MB**
（79,476,134 字节，比 v1.1 多约 52 KB，来自概率图与 Fit All 行代码），
CLI 出图 24.3 s；默认与 `--no-extras` 两条路径产出的 PNG 分别与
`png_baseline.json` / `png_baseline_classic.json` 中 `normal_n156` 的
sha256 **逐字节一致**，`--extras probability,fit_all` 子集与非法参数
（rc=2 + 可用项提示）均正常，未生成错误日志。

**v1.3.0.0 重建实测（2026-11-30，Phase 1 容差区间收尾）**：加入第 7 项
`tolerance` 后重建，exe **75.8 MB**（79,479,346 字节，比 v1.2 多 3,212 字节），
构建 109 s。实机验证：默认出图 sha256
`4024534d…82cb`、`--no-extras` 出图 `85b722f0…301c`，与当时两套源码基线的
`normal_n156` **逐字节一致**；`--extras tolerance` 单开关只追加三行容差区间
（裁剪图复核）；非法 `--extras nope` rc=2 并提示 7 个可用名 + `all` / `none`；
未生成 `jmp_dist_error.log`。
（这两个 sha256 是 **Type 7 时期**的历史值，分位数口径切换后已失效，见下。）

**v1.3.1.0 重建实测（2026-11-30，分位数切 Type 6）**：口径变化会改变交付输出
（分位数表、分位数箱线图与 Tukey 围栏），因此必须重打包。先归档
v1.3.0.0 → `dist/_archive/分布报表生成器_v1.3.0.0_type7.exe`，再
`python -m PyInstaller jmp_dist.spec --noconfirm` 重建，构建约 151 s，
exe **75.8 MB**（79,480,087 字节）。实机验证 `normal_n156` 与 `with_outliers`
两个 case：exe 出图、源码内 `process_one()` 出图、`png_baseline.json`
三者 **sha256 完全一致**（`debe0b96…38977` / `f77a2f43…`）。
exe 版本资源 `FileVersion` / `ProductVersion` = **1.3.1.0**。交付版默认启用
**7 项**扩展报表（与 v1.3 相同，本次只改统计口径，未增删功能）。

**v1.4.0.0 重建实测（2026-12-01，容差因子切精确解）**：容差报表行的数值与
标签变化（Howe → Exact），必须重打包。归档 v1.3.1.0 →
`dist/_archive/分布报表生成器_v1.3.1.0_type6_howe.exe`，重建约 86 s，
exe **75.8 MB**（79,483,319 字节）。实机验证：全部 26 个基线 case 用 exe
出图，default 与 `--no-extras` 两套均与源码基线
`png_baseline.json` / `png_baseline_classic.json` **逐字节一致**
（`normal_n156` default `6b0d88b4…c14474`）；非法 `--extras bogus`
rc=2 并提示可用项；未生成 `jmp_dist_error.log`。exe 版本资源
`FileVersion` / `ProductVersion` = **1.4.0.0**。功能集合不变（仍 7 项
默认全开），本次只改容差因子的统计口径。

**v1.5.0.0 重建实测（2026-12-01，新增多单元看板）**：交付能力增加
`--dashboard` / `--dashboard-only`（`pmj/stats/aggregate.py` +
`pmj/reports/dashboard.py`，见第四·五节），重打包。归档 v1.4.0.0 →
`dist/_archive/分布报表生成器_v1.4.0.0_tol_exact.exe`，重建约 99 s，
exe **75.8 MB**（79,506,171 字节）。实机验证：`normal_n156` 用 exe 出的
default 与 `--no-extras` 图与两套源码基线**逐字节一致**（default
`6b0d88b4…c14474`、classic `3993aba8…bf13`）—— 单单元报表零回归；
`--dashboard-only` 在 316 单元目录上 rc=0，产出 `dashboard.png` +
`dashboard_summary.csv`（最差单元 X8_Y6 居首，Cpk 0.584）；无
`jmp_dist_error.log`。版本资源 = **1.5.0.0**。

**v1.6.0.0 重建实测（2026-12-01，新增 SPC 控制图）**：交付能力增加
`--spc`（`pmj/stats/spc.py` 零依赖引擎 + `pmj/reports/spc_report.py`，见
第四·六节），重打包。归档 v1.5.0.0 →
`dist/_archive/分布报表生成器_v1.5.0.0_dash.exe`，重建约 96 s，
exe **75.8 MB**（79,526,823 字节）。实机验证：`normal_n156`（带
`--lsl 40 --usl 65`）用 exe 出的 default 与 `--no-extras` 图与两套源码基线
**逐字节一致**（default `6b0d88b4…c14474`、classic `3993aba8…dbf13`）——
单单元报表零回归；`--spc` 用 exe 产出的 `normal_n156_spc.png` 与源码渲染
（同 name）**逐字节一致**（`319b69a6…`），证明冻结 bundle 内 `spc` 模块可
import 且即最终源码；无 `jmp_dist_error.log`。版本资源 = **1.6.0.0**。

**回归基准**：`tests/baseline_summary.csv` 是 316 个真实单元的全字段汇总，
由 `tests/generate_baseline_summary.py` 可复现生成（改统计口径后用它
`--expect-only <允许变化的列> --write`，把「重生成」变成可断言的动作而不是手改）。
Phase 0 验收时，重构后的 316 张 PNG 与重构前逐张 sha256 一致。
2026-11-30 因 Type 6 重生成：仅 Q1 / Q3 变化，其余 12 列逐字节不变。

### 黄金对照数据集（Phase 1 准备，2026-11-27）

| 文件 | 用途 |
|---|---|
| `tests/golden/generate_golden.py` | 固定种子生成 20 个 case（17 合成 + 3 真实快照）→ `cases/*.csv` / `expected/*.json` / `manifest.json` |
| `pmj/stats/scipy_ref.py` | 用 scipy 独立推导权威值：t 分布、正态分位、G1/G2、QQ、Shapiro/AD、5 分布 MLE+AICc、Pp/Ppk/DPMO/Cpm、I-MR 与 c4/d2 常数 |
| `tests/golden/verify_golden.py` | 现有实现 vs 黄金值逐字段 diff，**不需要 scipy**；支持 `--case` / `--strict`，输出 `verification_report.json` |
| `tests/jmp_ref/` | **真实 JMP Pro 16.1.0 无头取数管线**：`norm/*.csv`（与黄金集逐值一致的输入）→ `jsl/*.jsl`（每 case 独立进程）→ `jmpout/` + `kurt/` → `build_jmp_reference.py` 合并成 `jmp_reference.json`，由 `generate_golden.py` 嵌入 `expected/*.json['jmp_reference']` |
| `tests/test_golden.py` | 现有核心的 pytest 回归入口 + 真实 JMP 列级对照 + reference 完整性守护 |

形态覆盖：正态基线 / N=8 / N=3、左右偏、重尾轻尾、双峰、离群、全同值、
近常量、低 Cpk 均值偏移、规格限在轴外、单侧与无规格限、
BOM+分号+空值+空行+无表头容错，以及 3 个真实单元快照
（`X1_Y1` / `X8_Y6` / `X10_Y1`）。

权威等级在 `manifest.json` 里分层：`JMP_VERIFIED`（真实 JMP 16 已验证）、
`SCIPY_AUTHORITATIVE`（可独立复算）、
`CONVENTION_SNAPSHOT`（FD 分箱，口径约定）、
`IMPLEMENTATION_SNAPSHOT`（Assessment 判定文本，防回归）。

**JMP 对标进度（2026-11-30）**：列级量 —— `n` / 均值 / 标准差 / 最小 / 最大 /
中位数 / 偏度 / 峰度 + 11 个报表分位数，共 **20 case × 19 = 380 个字段** ——
已用本机授权 **JMP Pro 16.1.0** 无头批处理逐 case 取数填入
`expected/*.json['jmp_reference']`，其中 **376 个严格一致**，剩余 4 个是既有
`KNOWN_BOUNDARY`（`normal_tiny_n3` 的 n<5 口径、`near_constant` 方差 ~1e-12
导致的 ~6e-8 浮点噪声），**没有新增分歧**。
仍为 `null`、仍不能声称对标的是：**Minitab 全部数值**，以及 **平台级 JMP 数值**
（N Items、−2LogLikelihood、AIC/AICc/BIC、拟合分布参数、Ppk、能力直方图）——
JMP 命令行模式不渲染报表，这些值所在的报表对象模型读不到（详见 ROADMAP
§11 第五阶段）。

**分位数口径（2026-11-30 已拍板，见 `manifest.json.decisions.quantile_type6`）**：
全项目 **Type 7（numpy 默认 `linear`）→ Type 6（Weibull，绘图位置 k/(n+1)）**。
依据是真实 JMP 16 输出：`normal_n156` 的 11 个报表百分位（含 0%/100% 边界）
与 `numpy percentile(method="weibull")` 全部吻合到约 1e-14，而 Type 7 连 0.5%
都不同；Minitab 同用 Type 6。入口是 `descriptives.pctile()`，描述统计的
Q1/Q3、分位数表、FD 分箱、箱线图 Tukey 围栏全部继承。**代价**：3 个 case 的
FD 分箱数 −1、箱线图围栏随 IQR 变，default 与 classic 两套 PNG 基线合法重刷。

**口径决策（2026-11-27 已拍板，见 `manifest.json` 的 `decisions`）**：
n<5 的 G1/G2 **保持现有零依赖核心口径，不改统计核心、不改任何已验收输出**。
n≥5 用取样校正 G1/G2（与 scipy/JMP 一致）；n=4 skew 校正、kurt 用原始 g2；
n=3 两者都用原始 g1/g2；n≤2 为 NaN。理由：316 个真实单元 n=156 不受影响，
`baseline_summary.csv` 与 316 张 PNG 的 sha256 是已验收基线；且 n<5 的
偏度/峰度无统计意义，scipy 对 n≤4 的峰度直接返回 NaN。Phase 1 报表改造时
n<5 的这两行显示 `n/a (N<5)` —— 这是展示层规则。`verify_golden.py` 把该
差异标为 `KNOWN_BOUNDARY`（已接受的口径差异），`--strict` 仍可强制升级为失败。

当前结果：20 case / **5854 字段 → 18 PASS、2 已接受口径差异、0 FAIL**；
`--check` 20 case 逐字节可复现；`pytest tests/ -q` **66 passed**。
`tests/test_inference.py` 另把
`reference_only` 的目标值（AD/Shapiro、5 分布 MLE+AICc、Pp/Ppk/DPMO/Cpm、
I-MR 常数、t 分布、QQ）全部对上，证明 `pmj/stats/inference.py` 可作为
Phase 1 实现基准。

**316 单元回归基准（`tests/baseline_summary.csv`）** 已随 Type 6 重生成：
Q1 有 302 个单元、Q3 有 299 个单元变化（最大 0.29），**其余 12 列逐字节不变**
（N / Mean / StdDev / Min / Median / Max / CV% / Skew / Kurt / R2_Normal /
LSL / USL / Cp / Cpk）。该文件由 `tests/generate_baseline_summary.py` 可复现
生成，`--expect-only Q1,Q3` 会断言「只有这两列动了」，因此重生成不是手改。
Type 6 不动中位数与 Cp/Cpk（它们不依赖 Q1/Q3），受影响的是分位数表与
箱线图围栏。

```
python tests/golden/generate_golden.py --check   # 复现性自检（需 scipy）
python tests/golden/verify_golden.py            # 回归门禁（不需 scipy）
python tests/verify_png_baseline.py             # 双基线：默认 + classic 各 26 张 PNG（需 scipy）
python tests/generate_baseline_summary.py --expect-only Q1,Q3   # 316 单元基准
python -m pytest tests/ -q                      # 全量回归（66 项）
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
