# 5. 模型与算法速览

面向使用者的最小必要背景:每个模型/算法是什么、何时选它。推导与
实现细节见 `docs/00_overview.md` 与 `docs/04_neural.md`。

## 5.1 经典 PA 行为模型(LS 闭式解)

| 模型 | 特点 | 适用 |
|---|---|---|
| Saleh | 无记忆 AM-AM/AM-PM 解析式 | 教学、粗略仿真 |
| Memory Polynomial (MP) | 对角 Volterra,阶数×记忆 | 快速基线 |
| GMP | MP + 交叉滞后/超前项 | **黄金基线**,精度/成本均衡 |
| DDR-Volterra | 动态偏差约减,r 阶截断 | **DPD 基函数首选**(见 5.4) |

三个 OpenDPD 对标 preset:MP-500、GMP-510、DDR-140(数字为实参数量)。

**重要**:这类线性参数模型必须用最小二乘闭式解拟合,不要用 SGD——
同一 GMP 用 SGD 训练 ACLR 差 9 dB 以上(OpenDPD 与本工程双重实证)。
GUI 的"经典 (LS)"路径即闭式解。

![经典建模:实测 vs 预测 PSD](assets/qt_modeling.png)

## 5.2 神经 PA 模型(SGD 训练)

| backbone | 结构 | 特点 |
|---|---|---|
| GRU | 原始 IQ 序列输入 | 基线 RNN |
| DGRU | 6 通道特征(I,Q,幅度,幅度³,sin,cos)+ 前馈旁路 | OpenDPD 主力结构 |
| TCN | 逐点卷积 + 4 层空洞深度卷积(d=1/2/4/8) | 无递归,**定点/ASIC 最友好** |

实测数据上 TCN-H16(464 参数)NMSE -34.9 dB,首次超过 GMP-510 经典
基线;且量化鲁棒性远超多项式(见第 6 章)。

## 5.3 DPD 两条路线

- **ILA(间接学习)**:辨识 PA 的后逆(以 `y/G` 为输入、`x` 为目标做
  LS),把后逆搬到前级。经典、秒级、无需 torch。合成源可闭环迭代;
  实测数据用数据驱动版(`fit_measured`)。
- **DLA(直接学习)**:预失真器(神经)与**冻结的神经 PA 代理**级联,
  以 `G·x` 为目标端到端梯度训练。需要先拟合神经代理,但在真实 PA
  (多项式失效的 GaN 等)上显著更强。

![DPD 前后 PSD 与星座对比](assets/qt_dpd.png)

## 5.4 三条经过实证的选型法则

1. **DPD 评估必须用神经代理**:多项式代理带外外推失真,ACLR 读数可差
   12 dB(APA 实测);全局 NMSE 高不代表 ACLR 可信。
2. **建模准 ≠ DPD 好**:DDR 正向建模只追平 GMP,但作 DPD 基函数用
   55% 参数全面超越(GaN 上领先 8.5 dB)。选基函数直接评 DPD 后指标。
3. **迭代式 DPD 按观测选轮次**:饱和附近 ILA 的第 2 轮会发散，固定轮数
   会把它误判成"工作点不可线性化"。`ILAPredistorter` 默认保留观测最好
   的一轮(`keep_best`)。CFR 把可用工作点往深处推(Mask 可通过的 drive
   由 0.18 推到 0.20),但有约 -37.6 dB 的削峰地板：浅工作点上反而拖累带内
   EVM。该不该开 CFR,扫一段 drive 看交叉点，不要单点判断。
   (更正 2026-11-11:此前写"DPD 发散、CFR 换回可逆性、CFR + DPD 才能
   Mask PASS",已被推翻;其后一度写"CFR 只换带外、带内不变",那只在
   drive 0.18 这个交叉点成立，也已更正。)
   **观测带噪声时这个选择有盲区**(PA_DPD#5):选轮次比的是观测到的 NMSE,
   噪声底高于失真时各轮读数几乎一样，发散先出现在邻道上。drive 0.14、
   -28 dB 的慢相位噪声底、上界 4:四轮 NMSE 相差不到 0.25 dB,保留下来的
   却是 ACLR 最差的一轮(差 3.9 dB)。两条规矩：
   **(a) 观测有噪声时不要把 `n_iterations` 提到 2 以上**——多迭代平均
   只换来 0.01–0.15 dB,而留下的模型比最好一轮差 1 dB 以上的比例由 12%
   (上界 2)升到 26%(上界 4);**(b) drive 0.16–0.18 时默认的 2 轮也在
   盲区内**(0.16、噪声底 ≥ -28 dB:第 2 轮被留下,ACLR 比第 1 轮差
   2.5–5.7 dB)。此时用 `ILAPredistorter(keep_best_check="spectrum")`:NMSE
   照旧比，同一轮再读输出的邻道泄漏，它变差超过容差也停。它堵得住带内噪声
   (如 LO 相位噪声)和"预失真器太小"留下的盲区，**对白噪声几乎无效**
   (白噪声把邻道一起填平),只读第一邻道，且信号需至少 2 倍过采样。默认
   仍是 `"nmse"`。
   边界与全部数据见 `src/padpd/dpd/ila.py` 的模块说明；数字由
   `scripts/run_keep_best_study.py` 重算(`run` 录 2862 条轨迹，4 核约 1 小时；
   `report` 出表)。

## 5.5 指标口径

| 口径 | 指标 | 用途 |
|---|---|---|
| padpd 原生 | 星座域 EVM(解调后)、802.11 风格 ACLR、发射 Mask | 工程验收 |
| OpenDPD 兼容 | 谱域 EVM、ACLR_AVG(nperseg 分段 Welch) | 与论文横向对标 |

两套口径数值**不可混比**;GUI 按数据源自动选择并在结果中标注。

## 5.6 流片前:从电路仿真到 PA+DPD 预判

PA 还没流片时,电路仿真已能提供初步建模所需的一切:

| 仿真 | 提取 | 用途 |
|---|---|---|
| 谐波平衡扫功率 | AM-AM/AM-PM 表 | 静态非线性 |
| S 参数 / PSS+PAC | 输入/输出匹配 S21 | 线性记忆(FIR) |
| 包络瞬态 | 输入/输出 IQ 对 | 直接按第 4 章 Cadence CSV 导入 |

`padpd.pa.load_hb_pa` 把 AM-AM/AM-PM 表 + S21 表装配成
Wiener-Hammerstein 模型(FIR → 查表非线性 → FIR,超表输入饱和):

```python
from padpd.pa import load_hb_pa
pa = load_hb_pa("hb_amam.csv", "s21_in.csv", "s21_out.csv",
                fs=320e6, drive=0.14)   # 标准 PAModel,即插即用
```

`scripts/import_hb_pa.py --demo` 生成示例 CSV 并跑通完整预测链——
demo 结果:GMP 拟合导入 PA 达 NMSE -43.7 dB;DPD 预测 EVM
-18.3 → **-48.1 dB**、Mask FAIL → PASS。扫 `--drive`(配合 CFR 与
联合设计)即可在流片前回答:**这颗 PA 配多大 DPD、退多少功率能过
spec**。建议同时做鲁棒性扫描(非线性强度/记忆深度扰动 ±20%)确认
结论不翻转。CSV 列约定见 `docs/02_data_interface.md` 第 8 节。

## 5.7 自适应/在线 DPD 与现场漂移

批处理 DPD 一次性辨识;产品形态需要从环回持续自适应以跟踪 PA 漂移
(温度/供电/老化)。`padpd.dpd.AdaptiveDPD` 用块 RLS 在 GMP/DDR 基上
递归更新:

```python
from padpd.dpd import AdaptiveDPD
dpd = AdaptiveDPD(forget=0.6)      # 默认 method="rls";forget 越小跟踪越快、越噪
# 中间档也可直接选:
#   AdaptiveDPD(method="whitened", mu=0.5)       # 摊销版 RLS(见下图)
#   AdaptiveDPD(method="apa", apa_k=4, mu=0.3)   # 仿射投影,K 可调
dpd.warm_start(pa, x, blocks=6)    # 从直通收敛
dpd.update(pa, x)                  # 每块从环回观测更新
```

**不单独提供普通 LMS/NLMS**:多项式基条件数约 1e10,只调尺度的梯度法
要么发散、要么原地打转——"线性参数模型必须用 LS 而非 SGD"在在线场景
的翻版。提供的三种方法(`rls`、`whitened`、`apa`)都用到协方差的非对角
项来跨过病态。

`scripts/run_lms_vs_rls.py` 在同一颗静态 PA、同一 GMP 基、同一直通
起点上并排跑几种在线估计器,把"介于 RLS 和 NLMS 之间"的中间档也
放到同一条轴上:

![在线 DPD 估计器谱系:RLS / 中间档 / LMS·NLMS](assets/lms_vs_rls.png)

- **RLS**(O(N²)/样本):每块显式求逆协方差,收敛与条件数无关,**一个
  块**就到最小二乘底(EVM 稳态 ≈ −46 dB)并稳住;**最稳健**。
- **白化 NLMS**(O(N²)/样本,白化冻结):上电用暖机块的协方差做一次
  Cholesky 白化(O(N³)一次),之后在去相关坐标里跑 NLMS。**注意:施加
  稠密白化仍是 O(N²)/样本,与块 RLS 同阶、并不更省**(我之前写的
  "O(N)/样本"是错的)。它在**平稳**数据上能收得很低(图中 −65~−68,
  甚至低于 RLS 的 LS 底)——但这是自参照 ILA 迭代里逐样本近因加权更新
  收敛到更低不动点的产物,**属设定相关、不是普遍意义上比 RLS 更准**;
  且白化矩阵冻结,信号统计(波形/带宽/功率)一变就陈旧,RLS 每块重估
  协方差、更稳健。
- **APA(K=4,O(K²·N)/样本)**:在最近 K 个样本窗上去相关(小型 RLS),
  几块内爬到接近 RLS——**真正降低每样本成本**的中间档(K 小时),连续
  可调(K=1 即 NLMS,K 越大越靠近 RLS)。
- **NLMS**(O(N)/样本):活着但爬得慢、抖,停在比 RLS 高 6–12 dB 处
  (病态方向几乎不动)。
- **普通 LMS**(O(N)/样本):第一个块就发散到 NaN。

**关键点**:能跨过病态的方法,都用到了**协方差的非对角项**(白化 /
APA / RLS)。一个诚实的反例:**朴素对角预条件**(每列除以自己的功率)
在这个基上**也发散**——它把弱、共线的高阶列放大了。这里的杀手是列间
**相关**、不是尺度,只调尺度不去相关不管用。

**怎么选**:默认 **RLS**(最稳健;小 N 时 O(N²) 也几乎免费,可再配低
更新率)。要在**平稳信号**下压得更低、且算力预算够 → **白化 NLMS**。
**真要降每样本成本** → **APA(小 K)** 或变换域 LMS(DCT-LMS,固定快
变换,O(N log N))。大 N / 上硬件又要 RLS 精度 → **QR-RLS**(定点数值稳)。

`scripts/run_drift_study.py` 量化现场价值:PA 冷→热漂移中,冻结批处理
DPD 退化到 **-28.4 dB EVM**,自适应保持 **-38.8 dB**(满漂移领先
10.4 dB)。这回答了"DPD 在现场能不能扛住"。

**GUI 入口**:DPD 实验室页底部「🔁 自适应 / 在线 DPD(漂移跟踪)」可选
方法(rls / whitened / apa)、**带宽(20–320 MHz)**、块数、漂移强度、
forget 与 **APA 投影阶 K**,
一键跑出自适应 vs 冻结批处理的逐块 EVM 曲线;扫 K(1→8)即可现场看到
APA 从 NLMS 向 RLS 收敛。

## 5.8 双音记忆诊断:用两音扫间距预判 DPD 该留多少资源

单音 AM-AM/AM-PM 只给**静态**非线性,看不见记忆:同一条静态曲线既能
拟合无记忆 PA,也能拟合强动态 PA。而**双音扫音间距(delta-f)**恰好是
流片前电路仿真最容易给的大信号表征(谐波平衡跑几个音间距的 IM3),
所以它是从 Spectre 到"DPD 该多复杂"的天然桥梁。

思路不是逼双音交出完整记忆核,而是**用多个 delta-f 的 IM3 粗判记忆
强度**,据此决定 DPD 要预留多少记忆,再把系数训练交给实测数据。
`padpd.two_tone` 从 IM3 读两种正交的记忆信号:

- **随间距变化**(spacing spread):扫音间距即扫包络频率;IM3 随间距
  变化就说明有记忆(MHz 级间距 = 偏置/匹配电记忆,kHz 级 = 热记忆)。
  无记忆非线性的 IM3 与间距无关。
- **上下不对称**(asymmetry):无记忆非线性上下 IM3 严格相等;任何
  不对称都是记忆(复数/交叉项)信号,且向小间距增大指向热记忆。

两者取较大者浓缩为标量**记忆强度(dB)**——大致等于"静态模型无法
复现的那部分 IM3 有多少 dB"。`recommend_dpd_budget` 把它映射到粗略
DPD 规模:留多深的对角记忆、要不要 GMP 交叉项。

判断链路分三段——**测量 IM3 → 浓缩成三个判据 → 阈值梯度定档**:

![双音记忆 → DPD 预算的判断流程](assets/two_tone_budget.png)

- **测量**:双音扫多个音间距,读上/下边带 IM3(dBc)。无记忆 PA 上下
  相等且不随间距变,记忆打破这个对称。
- **三判据**:`spread = ptp(各间距平均 IM3)` 度量对角(对称)记忆;
  `asym = max|上−下|` 度量交叉(复数)记忆;不对称在最小间距处最大
  ⇒ 疑似热记忆;`记忆强度 = max(spread, asym)`。
- **定档**:`spread` 按 `<0.5/1.5/3/6` 档映射到记忆深度 `1/2/3/4/5`;
  `asym≥1 dB` 起加 GMP 交叉项(`≥4 dB` 加深);热记忆再挂一条慢包络
  LPF 支路;最后拼出 GMP 配方与估算系数量。阈值是拿闭环 DPD 扫描
  标定的启发式,给的是"预留下限",系数仍用实测训练。

```python
from padpd.two_tone import sweep_two_tone, recommend_dpd_budget
r = sweep_two_tone(pa, [0.5e6,1e6,2e6,5e6,10e6,20e6,40e6], fs=320e6)
b = recommend_dpd_budget(r)          # {'memory_depth':3,'use_cross_terms':True,...}
# 电路双音仿真结果也能直接喂:
from padpd.two_tone import memory_strength_from_table
r = memory_strength_from_table(spacings, im3_lower_dbc, im3_upper_dbc)
```

**GUI 入口**:数据管理页"〰️ 双音记忆诊断"标签可直接"载入示例"或上传
你的双音 IM3 表 CSV,即时看到记忆强度、建议记忆深度/交叉项/估算系数量、
IM3-音间距曲线与热记忆判断(示例
`examples/two_tone_example.csv` → 记忆强度 8.5 dB、深度 5、需交叉项、
疑似热记忆)。

`scripts/run_two_tone_study.py` 做了闭环验证:无记忆 Saleh 读出记忆
强度 **0.0 dB**(留 depth 1),强色散 PA 读出 **3.0 dB**(留 depth 3
+ 交叉项)。在强 PA 上用真实 802.11 信号扫 ILA-GMP 记忆深度,EVM 拐点
正好落在双音预判的 depth 3:无记忆 DPD 只到 -19.7 dB,depth 2/3 拿到
-27.9/-36.1 dB 的大头,再加深(depth 4/6 → -39.9/-41.5)收益递减。
即**流片前用便宜的双音就把 DPD 记忆量级定下来**,系数留给实测训练。

## 5.9 分段样条模型与 LUT DPD:从拟合到硬件表

MP/GMP 用全局幂次 |x|^k 描述包络非线性,幂列彼此高度相关(实测条件数
可到 1e7+),阶数一高就数值病态、峰值区外推失控。样条族改用**局部支撑
的 B 样条基**:每个基函数只覆盖相邻几个节点区间,任意幅度处只有
degree+1(三次为 4)个基非零。

![节点放置与样条/多项式基对比](../assets/spline_knots.png)

**模型家族**(全部线性于系数,LS 一步解;`from_signal()` 自动依数据
放节点后即为固定节点,可持久化、可作 AdaptiveDPD 模板):

| 模型 | 结构 | 适用 |
|---|---|---|
| `SplineMemoryPolynomial` | x(n-m)·B_j(\|x(n-m)\|) | 默认样条基,SMP |
| `SplineGMP` | + 滞后/超前交叉包络分支 | 记忆不对称强的 PA |
| `StateConditionedSpline` | + 慢包络功率状态 q_k 与 (r,q) 二维面 | 热瞬态/长时记忆 |
| `CoefficientScheduler` | 系数随温度/偏置/功率标量插值 | 跨工况点调度 |

**节点放置**:`place_knots` 支持 uniform / quantile / hybrid(默认:
分位数铺主体 + 均匀铺 95% 以上尾部)——数据密处给分辨率,压缩膝与
峰值区保证有节点。**估计升级**:`fit(x, y, regularization=...,
smoothness=...(P 样条二阶差分惩罚), weights=...(WLS))`;
`basis_cond()` 可直接对比条件数(样条比 7 阶 MP 低 100 倍以上)。

**运行时与部署**——样条的核心卖点是它天然就是硬件 LUT:

1. `lut_from_model(model, n_entries)` 把每分支复增益采成均匀插值表,
   `LUTDPD` 是该数据通路的浮点孪生(逐分支 `np.interp` + 端点钳位);
2. 每样本每分支只需 1 次线性插值 + 1 次复乘(约 6 实数 MAC),与节点
   数无关;对照 GMP 的系数级 MAC(`spline_mac_cost` vs `mac_cost`);
3. `export_lut` 输出整数表项 JSON;`emit_lut_rtl` 生成 **LUT 寻址 +
   线性插值 + 延迟线 + 复数 MAC 的 Verilog**,自带测试台与整数 golden
   模型,`verify_with_iverilog` 位真验证(errors=0 才算过);
4. 位宽轴(`bitwidth_sweep`)与表深轴(`lut_sweep`)正交,部署页
   两个面板分别扫描。

**热/长时记忆**:`ThermalReferencePA` 是自热虚拟 DUT——耗散功率经
双极点 RC 网络驱动漂移状态,突发信号(`burst_stimulus`)下冷热增益
明显不同。纯 SMP 对它只能拟到平均曲线;`StateConditionedSpline` 补上
慢功率状态后 NMSE 改善约 8-11 dB(训练与留出突发都成立)。双音诊断
(§5.8)的预算输出现在同时给出 GMP 与样条两套配方
(`spline_config` / `spline_runtime_macs`)。

**镜像失真(widely-linear 分支)**:TX IQ 失衡把发送信号变成
`a·x + b·x*`,b 项(镜像)经 PA 后既线性通过又与主信号互调——**相位
等变的纯 x 基在结构上无法表示镜像**,建模/DPD 地板被钉死在镜像抑制比
(IRR)附近。`SplineMemoryPolynomial(conjugate=True)` 追加
`conj(x(n-m))·B_j(|x(n-m)|)` 共轭分支(仍线性于系数,与直通分支线性
无关,无需可辨识性修正);`IQImbalancePA` 是配套的 TX 失衡虚拟 DUT。
实测 0.3 dB/3°(IRR≈30 dB):纯 x 基 DPD EVM 只到 -30.5 dB,加共轭
分支后 **-52.8 dB(+22 dB)**。LUT 提取、JSON 导出与插值 RTL 均已带
共轭标记(硬件代价只是虚部一次取反),iverilog 位真验证通过。

**时常数辨识(表征驱动的状态配置)**:`StateConditionedSpline` 的
`state_alphas` 不再需要拍脑袋——`padpd.gain_modulation.
identify_gain_modulation(pa, fs)` 执行经典阶跃响应实验(恒包络探针:
满功率短脉冲标定 → 低功率长稳定 → 阶跃升 → 阶跃降),对**复增益**
轨迹(幅度垂降 + AM-PM 漂移联合)做 1..N 极点多指数拟合,时间分箱
平均消采样噪声、段首保护窗剔除电气瞬态(否则静态 PA 会被 FIR 瞬态
误报)。极点数按残差 >10% 改善准则取舍;加热/冷却分开拟合,时常数
比远离 1 提示陷阱/偏置迟滞。在已知真值(5/30 µs)的自热 DUT 上辨识
出 4.9/29.1 µs(权重 0.58/0.42 vs 真值 0.6/0.4);用辨识 α 配置的
状态模型与真值配置差距 <1 dB。探针幅度必须落在压缩区
(单位 RMS 信号默认 a_hi=1.5)——小信号探针对增益调制几乎全盲。
**GUI 入口**:PA 建模页「增益调制辨识」面板(Web 版为同名折叠区)
选虚拟 DUT(thermal 自热 / static 对照)一键跑阶跃实验:加热/冷却
增益轨迹图、τ/权重/迟滞比,并可勾选"拟合状态样条"直接用辨识 α 配置
StateConditionedSpline 与纯 SMP 对比(实测 -24.9 → -42.3 dB,
**+17.4 dB**;2026-10-03 前登的 -35.0 / +10.5 是虚拟 DUT 地板压出的下界,
已修复重测),结果注册为 run。注意虚拟 DUT 的耗散功率参考在首采集
冻结——表征探针与建模采集要用各自新建的 DUT 实例(GUI 已处理)。

**C-IM3(counter-IM3)与相位谐波分支**:直变发射机里混频器 LO 三次
谐波把基带搬到 3LO-BB(边带反转 → 共轭),经 PA 三阶互调落回
LO-3BB;镜像与主信号的 PA 互调(2(LO-BB)-(LO+BB))也落在同一点。
两种机制的基带等效都是 **conj(x)³**——相位谐波 e^{-j3φ},任何
x·f(|x|) 或 conj(x)·f(|x|) 基在结构上都表示不了。
`SplineMemoryPolynomial(cim3=True)` 追加 conj(x)³·B_j(|x|) 分支族,
`dc_term=True` 加 LO 泄漏常数列;`TxFrontEndPA` 是配套 DUT(镜像 +
LO 泄漏 + 校准 dBc 的 C-IM3 注入)。嵌套消融(-32 dBc C-IM3):
x+共轭+DC 模型钉在 -31.6 dB,加 conj³ 后 **-46.1 dB(+14.5 dB)**。
部署链全程携带相位阶与 DC(LUT 求值、JSON、RTL:conj³ = 一次复数
立方,分支功率标度用左移对齐,iverilog 位真 0 错误)。
**诚实边界(专用抵消环实验结论)**:conj³ 分支服务于**建模/观测
方向**(+14.5 dB);TX 侧闭环抵消我们系统性尝试了五种线性 LS 架构
(ILA 直接带 conj³ 列、DPD 后 u 域注入、DPD 前 x 域注入、交替
"估杂散→清洗观测→重拟合主 DPD"两个记账变体),全部停在 +2~3 dB:
根因是**两环耦合**——(1) 杂散污染主 DPD 的 ILA 估计(无 conj³ 列的
后逆被迫用 x/x* 列吸收杂散,系数偏差与杂散同级且训练拍特定);
(2) 注入项经未线性化的裸 PA 传输,杂散能量集中的峰值区局部复增益
偏离全局 g 最远,环增益误差最大;(3) 交替方案中重拟合的后逆会把
注入"学进去",部署时双重抵消导致不稳。第六个实验是**直接学习**
(`padpd.dpd.direct_learn_spline_dpd`):把 -48 dB 级的 M2 样条模型
作为可微代理,用 torch 对预失真器系数整体做梯度优化(样条基的可微
torch 孪生与 numpy 逐位一致),绕开 ILA 复制假设、梯度天然感知局部
增益。优化器顺滑收敛,留出集比 ILA-M2 再 +1.0 dB、比纯共轭 DPD
+3.6 dB——但**代理内部的级联极限也停在 ~-35 dB**:精确梯度下瓶颈
是预失真器**结构**而非算法——抵消 conj³ 杂散的注入项经过三阶 PA 又
生成更高阶相位谐波,截断在 3 阶的基无法追赶(无穷塔)。工程结论:
DSP 侧对 PA 后 C-IM3 的抑制存在结构天花板(本链路 ~3-4 dB),越过
它要靠混频器硬件侧(谐波抑制混频/LO 占空比调节)而不是更聪明的
DPD。

**QMC 专用抵消环(镜像 + LO 泄漏)**:与 PA 后杂散相反,IQ 失衡与
LO 泄漏发生在 **PA 之前**——`v = a·z + b·z* + c` 有精确代数预逆
(`QMCCorrector.precorrect`),`F(precorrect(w)) = w` 恒等成立,
**没有结构天花板**。工业实践正是把它从 DPD 里拆成独立慢环(QMC /
LO 校准):闭环每拍从残差的 conj(x) 与 DC 投影(经链路增益 g 折算)
修正 (b, c),收敛是几何的——实测每轮镜像残差降约 19 dB,三轮到
**-88.5 dBc**,DC < -70 dBc,且估出的 b 与 DUT 真值 `pa.b/pa.a` 偏差
< 2e-3(IRR 估计与真值差 < 1 dB)。分工收益:QMC 收编镜像/DC 后,
DPD 基可退回**纯相位等变**(去掉 conjugate/dc_term 列,系数减半)——
40 系数纯 x 基 DPD + QMC 达到 -50.8 dB,不劣于 81 系数
conj+dc 宽基 DPD 的 -50.4 dB。每个环各管一个物理机制,LUT/RTL 侧
也无需承载共轭分支。见 `padpd.dpd.QMCCorrector` 与 `tests/test_qmc.py`。

**观测路径去嵌(RX de-embedding 环)**:DPD 从 TX→耦合器→RX 环回
采集自适应,观测路径的每一项损伤(时延、CFO、相位漂移、RX IQ 失衡、
LO 泄漏、噪声)都会被**学进 DPD 系数**——辨识等效于把 RX 逆级联进
预失真器,发射信号替观测路径买单。`padpd.data.ObservationDeembedder`
以已知发送参考为基准,逐次估计并反演观测路径:**顺序有讲究**——先
整数时延对齐(纯相关峰,对 CFO 鲁棒;分数时延的互谱相位斜率估计在
8 kHz CFO 下会偏 1 个样本以上)→ 分段相关相位斜率加权 LS 估 CFO →
`align_delay` 分数时延精配 → CPE 式分段共相漂移(只去均值附近的
漂移,均相位留给增益项)→ widely-linear IQ+DC+增益一步反演(迭代
两次消旋转残差)。PA 自身的相位等变失真对所有校正项投影为零,DPD
要学的内容原样通过;PA 自己的 FIR 群时延会被吸收为一致的参考面偏移
(~0.2 样本,无害,端到端 EVM 需按真实接收机先做定时同步再解调)。
实测(0.3 dB/3° IQ、-40 dBc LO、8 kHz CFO、1° 相噪、7.3 样本时延、
45 dB SNR 的环回):CFO 估计 8.01 kHz、漂移 rms 0.98°;干净环回
DPD EVM -53.5 dB,**不去嵌直接自适应 +3.6 dB(彻底失效)**,经去嵌
自适应 **-48.4 dB**——距干净参考 ~5 dB(残余为相噪快分量与 45 dB
噪声地板)。`wrap(pa, channel, fs)` 把整条链包成 ILA/AdaptiveDPD 可
直接使用的可调用对象。

两项损伤**单采集盲估不可辨识**,用专用标定采集补上(与产品做法
一致):

- **带内 FIR 纹波 + RX 自身 IQ 失衡**(`calibrate_rx_path`):用一次
  **旁路 PA** 的标定采集(已知信号只过观测接收机)估计 RX 的
  widely-linear 响应与 LS 逆 FIR 均衡器,之后每次 `process` 自动
  施加。只有旁路采集能把 RX 的线性响应与 PA 的分开——盲均衡会把 PA
  的线性记忆从观测里洗掉、藏住 DPD 该学的内容;逆 FIR 用"向直通
  正则化"(数据只激励占用带,带外无约束的 LS 逆会放大 PA 失真肩带,
  δ 先验把无数据处钉在全通)。在此标定 RX IQ(而非逐采集盲估)还让
  **TX 镜像保留在校正后的观测里**——QMC 环要看的正是它。实测
  (1 dB 纹波 + 2 ns 群时延纹波):盲估 -30.7 → 标定后 **-35.9 dB**
  (相噪快分量地板)。
- **RX 三阶非线性**(`calibrate_rx_im3`):同一驱动、RX 输入衰减器
  步进两次采集——PA 失真两次相同,RX 立方项随衰减平方缩放,对齐
  尺度后作差即把它分离出来(盲单采集拟合中 PA 立方与 RX 立方回归子
  近共线,无法分辨)。估出 κ 后 `process` 减去 κ·y|y|²(一阶逆)。
  仿真侧 `LoopbackChannel(rx_im3_freeze=True)` 提供物理化(电平
  相关)的 RX IM3。实测(-28 dBc):κ̂ 与真值经链路增益平方一致,
  盲估 -31.8 → 标定后 **-35.9 dB**;纹波 + IM3 同时开:-29.0 →
  **-35.9 dB**。

**三环联合运行(系统实验)**:三个环各自验证过,产品形态要求它们
**同时**闭环、且 PA 在脚下漂移。`padpd.three_loop.run_three_loop`
(脚本 `scripts/run_three_loop_demo.py`)把漂移 PA 放进 TX 前端
(镜像 + LO 泄漏),观测经污染环回(时延/CFO/相噪/RX IQ/纹波/
噪声),每块依次:去嵌观测 → QMC 从残差修正 (b,c) → RLS DPD 绕
QMC 校正后的前端更新。分工使耦合稳定:去嵌器的 RX 级来自旁路标定
(TX 镜像存活给 QMC 看),QMC 收编镜像/DC(DPD 基保持纯相位等变),
DPD 管 PA 非线性与漂移(相位等变失真对其他环的估计项投影为零)。
同一漂移轨迹跑三种配置(12 块,冷→热):

![三环联合:逐块在空口 EVM 与 QMC 残差](../assets/three_loop_demo.png)

- **原始环回自适应**:全程 **+33 dB**(彻底失效)——观测不去嵌,
  自适应学到的全是观测路径;
- **仅去嵌**:跟踪漂移但被 TX 镜像钉在 **-29~-30 dB**(IRR≈30);
- **三环**:块 1 就到 **-41.9 dB**(QMC 一拍收敛),满漂移(热)
  **-35.1 dB**,全程领先仅去嵌 6~12 dB;镜像残差漂移中持续压在
  **-60~-66 dBc**,QMC 的 IRR 估计 30.2 dB(真值 30.1)。热端与
  裸 PA(无前端、完美观测)的自适应地板差距仅 ~1.5-5 dB——整套
  前端 + 污染观测的代价。静态对照(漂移=0)下三环稳在 -36~-37,
  无耦合发散。

**GUI 入口**:PA 建模页合成 DUT 增加「前端」损伤选项(iq / iq+lo /
iq+lo+cim3,配套 Spline-MP-WL / Spline-MP-CIM3 模型);DPD 实验室
页底部「前端三环」面板一键跑三配置对比曲线并注册 run。
