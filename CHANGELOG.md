# 更新日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/),
版本遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [未发布]

### ILA 选轮次:现有判据的盲区,和一个可选的频谱判据(PA_DPD#5)
- **默认行为不变,现有数字逐位不动**(默认路径与 a9220d6 直接对比 240 次拟合,
  输出、`history`、保留轮次、目标增益全部逐位相同)。新增可选项
  `ILAPredistorter(keep_best_check="spectrum")`:NMSE 照旧比,同一轮观测再读
  一个量——输出邻道泄漏(取较差一侧,相对带内功率)——它比自己的最好值差超过
  `keep_best_tol_db` 也停。所以只会比默认判据停得更早或相同。
  `check_history` 给出每轮参与比较的读数;`save`/`load` 记住所选判据。
- 盲区(array_tx 报告,已复现,输出与 issue 逐字节一致):观测里有高于失真的
  底时,NMSE 被钉住,发散先出现在邻道上。ReferencePA drive 0.14、0.04 rad
  慢相位噪声(底 -28 dB)、80 MHz 256-QAM:四轮 NMSE -27.88/-27.93/-27.86/
  -27.70,ACLR -47.41/-47.69/-46.15/-43.77;上界 4 时默认判据走到头,ACLR
  比最好的一轮差 3.91 dB;新判据停在第 2 轮。**这个"底"不一定是噪声**:
  预失真器太小时自己的残差同样把 NMSE 钉住(5 系数无记忆 GMP、无噪声、
  drive 0.16-0.20:留下的第 2 轮 ACLR 比第 1 轮差 0.8-3.6 dB)。
- 盲区的边界(1360 条跑满 6 轮的轨迹:两种 PA、80-320 MHz、慢相位噪声与
  白噪声、-20…-50 dB、每轮重抽与固定、5 个种子;另有 1500 条覆盖过采样、
  捕获长度与其他预失真模型):drive 0.12 无;0.14 噪声底 ≥ -40 dB 且上界
  > 2 才出现;**0.16 噪声底 ≥ -28 dB 时默认上界 2 就在盲区里**(相位噪声
  下第 2 轮被留下,ACLR 比第 1 轮差 2.5-5.7 dB);0.17 ≥ -24 dB;0.18
  ≥ -20 dB;0.20 相位噪声下无(白噪声 -20 dB 时 10 条里 8 条留第 2 轮,
  差约 1 dB)。
- **观测有噪声时不要把 `n_iterations` 提到 2 以上**:6 轮里最好的一轮平均
  只比前 2 轮里最好的好 0.01-0.15 dB,而留下的模型比最好一轮差 1 dB 以上
  (EVM 或 ACLR,无噪声 PA、留出波形)的比例,上界 2/3/4/6 依次为
  12%/23%/26%/28%(新判据 9%/15%/17%/20%)。
- 新判据不是全修好:对相位噪声这类带内噪声有效(606 条:上界 4 时 29% →
  12%;带噪输出自己的 ACLR 差 1 dB 以上 25% → 0);**对白噪声几乎无效**
  (702 条:23% → 22%,白噪声把邻道一起填平);只读第一邻道(8 倍过采样下,
  ACLR1 最好与 ACLR2 最好不是同一轮的占 24%)。邻道位置由 x 自己的频谱推出
  (99% 占用带宽 + 2.5% 保护),不加 fs/带宽参数;x 需 ≥ 2 倍过采样,否则
  `fit` 抛 `ValueError`。
- 评估过、没有采用的读数:带内误差作第三个读数(白噪声下 23% → 19%,但无
  噪声时在 54 条其他模型的轨迹里多改了 5 条的选择,其中抽头间隔配错的 GMP
  用 3.4-11.3 dB 的 ACLR 换 2.3-4.6 dB 的 EVM);带外误差与远邻道(无噪声时
  把"检查差 0.7 dB、验证更好"的情形改坏)。容差仍是 1 dB、两个读数共用。
- 完整数据与取舍见 `src/padpd/dpd/ila.py` 模块说明;回归测试在
  `tests/test_dpd.py`(issue 的复现脚本)。`fit_measured` 是单次反演,不经过
  选轮次,不受影响。
- 评估入库:`scripts/run_keep_best_study.py`(`run` 录 2862 条跑满的轨迹,
  4 核实测 66 分钟;`report` 逐节标明它支撑 `ila.py` 的哪一句;`shipped`
  用出货的 `fit` 跑 192 条无噪声对照)。`tests/test_keep_best_study.py` 钉住
  "离线套判据"与出货 `fit` 的决定一致。整理时更正了第一版写过头的三句:
  drive 0.20 的"无盲区"只对相位噪声成立;其他模型无噪声时"ACLR 每次更好"
  只在上界 ≤ 4 成立;其他模型带噪声时有 3 / 6 条一项好、一项差 > 1 dB。
  另有两个数字不准:2 倍过采样信号的邻道余量是 0.48-0.51(原写 0.46-0.49),
  泄漏读数的散布是 0.01-0.07 dB(原写 0.03-0.07)。结论与判据不变。

### ILA 迭代按观测保留最好的一次
- `ILAPredistorter.fit` 默认每轮在 PA 上量一次误差(pa(dpd(x)) 对 G·x 的
  NMSE);某轮比最好的一轮差超过 `keep_best_tol_db`(1 dB)即停，保留之前
  的一轮，否则保留最新一轮。容差是因为训练信号上的检查在 1 dB 内排不准
  验证 EVM(320 MHz/4096-QAM 10 符号：第 2 轮检查差 0.7 dB,验证却好
  1.2 dB)。饱和附近第二轮会发散：
  ReferencePA、80 MHz 256-QAM,drive 0.18 时 EVM 由 -28.7 dB(固定 2 轮)
  回到 -38.3 dB,drive 0.22 由 -11.2 回到 -24.6。默认 drive 0.14 仍保留第 2
  轮，结果逐位不变(-67.2 dB)。
- 代价是比 `n_iterations` 多一次 PA 调用;`n_iterations` 变成上限。
  `keep_best=False` 恢复原来的固定轮数。拟合后 `history` 给出每轮观测
  误差,`best_iteration` 给出保留的是第几轮。
- 已发表数字同步(README、docs/00、docs/05、手册 zh/en,旧值留更正说明):
  drive 0.18 无 CFR 由 -27.7 dB / FAIL 变为 -37.7 dB / -40.6 dBc / PASS,
  "CFR 是深压缩前提"的结论撤回(CFR 的价值在带外);联合设计墙边 EVM 改善
  3-4 dB,墙不动;320 MHz 基线脚本默认配置 -50.4 → -58.0 dB。
- 扫 drive 后再更正(0.16-0.21):"CFR 只换带外、带内不变"只在 0.18 成立，
  那是有/无 CFR 带内 EVM 的交叉点;浅于它 CFR 的削峰地板(约 -37.6 dB)拖累
  带内，深于它 CFR 带内也更好，且 Mask 可通过的 drive 由 0.18 推到 0.20。
  联合设计按 0.005 加密：可行边界在 0.18-0.185,EVM 平滑下降，突变的是 DPD
  代价;细网格联合最优 0.18 / 34.8% PAE。
- 同时更正联合设计的 PAE:文档值出自旧代理 0.70·⟨|y|⟩/Vmax,现行
  `drain_efficiency`(功率加权)读 33.3%(0.17)/ 43.4%(0.24)。

### PA 记忆按时间定义、级联 PA(PA_DPD#4)
- `ReferencePA(fs=, fir_fs=)`:匹配网络 FIR 的抽头按 `fs / fir_fs` 个
  样本间隔放置，记忆跨度以秒固定;不给时逐位不变。非整数比报错。
  `DriftingReferencePA`、`ThermalReferencePA` 同样支持。
- `MemoryPolynomialModel` / `GMPModel` 新参数 `tap_spacing`(默认 1,
  保存文件不变)。20 MHz × 4 信号、PA 抽头 12.5 ns 时，GMP-ILA 的 EVM
  从 -28.6 dB 到 -46.4 dB。这是 DPD 直接驱动 PA 的情形；DPD 与 PA 之间
  有逐样本记忆的基带低通时，等间隔基函数只能对上一种尺度，增益大部分
  消失(见 `docs/03_roadmap.md` 6.5.5 的补充)。**更正**:"大部分消失"出自
  混进 ILA 迭代发散的读数;排除后只在 PA 抽头隔 8-16 个样本时仍差 4-6 dB,
  隔 64 个样本时与逐样本 PA 只差 0.6 dB。**再更正**:"4-6 dB"是在 DPD
  崖上的单一回退点读的;按达到同一 EVM 所需的回退计，按秒定义的记忆代价
  是多退 0.5-2.3 dB,`tap_spacing` 仍是必要的。
- 新增 `CascadePA`:两级 PA 作为一个 `PAModel`,级间回退只改两级之间的
  电平，`stage_backoff_db` 给出每级回退。总小信号增益是两级之积(单个
  `ReferencePA` 约 1.2,来自 FIR 增益),不另做归一。

### 桌面工作台重做,Web 版退役
- **一套界面契约**:`gui_core/experiments.py` 为每个实验声明参数 schema
  (类型、范围、单位、分组、何时适用)、run/present 拆分、对项目 spec 的
  判定与运行记录;`gui_core/screens.py`、`chart_spec.py` 从 Android 适配层
  上移到 `gui_core`,桌面与 Android 共用(Android 输出逐字节不变)。
- **桌面版重写**(PySide6 + pyqtgraph):工作流导航;顶栏常驻当前数据源、
  模型数与可编辑的项目 Spec;一个模板渲染全部实验——判定卡(数值、限值、
  余量、通过/不通过、对照组)、可悬停读数与框选放大的图、来源(run 编号、
  参数、数据源);改参数后结果标为过期,"复现"填回参数;改 Spec 即重判,
  不重跑;语言与主题原地切换,结果不丢。所有页面在 1280 px 中英文下放得下
  (旧建模页需 1730/1930 px)。
- **工作区持久化**:数据源(以引用保存)、已拟合模型(带来源与 run)与
  Spec 保存在用户数据目录,重启后仍在。
- **结果比较**只比同一类运行,并列出取值不同的参数。
- **发射 Mask 余量**改为在模板拐点以外计算:原 `check_mask` 对任何信号
  都报 0.0 dB(PSD 按带内峰值归一化);默认 DPD 运行实际余量 +18.7 dB。
- **Streamlit Web 版退役**:`gui/`、`tests/test_gui_web.py`、`.streamlit/`
  删除;`[gui]` extra 改为桌面依赖的别名。
- **PySide6 6.12.0 在 Python 3.11 上不可用**:每次 `Signal.emit()` 少一个
  `True` 引用,几千次重绘后进程中止;Python < 3.12 限定 `pyside6<6.12`。

## [0.2.0] - 2026-09

Android app 从可行性 spike 走到真机可用,加上一层此前完全缺席的工程
保障:静态检查、覆盖率门槛、CI 权限与超时。

### Android app(新增)
- `android/` **Chaquopy 工程**:APK 里装真正的 CPython 3.10 + numpy +
  scipy,算的是同一份 `padpd` 与同一个 `gui_core` 服务层;界面 Compose,
  图表由 Kotlin 渲染器按 Python 发来的规格画。**全程离线,清单里零个
  `uses-permission`**;
- 桌面九个功能页全部移植,另加 14 种图表规格的画廊;
- **两套导航壳,构建时选**:`classic`(顶部横向栏)与 `drawer`(左侧
  抽屉,横滑开合,与桌面 Qt 的常驻左侧导航同形)。41 条设备测试共用
  一批 `nav:<id>` 标签,两套壳上都成立;
- **padpd 可编译出货**:`-PpadpdCompiled=true` 走 Cython 交叉编译成
  Android `.so`。它只把读算法的成本从「解压就能看」抬到「得反汇编」,
  不是授权校验也不是数据保护;
- 壳 × 形态 = **四个 release**,CI 一次全部装配。每个 APK 带一份
  `assets/padpd-build.json` 自报身份,构建 job 与设备 job 都断言一次
  ——Gradle 把这四个全叫 `app-release.apk`,重命名之前谁也不知道谁是谁;
- 体积:解释版 59,668,327 B,编译版 62,127,995 B(+2,459,668);
- **2026-08-25 编译版在 arm64 真机实测安装并可用**。模拟器全绿不等于
  那些 `.so` 在真设备上 import 得起来。

### 工程保障(新增)
- **ruff** 进 CI(配置在 `pyproject.toml`,版本 pin 死),跑在 3.10 上并
  附带 `compileall`——ruff 的 parser 不管 target-version 都按 PEP 701 收
  跨行 f-string,而 `scripts/` 没有任何测试 import;
- 首轮扫出并修掉:19 处并排数组 `zip()` 补 `strict=True`(静默截断会把
  某个分支的 LUT 增益配到别人的延迟上)、2 处错位一位的写法改
  `itertools.pairwise`、1 条从来没被读过的死测量、3 处 `subprocess.run`
  显式 `check=False`;
- **覆盖率门槛**进 `test-full`(唯一装全可选依赖的 lane):实测 **92.10%**
  (3960 条语句漏 313),门槛设 90 并按棘轮用,只许往上调;
- 六个 workflow 全部写明 `permissions`。`publish.yml` 原先只列 `id-token`,
  而 job 级 permissions 块是整体替换——checkout 拿不到读权限,那个
  workflow 从未跑过所以一直没暴露;
- 五个没有 `timeout-minutes` 的 job 补上;Nuitka(Windows runner 上最长
  90 分钟、按 2 倍计费)改为只在 `v*` tag 与手动触发时跑。

### 修复
- **虚拟热器件 `ThermalReferencePA` 每 128 个采样重启一次 FIR**,给一切
  用它测的数字压了一个 -35 dB 的非物理地板(块首 2-3 个采样出错,误差
  只随采样序号 mod 块长变)。改为整段线性滤波、只把非线性按块施加。
  受影响数字全部重测,旧数是下界:docs/05 热场景状态样条增益
  +10.2 → **+18.2 dB**,GUI 增益调制 +10.5 → **+17.4 dB**,完整源示例
  +8.5 → **+14.2 dB**。顺带推翻一条已有结论:迟滞比「估计器 2 倍偏差」
  (8 τ 窗读 0.51)其实是这个 bug,修后 0.999;
- `psd()` 没有下限,常包络输入会让 log10 取到 0 → `-inf`,进到绘图自适应
  和 Android 图表读的 float32 显示数组里;全零输入更是 0/0 = nan 且不
  告警。现按峰值下 -200 dB 取平(80 MHz OFDM 实测底噪 -136 dB,留 64 dB
  余量);
- 图表 fixture 的浮点比较改为规格 7 位有效数字 + 载荷按 `np.allclose`
  容差——跨机器 BLAS 不可逐位复现,此前在五个平台上一起红过。

### 文档
- 根 README 补上 Android 一节(此前只写了两个前端);
- 新增 16:9 中文平台总览页 `docs/pages/platform-overview.html`;
- `CONTRIBUTING.md` 新增「静态检查」一节,写清 E402/BLE001/B905 三条规则
  为什么是打开的。

### 已知限制(本版新增)
- GitHub Pages 未在仓库开启,`Docs` workflow 的 deploy job 因此 404 失败;
  构建站点的 build job 是绿的;
- ~~仓库默认分支仍是特性分支而非 `main`~~——已于 2026-10-03 改为 `main`。

## [0.1.0] - 2026-08

首个版本。从零到覆盖 WiFi 7(802.11be)PA 行为建模 → DPD → 定点部署
→ 联合设计的完整链路,并在三套公开实测数据上对标 OpenDPD。

### 波形与指标
- 802.11be 风格 OFDM 波形(20-320 MHz,16~4096-QAM)、CFR 削峰;
- 星座域 EVM、802.11 风格 ACLR、发射 Mask、AM-AM/AM-PM、CCDF;
- OpenDPD 兼容口径(谱域 EVM、ACLR_AVG)以便与论文横向对比。
  **两套口径数值不可混比**,GUI 按数据源自动选择并标注。

### PA 行为模型
- 经典:Saleh、Memory Polynomial、GMP、DDR-Volterra(+ OpenDPD ~500
  参数对标 preset);
- 神经:GRU / DGRU / TCN。**TCN-H16(464 参数)NMSE -34.9 dB,首次
  超过 GMP-510 的 -33.7**,且量化鲁棒性远超多项式;
- 分段样条族:SMP / SplineGMP / 状态条件化样条 / 跨工况系数调度器。
  同精度下运行时 MAC 降到 1/4~1/5(24 vs 112),条件数低 2-3 个量级;
- 虚拟 DUT:ReferencePA、漂移 PA、自热 PA(耗散功率→RC 热网络)、
  TX 前端(镜像 + LO 泄漏 + counter-IM3);
- HB/S21 导入装配 Wiener-Hammerstein,流片前即可预判 PA+DPD 能否过 spec。

### DPD
- ILA(经典 LS,合成源闭环迭代 / 实测数据驱动)、DLA(神经直接学习);
- 自适应在线 DPD:块 RLS / 白化 NLMS / APA。满漂移下领先冻结批处理
  **10.4 dB EVM**;
- 三个专用抵消环:QMC(镜像+LO 泄漏,精确预逆,三轮 **-88.5 dBc**)、
  观测去嵌(时延/CFO/相位漂移/RX IQ/纹波/RX-IM3)、DPD 快环。三环
  同时闭合在漂移 PA 上:原始环回 +33 dB(失效)→ 三环 **-35.1 dB**。

### 表征驱动的结构定档
- 双音扫音间距 → 记忆强度 → 记忆深度与交叉项;
- 增益调制阶跃辨识 → τ → 状态样条的 `state_alphas`。自热 DUT 上辨识
  4.9/29.1 µs(真值 5/30),状态样条比纯 SMP **+10.5 dB**。

### 部署
- 定点位宽扫描(bit-true)、神经 PTQ 与 QAT;
- 整数系数 JSON、参考向量 CSV、ONNX 导出(数值验证 max err ~1e-6);
- **RTL 生成器**:可综合 Verilog(GMP 复数 MAC 与 LUT 寻址+线性插值
  两条数据通路),iverilog 逐位验证 **0 错误**;
- LUT 提取 + 表深/位宽双轴扫描,LUT256 部署形态 EVM 零损失。

### 数据接口
- OpenDPD 数据集目录、Cadence Envelope CSV、MATLAB .mat、IQDataset .npz;
- 整数+分数延迟自动对齐;
- **完整实测源容器**:单 npz 承载五个可选采集组(突发/阶跃探针/旁路
  标定/衰减步进/多工况),各解锁一类能力;
- `scripts/pack_cadence_source.py` 从 Cadence 导出目录一键打包。

### 界面与文档
- 双版本 GUI(Streamlit Web + PySide6 桌面),9 页功能同构,共享服务层
  与实验注册表,中英文 + 深浅色切换;
- 内置双语用户手册(8 章)、`docs/` 七篇工程文档、三页自包含速览 HTML;
- Windows exe 打包(PyInstaller onedir + Nuitka onefile),云端 CI 构建。

### 记录在案的负结果

这些是本项目的资产,与正面结果同等重要:

- **多项式代理带外外推不可信**:APA 上 ACLR 读数可差 12 dB;DPD 评估
  必须用神经代理(换代理后与发表值 -38.80 逐位吻合);
- **线性参数模型不能用 SGD**:同一 GMP 用 SGD 训练 ACLR 差 9 dB 以上;
- **朴素对角预条件在 DPD 基上发散**:病态来自列间相关而非尺度,只调
  尺度不去相关的方法(含普通 LMS/NLMS)要么发散要么原地打转;
- **PA 后 C-IM3 的 DSP 抵消存在结构天花板 ~-35 dB**:五种线性 LS 架构
  止步 +2~3 dB,直接学习(精确梯度)证明瓶颈是预失真器结构而非算法
  ——抵消 conj(x)³ 会生成无穷高的相位谐波塔。**越过它属于混频器硬件**;
- **RX 纹波/IQ 与 RX-IM3 盲估原理上不可辨识**:前者与 PA 线性响应
  混叠(盲均衡会洗掉 PA 记忆),后者与 PA 立方近共线;必须用旁路标定
  与衰减步进两采集。

### 已知限制
- H16 神经 DPD 长训练未达 -47 dB 验收线(本环境 4 核 CPU 无 GPU,
  三次被容器回收),需 GPU 环境复跑;
- APA_200MHz 的 -43.5 dB PA NMSE 经系统排查判定为公开信息无法复现
  (不影响 DPD 结论);
- FPGA 上板、SDR/仪器在环、Spectre 在环联合设计需硬件/EDA;
- 双频段并发 CIM3 基础设施暂缓。

[未发布]: https://github.com/alexyudragonsword-collab/PA_DPD/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/alexyudragonsword-collab/PA_DPD/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/alexyudragonsword-collab/PA_DPD/releases/tag/v0.1.0
