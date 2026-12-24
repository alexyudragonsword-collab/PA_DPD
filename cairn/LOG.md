# Project Cairn 日志

本文件按倒序记录实质进展——最新条目紧跟本行之下。每条保持简短,只写摘要
与指针;结论沉淀进 `cairn/<topic>.md`。

## 2026-12-24 · PA_DPD#5 收尾：#6 进 main，三个下游已通知

- #6 以合并提交进 main(`a64d1ab`),main 的 CI 全绿;issue #5 留给报告方关。
  Docs 工作流的 deploy 一步失败——仓库没启用 GitHub Pages,11-04 起每次
  推 main 都这样，与本次无关，启用与否待定。
- 通知(各开一条 issue,由对方关):polar_tx#43、array_tx#25、dsp_ip#1。
  三个库都把 padpd 钉在 `a9220d6`;到 `a64d1ab` 之间 `src/` 下只动了
  `dpd/ila.py`。通知不是换 pin 请求，换不换由各库定。
- 发之前在各库副本上实测(`git archive` 出副本，没动它们的仓库):
  polar_tx 6c334a0 整套 488 过 / 0 败，ex08/ex09/ex12 前后输出 0 行不同;
  array_tx 127bfd2 指纹 628 项动 0 项，非示例测试 207 过，ex23 只有耗时
  一行不同(示例 smoke 24 条只跑完 9 条);dsp_ip f05e43a 从 main 重导出
  的 8 个文件与它入库的逐字节相同——它只用 `fit_measured`,不经过改动。
- 下游要知道的唯一"默认路径以外"的变化:`ila.py` 模块顶部多了 scipy
  导入(以前只导入 numpy)。只装 numpy 的环境导入它会在导入时失败。
- 没验证:三个库的 Android / RTL / torch 作业;dsp_ip 的导出用的是本地
  OpenDPD 84fa2c1,不是它钉的 a362a8d。
- 未决(用户定):新判据是否设为默认(建议不改)。

## 2026-12-24 · PA_DPD#5 续：评估脚本入库，逐句对账查出四处写错

- 入库 `scripts/run_keep_best_study.py`:`run` 录 2862 条跑满的轨迹(4 核
  实测 66 分钟，写 `results/`,不入库),`report` 13 节、每节标明支撑
  `ila.py` 哪一句，`shipped` 用出货 `fit` 跑 192 条无噪声对照。记录器直接
  调出货的 `_bands`/`_psd`/`_error_db`,不另抄一份。
- 核对：2862 条与会话里的原数据**逐位相同**;报告与原统计逐节一致;
  192 条对照 0 条不同。`tests/test_keep_best_study.py` 钉住"离线套判据 =
  出货 `fit` 的决定"(issue 那一格，读数差 < 1e-9 dB)。
- **更正上一条**:(1)"0.20 无盲区"只对相位噪声成立——白噪声 -20 dB 时
  10 条里 8 条留第 2 轮，差约 1 dB;(2) 其他模型无噪声时"留下的 ACLR 每次
  更好"只在上界 ≤ 4 成立，上界 6 有一条拿 1.1 dB ACLR 换 1.0 dB EVM;
  (3) 其他模型带噪声时"从不差 > 1 dB"不对，有 3 / 6 条一好一差;(4) 2×
  信号的邻道余量是 0.48–0.51,不是 0.46–0.49;泄漏读数散布 0.01–0.07。
  结论与判据都不变；`ila.py`、CHANGELOG 已改，PR 与 issue 追加了更正。
- 教训(写进陷阱文档):数字进文档前先让仓库脚本能算出来；逐句对账比
  重读摘要查得出错。指针：`scripts/run_keep_best_study.py`、
  `cairn/工程约束与陷阱.md`「迭代 DPD」。

## 2026-12-24 · PA_DPD#5:keep-best 的噪声盲区；可选频谱判据(默认不变)

- 起因:array_tx 报告 keep-best 只看 NMSE,观测有噪声底时看不见邻道发散，
  上界 ≥ 3 留下最差一轮。在 a9220d6 上复现，输出与 issue 逐字节一致。
- 补宽:1360 条跑满 6 轮的轨迹(ReferencePA + Rapp;80/160/320 MHz;慢相位
  噪声/白噪声；-20…-50 dB;固定与每轮重抽；5 种子),另 1500 条覆盖 2×/3×/8×
  过采样、4/8 符号、频带推断、9 种预失真模型。判据离线套在同一批轨迹上比。
- 边界:drive 0.14 噪声底 ≥ -40 dB 且上界 > 2;**0.16 ≥ -28 dB 时默认上界 2
  就在盲区**;0.17 ≥ -24;0.18 ≥ -20;0.12 与 0.20 无。底也可以是小模型的残差。
- 落地:`keep_best_check="spectrum"`(NMSE + 较差一侧邻道泄漏，共用 1 dB
  容差),默认仍 `"nmse"`,默认路径与 a9220d6 逐位相同(240 次拟合直接对比)。
  邻道由 x 的频谱推(99% 占用带宽 + 2.5% 保护),不加 fs/带宽参数；x 需 ≥ 2×。
- 效果(1308 条带噪声，比 6 轮最好差 > 1 dB 的比例):上界 2 12.2% → 9.3%,
  上界 4 26.0% → 17.4%;相位噪声 29% → 12%,**白噪声 23% → 22%(无效)**。
- 中途改过方案：原先是三读数(加带内误差),"改默认"干跑测试发现它在 DDR /
  抽头配错的模型上无噪声也早停，去掉。教训写进陷阱文档。
- 改默认的影响(未改，待定)见 PR;指针:`ila.py` 模块说明、
  `tests/test_dpd.py` issue5 组、陷阱文档「迭代 DPD」。

## 2026-11-11 · 再转向:CFR 结论是单点读出的;墙定位到 0.18-0.185

- 起因:mmw60_trx 第二次更正(PA_DPD#4)——他们的 tap_spacing 差距读在 DPD 崖上
  的单一回退点；按同 EVM 所需回退计代价 0.5-2.3 dB。建议我们别在单点下结论。
- **§2.2 扫 drive**(160 MHz/1024-QAM,20 符号;EVM / ACLR+ / Mask):
  无 CFR 0.16-0.21:-47.4/-42.2/-37.7/-33.7/-30.4/-27.5;ACLR -48.3…-31.9;
  0.19 起 FAIL。CFR 8 dB:-37.6/-37.5/-36.9/-35.5/-33.9/-31.6;ACLR -67.7…-39.0;
  到 0.20 仍 PASS。→ 0.18 正是带内 EVM 交叉点。上一条"CFR 只换带外"只在
  0.18 成立：低于它 CFR 带内更差(地板约 -37.6),高于它带内更好;Mask 可通过
  的 drive 由 0.18 推到 0.20。原始"CFR 是深压缩前提"在 ≥0.19 成立，在 0.18 不成立。
- **联合设计加密**(0.17-0.20 步长 0.005):EVM -43.5/-41.8/-40.0/-38.7/-37.0/
  -35.5/-34.0,平滑约 1.5-1.8 dB/0.005,无崖。可行边界在 0.18(-40.0 刚达标)
  与 0.185 之间;0.185 起 149 系数也只到 -38.7。"突变"是代价阶跃(阈值穿过
  平滑曲线 + DPD 加大几乎换不来 EVM),不是 EVM 断崖。细网格下联合最优为
  0.18 / 34.8% PAE(7 点网格给的是 0.17 / 33.3%)。
- tap_spacing 文档第二次更正(roadmap、CHANGELOG、陷阱、MP 文档、测试 docstring)。
- 接着改对外文档(README、docs/00、docs/05 §2.2/§3.6/§4-3、手册 zh/en)。

## 2026-11-11 · ILA 选轮次加 1 dB 容差;已发表数字同步;PAE 不一致查明

- 纯"保留最小检查误差"在 320 MHz/4096-QAM 10 符号上丢 1.2 dB(第 2 轮检查
  差 0.7 dB、验证好 1.2 dB)。改为差超过 `keep_best_tol_db`=1 dB 才认定发散；
  0.18/0.22 仍留第 1 轮，自适应演示回到原值(fixture 撤回到 `d5750c2`)。
- 重跑:基线 160 MHz -57.4 不变;drive 0.18 无 CFR -37.7/-40.6/PASS,加 CFR
  -36.9/-56.3 不变;320 MHz 基线脚本(20 符号)-50.4→-58.0;联合设计
  0.14/0.17/0.20/0.24 为 -50.4/-43.5/-34.0/-25.0,墙不动。样条表、双音、
  漂移研究逐字不变;环回走 `fit_measured` 不受影响。
- PAE:文档值 = 旧代理 0.70·⟨|y|⟩/Vmax(复算 11.9/21.0/24.1/27.7/32.2 对上
  11.8/20.9/24.1/27.8/32.3);现行功率加权口径是对的，文档改用它并注明。
- 同步:README、docs/00 §6.4、docs/05 §2.1/2.2/3.6/§4-3、roadmap 两处(只追加)、
  手册 zh/en 05/06/08;陷阱文档加"轮次按观测选""效率口径"两节。
- 未重跑：梯度联合寻优(本地无 torch;不经 ILA,数字不受影响)。

## 2026-11-11 · ILA 按观测保留最好的一次(修复迭代发散)

- `ILAPredistorter(keep_best=True)` 成为默认：每轮量 pa(dpd(x)) 对 G·x 的
  NMSE,留最好、变差即停;多一次 PA 调用。`keep_best=False` 是旧的固定轮数。
- 实测(80 MHz 256-QAM,EVM):drive 0.14 仍留第 2 轮，逐位不变 -67.2;
  0.18 留第 1 轮 -38.3(固定 2 轮 -28.7);0.22 留第 1 轮 -24.6(-11.2)。
  n=4 在 0.14 第 3 轮变差即停，仍是 -67.2(固定 4 轮 -65.5)。
- 测试:`tests/test_dpd.py` 新增 4 条(保留最好、默认点不变、提前停、关掉即旧行为)。
- 连带：自适应演示的冻结基线(n=3)冷态改留第 2 轮，首块 -70.7→-70.8 dB,
  `adaptive_evm` 图表 fixture 与 Kotlin 编译副本重新生成。
- 未做:docs/05 §2.2、README 表、§4 第 3 条、联合设计数字的同步(按
  "结论转向"那条的数字改);PAE 不一致另查。
  → 已在上一条完成。

## 2026-11-11 · 更正上一条：整链读数混进了 ILA 迭代发散

- mmw60_trx 追加更正：关闭评论的整链读数里，wifi_trx_cal 无条件写入第 2 轮
  迭代(发散)。改为留最好一轮(wifi_trx_cal@`7b8d08e`)后重测，匹配间隔
  K = 4/8/32 读 -22.3/-21.3/-25.2 dB,逐样本 PA -26.5/-27.5/-25.8。
- 上一条"整链上 tap_spacing 只顾得一头"过头：PA 抽头隔 64 个样本时只差
  0.6 dB;仍差 4-6 dB 的只有隔 8-16 个样本。混合间隔候选适用范围变窄。
- 已就地追加更正：roadmap 6.5.5 与候选改进、CHANGELOG、陷阱文档(加
  "先排除迭代发散再归因"一条);`memory_polynomial.py`、测试 docstring
  改为现行数字。上一条里的"未验证"被证实——这也是先修 ILA 的理由。

## 2026-11-11 · PA_DPD#4 由对方关闭：整链上 tap_spacing 只顾得一头

- 下游走通:wifi_trx_cal@`da37888`(wifi_trx_cal#5)透传 `tap_spacing`,
  mmw60_trx#10 重新 pin(待合并),默认路径逐位不变。对方关闭 issue。
- 新发现(对方读数，未在本库复现):DPD 与 PA 之间有逐样本记忆的基带低通时，
  等间隔 GMP 只能对上一种尺度。11be 80 MHz × K、8 dB 回退：匹配间隔
  -18.6/-20.9/-18.5 dB(K = 4/8/32),与不开 DPD(约 -20.7)相当;10.5 dB、
  K = 32 才胜出(-27.9 vs -24.2)。本库 -46.4 dB 是无滤波器的情形。
- 处理：只补说明，不改代码。roadmap 6.5.5 加补充、候选改进登记"混合间隔
  基函数"(暂无需求);CHANGELOG、`memory_polynomial.py`/`gmp.py` 文档、
  测试 docstring、`工程约束与陷阱.md` 同步限定适用范围。
- 未验证：对方 8 dB 回退的读数可能叠加了 ILA 迭代发散(见下一条)。

## 2026-11-11 · 结论转向：ILA 第二次迭代在饱和附近发散，docs/05 §2.2 的"无 CFR 不可逆"不成立

- 来源:mmw60_trx 在 PA_DPD#4 报告软压缩 Rapp 上 ILA 越迭代越差;本库复现
  (ReferencePA,GMP-ILA,80 MHz):drive 0.18 迭代 1/2/4 次 EVM -38.3/-28.7/-22.6。
- **§2.2 复跑**(`run_baseline_demo.py` 同配置:160 MHz/1024-QAM/20 符号，drive 0.18):
  无 CFR,迭代 1 次 EVM -37.6、ACLR+ -40.6 dBc、Mask PASS(带外余量 +0.8 dB);
  迭代 2 次(已发表)-27.7 / -31.7 / FAIL(-8.8 dB)。CFR 8 dB + DPD 1/2 次:
  -36.5/-36.9 dB,ACLR -54.7/-56.3,Mask 余量 +14.2/+16.2。
  → "无 CFR 时峰值不可逆、DPD 失败"是**迭代发散的假象**;无 CFR 的 EVM 反而略好。
  CFR 的价值仍在，但理由变了：带外(ACLR 多约 15 dB、Mask 余量 +14 vs +0.8),
  不是"让 DPD 能收敛"。
- **联合设计墙不动**:同扫描(DDR 阶梯,spec -40)迭代 1 次或"按观测选最好的一次"
  都是 0.17 可行、0.20/0.24 不可行;墙边 EVM 改善 3-4 dB(0.20:-29.6→-34.0,
  0.24:-20.7→-25.0;联合设计点 -40.6→-43.5)。迭代 4 次会把墙推到 0.14。
- 另见：docs/05 §3.6 与手册 06 的 PAE(24.1%/32.3%)与现行 `drain_efficiency`
  (33.3%/43.4%,同 drive)对不上，未追查。
- 尚未改文档与代码；等确认后改 §2.2、README 表、§4 第 3 条，并修 ILA。

## 2026-11-11 · PA 记忆按时间定义、tap_spacing、CascadePA(PA_DPD#4)

- mmw60_trx 的 60 GHz 链路把 PHY 时钟 ×K,PA 跑在 K 倍采样率、K 倍带宽的
  信号上;`ReferencePA` 抽头逐样本，记忆随 1/fs 缩短。
- **我们第一次回复测错了工作点**:测的是"同一 20 MHz 信号升采样"(只证明
  模型对采样率不变),对方更正为"带宽随 K 变宽"。在那上面，固定 12.5 ns
  的抽头记忆更重(-11.0 dB),不是更轻;逐样本抽头保持 -20 dB。
- 改动:`ReferencePA(fs, fir_fs)` 只支持整数比;MP/GMP `tap_spacing`
  (默认不写进 get_config,旧文件和旧读者不受影响);`CascadePA`(级间
  回退只改中间电平，可读每级回退;save 直接报错以免丢系数)。
- 实测:GMP-ILA EVM -28.6 → -46.4 dB(20 MHz × 4,tap_spacing 4)。
- 发现:单个 `ReferencePA` 的小信号增益是 1.2 不是 1(FIR 直流增益 1.230),
  级联 1.42;如实写进文档，没有在级联里归一。
- 测试 `tests/test_pa_time_memory.py`(21 条)。下游：wifi_trx_cal#4 透传。

## 2026-11-04 · 部署导出对整数 RTL 自描述(PA_DPD#2,fix/export-for-integer-rtl)

- dsp_ip 做 `dpd_poly` RTL 时发现 `FixedPointPolyModel` 不是整数 bit-true:基函数 `x|x|^k` 与累加
  是 float64、输出不量化、指数取参考块峰值(非因果),且指数不在交接件里。**算法不改,ACLR 文档数不动。**
- `FixedPointPolyModel.scale_exponents(x)`:返回 `__call__` 在同块上用的输入 / 逐列 / 累加器 LSB 指数;
  `export_linear_coeffs(..., fixed_point_meta=)` 写进 JSON 的 `fixed_point` 段;`export_reference_vectors`
  对定点模型在四列浮点**之后**追加 `i_in_code,q_in_code`(不替换,dsp_ip 等按列号读的下游不受影响)。
- 实测 DPA_160MHz W16/W12 × GMP/DDR:旧 JSON 键与 CSV 前四列逐字节相同;dsp_ip 自推的 e_in / 逐列 e_c /
  输入码与导出值全部相等(4/4)。
- 文档纠错(追加更正,不覆盖):模块 / 类 docstring 写明"浮点模拟、输出不量化";`ddr_volterra_default`
  "~155"→ 140 系数(实测 basis 140 列);`export_deploy.py` 示例 checkpoint 改为存在且同数据集的
  `DPA_160MHz_dgru_h8_f200.pt`;manual zh/en §7.2、`docs/03_roadmap.md` 部署交接链条目。
- 测试:`tests/test_export.py` 形状 4→6 列,新增 4 条(输入码 = 量化输入、非定点模型仍 4 列、逐列指数正是
  `__call__` 用的、JSON 带 meta 且不带时无新键)。

## 2026-10-29 · 截图巡检发现的两个 GUI 缺陷(已修)

- 用户要多看截图,25 张巡检图里看出两处测试没覆盖的问题:
  1. DPD 切到 DLA 后,"PA 代理"下拉按 40+ 字符的模型名定宽,参数列从
     266 撑到 332 px,第二个算法按钮和输入右缘被裁。修:表单下拉不按内容
     定宽;新测试 `test_a_long_model_name_does_not_widen_the_setup_form`
     (修前 332 > 266 红,修后绿)。
  2. "在结果比较中打开"挑"同类最新两条",而增益调制探针也记为 pa_model,
     结果把 droop 和模型 NMSE 并排。修:按 `experiments.cohort()`(algo /
     family)挑同实验的运行;混选时比较页注明来自不同实验。
- 顺带:OpenDPD 数据集占位文字切语言不更新(英文界面残留中文、且更宽);
  英文残留检查补上 placeholder。
- 指针:`cairn/工程约束与陷阱.md`「GUI:PySide6 / pyqtgraph 的坑」。

## 2026-10-28 · GUI 重做:一套界面契约,桌面重写,Web 版退役

- **为什么**:三套手写前端分叉(同一 DPD 页桌面 21 个输入、Web 12 个);
  旧桌面建模页需 1730/1930 px(中/英);FAIL 显示成绿色;切语言丢结果。
- **契约**:`gui_core/experiments.py`(参数 schema + show/warn 谓词、
  run/present 拆分、对 spec 的判定、运行记录);`screens.py`/`chart_spec.py`
  从 `padpd_mobile` 上移,原名留作同一模块对象的别名,Android 输出不变;
  `workspace.py` 持久化数据源引用、模型(带来源)与 spec。
- **桌面**(PySide6 + pyqtgraph):工作流导航 + 顶栏上下文 + 一个实验页模板;
  改参数标过期、改 spec 即重判、语言/主题原地切换;同类比较 + 参数差异。
  13 页在 1280 px 中英文下都放得下,英文界面无中文残留(测试强制)。
- **Web 版退役**:`gui/`、`test_gui_web.py`、`.streamlit/` 删除,`[gui]` 改为
  桌面依赖别名;CI test-gui、PyInstaller spec、Nuitka 参数同步。
- **两个发现**:`check_mask` 余量恒 0.0(PSD 按带内峰值归一化)→ 新
  `mask_margin_db`,默认 DPD 实为 +18.7 dB;PySide6 6.12.0 在 Python 3.11
  上每次 `emit()` 少一个 `True` 引用,约两千次后中止 → <3.12 限 `<6.12`。
- 手册 01/02/03 章中英重写,截图由 `scripts/make_gui_screenshots.py` 重新生成。
- 验证:快车道 491 过 / 17 跳;59c0b28 上 CI、Docs、Windows exe(slim+full
  启动冒烟)、Android 构建 job 与 classic/drawer 两个设备 job 全绿。
- 指针:`docs/06_gui.md`、`cairn/工程约束与陷阱.md`「GUI:界面契约」「GUI:
  PySide6 / pyqtgraph 的坑」。

## 2026-10-03 · 修虚拟热器件 FIR 每块重启,重测受影响数字

- **根因**:`ThermalReferencePA.__call__` 每块调一次新的 `ReferencePA`,
  其 FIR 每次从零卷积 → 块首 2-3 采样错、误差只随 n mod block 变的非物理
  地板。冻结热状态对比一次连续调用:block=128 **-35.1 dB**(块内第 0/1/2
  采样 -14.4/-24.9/-49.8 dB,其后精确),512 -40.9,2048 -47.4;修后三者
  都是 -318.8 dB(浮点)。polar_tx 独立测到 -34.9。
- **修法选 A**(整段 FIR_in → Saleh 按块 → 整段因果 FIR_out),不选 B(每块
  补 FIR 尾巴):A 是物理上对的模型——漂移只动 drive/拐点/AM-PM 斜率,FIR
  是不随结温变的匹配网络;状态冻结时与 ReferencePA 完全等价,无额外隐藏
  状态,`reset()` 不用改。归一化挪到 FIR_out 之前(drive 随块变)。块功率
  仍取 FIR_out 之后,与旧口径最近;`_p_ref` 走同一路径。接口、热网络方程、
  默认参数均未动。热轨迹与修前差 ≤ 2.8e-3(峰值 0.955 的 0.3%)——不可能
  逐位相同,旧块功率里含错采样;另有测试从输出重算 RC 递推、修前修后都过。
- **旧值 → 新值**(老树与新树同一测量脚本;老树逐项复现了所有已发表数):

  | 量 | 旧 | 新 |
  |---|---|---|
  | docs/05 热场景 纯 SMP → 状态样条 | -24.6 → -34.8(+10.2) | -25.0 → -43.1(**+18.2**) |
  | GUI 增益调制 纯 SMP → 状态样条 | -24.6 → -35.0(+10.5) | -24.9 → -42.3(**+17.4**) |
  | 完整源 状态样条 | -23.8 → -32.3(+8.5) | -24.2 → -38.4(**+14.2**) |
  | 完整源 离线 τ | 5.13/29.59 µs | 5.14/29.64 µs |
  | 完整源 迟滞比 | 0.432 | **0.989** |
  | GUI/测试 τ(320 MHz 探针) | 4.90/29.13 µs | 不变 |
  | 完整源 RX-IM3 / IRR | -28.751 dBc / 30.16 dB | -28.750 / 30.16 |

  **旧数是下界**:三组状态样条都贴在 -35 dB 附近,那是尺子的地板。
- 测试阈值(新门槛都高于旧的被地板压住的读数,bug 回来就红;已在修前
  代码上实跑确认这 5 条全部变红):`test_spline_state` 增益 >6 → >13;
  `test_gui_core` >6.0 → >13.0;`test_complete_source` >5.0 → >11.0,新增
  迟滞比 |r-1|<0.15;`test_gain_modulation` 8 τ 例新增 |r-1|<0.1。
- 示例文件重新生成(旧代码重跑可逐位复现原文件,确认变化只来自修复);
  增益调制图表 fixture 重新生成。
- 尚存的同类效应:FIR 状态不跨 `__call__` 传——`step_probe_drive` 把探针
  分几次调用,段首各有一次重启。**未单独量化**;它每段只出现一次、恒包络,
  且落在识别器本来就剔除的段首保护窗里。佐证有限:320 MHz 探针的加热 τ
  修前修后到小数点后 3 位相同,冷却 τ 差 0.002 µs。
- 结论沉淀:`cairn/工程约束与陷阱.md` 新增「虚拟 DUT」一节与一条教训,
  「开放问题」里的迟滞比偏差关闭。

## 2026-10-03 · ⚠ 结论翻转:迟滞比的「估计器 2 倍偏差」是虚拟 DUT 的 bug

修 ThermalReferencePA 每 128 采样重启 FIR(上一条提交 `bd55928`)后重测,
**有一个已有结论变了方向,不只是变大**,按规矩先停下来写清楚:

| 场景 | 迟滞比 修前 | 修后 | 真值 |
|---|---|---|---|
| 8 τ 长窗(`docs/03` 与陷阱文档引作「估计器偏差」的那个例子) | 0.510 | **0.999** | 1.0 |
| 2.5 τ 短窗 | 0.348 | 0.920 | 1.0 |
| 完整源示例的离线阶跃采集 | 0.432 | 0.989 | 1.0 |
| 默认 320 MHz 探针(GUI/测试 fixture) | 0.989 | 0.988 | 1.0 |

- 旧结论(`cairn/工程约束与陷阱.md`「开放问题」、`docs/03_roadmap.md`
  候选改进、`gain_modulation.hysteresis_reliable` 的 docstring):「回退段
  对热状态激励弱,冷却 τ 天然不确定,线性 RC 在 8 倍窗仍读 0.51;可尝试
  加热/冷却共享 τ 的联合拟合」。
- **新结论**:估计器没有这个偏差。8 τ 那例在旧 DUT 上冷却拟合塌成单极点
  (24.4 µs),修后解出两个极点 7.3/47.8 µs(真值 8/50),比值 0.999。
  回退段幅度低,DUT 每块开头那几个错采样相对误差更大,恰好落在冷却段——
  多指数拟合的极点数选择被它带偏。80 MHz 时块长 1.6 µs,320 MHz 时
  0.4 µs,所以默认 320 MHz 探针基本没受影响。
- 后果:「共享 τ 联合拟合」这条候选改进**失去了证据**,应撤下而不是去做;
  `hysteresis_reliable` 的窗长门槛本身仍合理(τ 跨度不足时极点确实约束
  不住),但 docstring 里举的 0.47 / 0.51 两个实测例子都是被 DUT 污染的,
  要换成修后实测。
- 其余受影响的数字只变大、不变向:状态样条增益 +10.2 → +18.2(docs/05)、
  +10.5 → +17.4(GUI)、+8.5 → +14.2(完整源);τ 辨识几乎不动。详见下一条。

## 2026-10-03 · 默认分支改为 main(用户操作)

- 用户在仓库设置里把默认分支改成了 `main`,`gh api` 核实
  `default_branch=main`。Pages 仍是 `has_pages=false`。
- 后果:`docs.yml` 的 deploy 现在跟着 main 走,下一次触及 docs/src 的 main
  推送会 404 红,直到开 Pages;`ci.yml` 的 `pull_request: branches: [main]`
  从此真正生效。
- 更正了 `cairn/工程约束与陷阱.md`「仓库设置」一节与 CHANGELOG 0.2.0 的
  已知限制,旧说法以更正说明保留。

## 2026-10-03 · 分支快进合入 main

- 用户明确指示「推送到 main」。`main` 原在 `3aa1c24`(08-24),是本分支的
  祖先、自身无独有提交,所以是**快进**,没有 merge commit,也没有 force。
- 合入 21 个提交:抽屉导航壳、Cython 编译版、四个 release 与 build stamp、
  16:9 总览页,以及 09-12 体检那一批(ruff、覆盖率门槛 90、CI 权限/超时、
  PSD 下限、0.2.0 版本号与 CHANGELOG)。合入前最后一次全量 CI 在 `44cbcb3`
  上全绿(Docs 的 deploy 除外——Pages 未开,见 `cairn/工程约束与陷阱.md`)。
- **没有打 tag**。`v0.2.0` 一旦推上去会触发 `publish.yml`(PyPI)与 Windows
  release 附件,那是另一个需要单独许可的动作。
- 仓库默认分支仍是 `claude/lucid-einstein-58n326`;改成 `main` 是仓库设置,
  未动。

## 2026-09-12 · 工程体检 → 静态检查、覆盖率、CI 权限、0.2.0 准备

- 起因:用户要一次体检。结论是**算法内核与验证纪律是强项,工程外围是短板**——
  474 条测试 2.5 分钟全绿、五个 workflow 近期全绿,但**没有任何静态检查**、
  覆盖率没人量、根 README 只写了两个前端、主干落后 19 个 commit 且从未发布。
- **仓库本来是被 lint 过的,只是没人把它放回 CI**:树里有 77 处
  `# noqa: E402`、8 处 `# noqa: BLE001`。所以 `[tool.ruff]` 按这些注释的
  假设来配(79 列、E402/BLE001 打开),它们重新生效,而不是变成装饰。
- 首轮 350 条,自动修 171 条,其余手工。**唯一抓到真 bug 的是 B905**:
  19 处并排数组 `zip()` 补 `strict=True`(静默截断会把某分支的 LUT 增益配到
  别人的延迟上),2 处 `zip(xs, xs[1:])` 改 `itertools.pairwise`。另外
  `tests/test_loopback.py` 里有一行 `(1-|b|²)**0` 恒等于 1 的死测量,从来
  没被读过——作者两行后就换了方法,把它留下了;现在那个解析 `b` 真的拿去
  和相关估计比了(实测差 1.9%,按 5% 断言)。
- **`psd()` 没有下限**:常包络输入让 log10 取到 0 → `-inf`,进到 Android
  图表读的 float32 显示数组,一个 `-inf` 拉垮整个 y 轴;全零输入更是
  0/0 = nan 且不告警。按峰值下 -200 dB 取平(80 MHz OFDM 实测底噪 -136 dB)。
- 覆盖率首次量到:**92.10%**(3960 条语句漏 313),门槛设 90。本地量不到
  (代理封了 download.pytorch.org,装不上 torch),所以先按无 torch 的下界
  78 提交、读 CI 真实数字后抬到 90——**两步,而不是猜一个数**。
- CI:六个 workflow 全部写明 `permissions`;五个 job 补 `timeout-minutes`;
  Nuitka(Windows runner 最长 90 分钟、2 倍计费)改为只在 tag 与手动触发跑。
- 0.2.0 在树里切好(CHANGELOG + 五处版本号 + `tests/test_version_sync.py`),
  **没有合并 main、没有打 tag**——AGENTS.md 要单独许可。
- 详见本文件同日条目指向的 `cairn/工程约束与陷阱.md` 三条新增。

## 2026-08-26 · 平台总览一页纸(16:9,管理层向)

- 交付:`docs/pages/platform-overview.html`(仓库同类一页纸的第四张,自包含)
  + 同内容的 Artifact。数字全部取自 `docs/05_performance_summary.md`,不新造。
- **「一页 16:9」和「信息尽量完整」互斥**,所以按信息预算排:一页真正读得进去
  的信息原子约 40 个。砍掉的内容(CFR、帧长、样条条件数、自适应 RLS、双音诊断、
  Android 两套壳与编译版……)在页尾明确记为**取舍而非遗漏**。
- 三张图砍成两张:「传统串行 vs 平台闭环」那张的信息量,页眉定位句和
  「补救 → 设计约束」那句题眼已经说完了。**一句话说得更快的东西不该画。**
- **这个环境有 Chromium,所以每一版都真渲染 1600×900 量过**,没有靠估算。
  第一版溢出 43px、能力区超 173px——纯看代码发现不了。收敛后三项都干净:
  页面 900/900(明暗各测)、`getBBox()` 查出无 SVG 文本越界(抓到 y 轴标题
  与两处标注压曲线)、14 个颜色令牌全部在裸 `:root` 上解析得到。
- **本地取不到 Google Fonts,必须先装等价字体再量**(Noto Sans/Serif CJK SC
  + 真正的 IBM Plex Mono),否则量到的是回退字体的度量,结论不作数。
- 未做:英文版(`manual/en` 有底稿,按需再加)。

## 2026-08-25 · 四个 release 全绿,真机安装通过,APK 体积数字更正

- `0f3fe36`:四个 workflow 全绿。四个 release 产物齐了,每个都过两条**独立**
  证据链——stamp 记"构建时要的"、`inspect_apk.py` 走进 `.imy` 数"实际出货的":

  | 产物 | 壳 | padpd | stamp | payload |
  |---|---|---|---|---|
  | `padpd-arm64-release` | classic | 解释 | `compiled=False` | 58 source / 0 native |
  | `…-drawer` | drawer | 解释 | `compiled=False` | 58 source / 0 native |
  | `…-compiled` | classic | 编译 | `compiled=True` | 0 source / 58 native |
  | `…-compiled-drawer` | drawer | 编译 | `compiled=True` | 0 source / 58 native |

  三个包里 `gui_core 7 source`、`padpd_mobile 5 source` 也都是**断言**。
- **真机安装由用户实测通过,装的是编译版**——这条 CI 拿不到,模拟器腿证明的
  是"41 条断言成立",不是"装到手机上能用"。它同时补上了 Cython 这条路上最后
  一个只能靠推理的环节:干净的交叉编译 + 标签正确的 wheel + 模拟器全绿,
  **都不等于**那 58 个 `.so` 在真设备上 load 得起来。现在是量到的,不是推的。
- **更正一个我报错过的数字**:先前几次报的 52 MB / 54.6 MB 是 **artifact zip**
  的字节数,不是 APK。真实 APK:解释版 59,668,327 B(56.9 MB)、编译版
  62,127,995 B(59.3 MB),差 +2.35 MB,与 2561 KiB 的 wheel 对得上。
  `android/README.md` 验收表里的 43.6 MB 是 Phase 0 当时的值(那时还没有
  manual/、examples/ 和九个功能页),**保留原值并追加更正说明,不静默覆盖**。
- 体积现在直接 echo 进 job log:**只存在于 run summary 里的数字,事后没法从
  job log 引出来**,而那正是有人要它的时候。

## 2026-08-25 · 补齐第四个 release,并让 APK 能被问出"你是谁"

- 缺口:壳(2) × padpd(2) 有四种组合,先前只装配了三种——**drawer + 编译版
  在模拟器上验过却没有可安装的包**。补上一次
  `assembleRelease -PpadpdCompiled=true -PpadpdNav=drawer` 与上传。
- 顺手关掉一个早就记下的缺口:**没有任何东西检查一个 APK 穿的是哪套壳**。
  Gradle 把四个包全叫 `app-release.apk`,而这个仓库已经因此发错过一次
  (抽屉版冒充 classic 上传、体积也报的是抽屉版,CI 一路绿)。
- 做法:`assets/padpd-build.json` 记 `{navShell, compiled}`,
  `scripts/android/apk_build_stamp.py` 读它并断言。**不能用 `BuildConfig`
  字段**——两套壳的代码都编进两个 APK,classic 的 DEX 里照样有 `"drawer"`。
  构建 job、编译 job、四条设备腿各查一次;设备腿尤其必要:一条叫 drawer 的
  腿若构建了经典壳,41 条测试会全过。
- `compiled` 记的是"被要求的",`inspect_apk.py` 读 payload 回答"实际出货的",
  两边都查 = 查请求与结果是否一致。
- **接线第一版是错的,CI 说得很清楚**:把生成目录加进 `sourceSets` 再钩住
  所有名字含 `assets` 的任务,release 构建报
  `lintVitalAnalyzeRelease uses this output ... without declaring an
  explicit or implicit dependency`——lint 也读 assets 目录,名字里却没有
  `assets`。改用 `addGeneratedSourceDirectory` 交给 AGP 接线。
  同一轮**两条设备腿是绿的**(`connectedDebugAndroidTest` 不跑 lintVital),
  所以"stamp 确实进包、断言确实成立"当时就验到了,红的只是 release 那条路。
- **第二版接线又错一次**:`tasks.register(...) { navShell = navShell }`——
  Groovy 闭包**词法捕获**外层脚本的局部变量,而脚本里正好有 `def navShell`,
  于是赋的是局部变量,任务属性没设。这一次连设备腿也红了。改成显式接收者
  `{ t -> t.navShell = navShell }`,并把 `compiledPadpd` 从原始 `boolean`
  改成可空 `Boolean`——**原始类型会默认成 false 并静默盖错章**。
  守卫补了一条,把刚才那个写法原样放回去会红。
- **守卫写错了一次并被自己的破坏测试抓到**:第一版用子串查
  `dependsOn buildStamp`,把那行注释掉之后字符串仍在,测试照绿。加了
  `gradle_code` fixture 去掉整行注释后重验,三个方向都会红。

## 2026-08-25 · 修掉图表 fixture 的跨机器浮点漂移(CI 已红三个提交)

- 查 Cython 那批的 CI 时发现:`test_chart_fixtures.py` 从 `1a7ec3e` 起在
  **五个平台全红**,而本地一直绿。原因是 fixture 守卫按**字节**比 spec 里
  的浮点,而那个数出自 LS 解,跨 BLAS 实现不可复现:
  `-53.87857429060689`(本机)对 `-53.87857429072575`(runner)。
- 是我上一批写的守卫的缺陷:blob 那半当时写了 `np.allclose` 容差,
  **spec 那半的 docstring 明确写着"不受舍入影响"——那句话是错的**。
- 处置:两侧都过 `_round_floats`(7 位有效数字,比观测噪声多五个数量级,
  也超过 380.dp 预览画得出的精度)。只有 `bitwidth.json`、`codesign.json`
  和 `ChartFixtures.kt` 变了。反向验过:噪声塌成同一个值,第 7 位的真实
  改动仍然报红。
- **同一缺陷还有第二半,我当时判断"未观测,不过度设计",随后就观测到了**:
  `android-deps-floor` job 钉在 numpy 1.23.3 / scipy 1.8.1(Android 天花板),
  那里 **blob** 也变了——`To+G…` 对 `VY+G…`,float32 低位尾数之差,实测相对
  差 7.9e-7(测试 rtol=1e-5,且该值 3.9e-9 本身就低于 atol=1e-8)。
  JSON 那条测试对 blob 早有容差,**Kotlin 那条是整串按字节比,blob 一起比了**。
- 处置不是给 blob 加容差就算了,而是把 Kotlin 那条的契约拆开:
  **骨架逐字符比**(`_skeleton` 把 30000 字的载荷字面量抹掉,保留头部、
  map 框架、entry id 与分块数),**数字按同一套容差比**。顺带修正一处:
  round-trip 现在解**已提交的那个文件**,不是刚生成的文本——Kotlin 编译器
  读的是前者。两个方向都验过会红(改骨架 / 改载荷)。
- 另一条 Windows 专有的红:`tests/` 里若干 `read_text()` 没写 encoding,
  Windows runner 默认 cp1252,而 cp1252 没有 0x8f/0x90 的映射,UTF-8 中文里
  这两个字节遍地都是。**写测试的那台机器就是测试能过的那台机器**——本地永远
  发现不了。已全部补 encoding,并加 lint 型守卫
  `test_no_test_reads_or_writes_a_file_without_an_encoding`。
- 这三条都是「本地全绿 ≠ 跨机器可复现」的实例,记进
  `cairn/工程约束与陷阱.md`。

## 2026-08-25 · Cython 编译版(`-PpadpdCompiled`,解释版保留)

- 起因:APK 里 `src/padpd/` 是可读源码——解压两层就能看,`.pyc` 连 docstring
  都还给你。工具来自 `python-android-apk` skill,两个脚本**搬进仓库**
  (`scripts/android/`):CI 跑得到的只有仓库里的文件。
- 唯一相对上游的改动是 `--strip-requires`。`pyproject.toml` 声明
  `numpy>=1.24/scipy>=1.10/matplotlib>=3.7`,Android 这边**故意**装
  1.23.3 / 1.8.1、matplotlib 根本不装(Chaquopy 仓库只有到这儿)。
  把 `Requires-Dist` 留着,pip 会重解一遍这场已经做过的决定然后失败。
  只删那几行,名字/版本/许可证仍来自 `pyproject.toml`,不产生第二份元数据。
- 范围:只编译 `src/padpd/`(58 个模块,`--compile all`)。`gui_core/`
  没编——不是遗漏:它把 `manual/`、`examples/` 解析成**自己目录的兄弟**,
  而 wheel 装进的是 Chaquopy 的 requirements 树,搬它要连 3.9 MB 数据一起
  搬,是另一件事、另一次设备验证。CI 里把"gui_core 没被编译"写成**断言**。
- 桌面实测(本机,同环境两遍):解释版 454 passed / 17 skipped;把
  `src/padpd` 换成 58 个 `.so` 后 **453 passed / 17 skipped / 1 failed**,
  唯一失败的是 `test_api_pages_reference_real_modules`——它断言
  `docs/api/*.md` 引用的模块都有 `.py` 文件,在故意删掉源码的树里必然假。
  处置:**两遍都 deselect**,理由写进 workflow。`__init__.so` 作为包初始化
  在 CPython 自己的 importer 下可用,这一条也是在这里证的。
  (这两个数是本改动自带的 5 条守卫加入**之前**量的;加完之后解释版基线是
  459 passed / 17 skipped。)
- 带对照的可读性检查:同一句 grep 在 `gmp.pyc` 里命中 1 次、在 `gmp.so` 里
  0 次。**没有前半句,写错的 grep 对两边都报"没找到"。**
- `--target-version 3.10.15-0` 从 Chaquopy 16.0.0 的 `Common.class`
  (`PYTHON_VERSIONS`)读出来,不是猜的;Maven 上另有 `3.10.15-1`,不是它。
- CI 新增 `android-compiled.yml` 三个 job:桌面双跑对照、两个 APK 前后构建
  并用 `--native`/`--pure` 互相断言(中间 `clean`)、设备两条壳腿。
  详见 `android/README.md` 与 `cairn/工程约束与陷阱.md` 新增小节。

## 2026-08-24 · 抽屉导航作为平行方案(经典壳保留,`-PpadpdNav` 构建时选)

- 需求:要 Claude Android app 那样的左侧抽屉 + 横向滑动开合,**不要对话界面**,
  原方案保留,构建时二选一。
- 先厘清一件事:**桌面 Qt 本来就是左侧常驻导航**(`QListWidget` +
  `QStackedWidget`),抽屉不是把手机带向新形态,是把它带回和桌面一致;
  现在的横向 NavBar 才是三个前端里的异类。抽屉项的 emoji 直接取自
  `gui_qt/main.py` 的 `PAGES`,同一页在两端同一个字形。
- 结构:`MainActivity` 只留启动/语言状态与页面分发,壳抽到 `com.padpd.shell`
  (`AppShell` 按 `BuildConfig.NAV_SHELL` 分发,`ClassicShell` 原样搬,
  `DrawerShell` 新写,`TopBar`/`CapabilityLine` 两壳共用——**两份拷贝就是
  两套壳开始各自漂移而没人决定过的方式**)。
- 选择机制用 `-PpadpdNav`,和 `padpdAbis`/`padpdBuildPython` 同一套
  `project.findProperty` 惯例,值非法在配置期抛。**没用 productFlavors**:
  那会把 workflow 与脚本里写死的每个任务名和 APK 路径全改掉,
  两个独立 APK 换不来这个代价(理由记进 `android/README.md`)。
- 测试:抽屉项复用同名 `nav:<id>` 标签 + `NavigationHarness.goTo()`
  按屏上有无 `drawerToggle` 决定要不要先开抽屉。13 处调用点改完,
  **37 条测试在两套壳上都成立**。CI 设备 job 改成 `nav:[classic,drawer]`
  矩阵(并行,墙钟不翻倍),构建 job 追加一次 drawer 装配——
  **只在默认参数下构建的那一半代码会烂掉而不被发现**。
- `DrawerShellTest` 在 classic 构建上用 `assumeTrue` 整体跳过:
  **因为被测对象不存在而悄悄变绿的测试,比明说"没跑"的更糟。**
- 清理 import 时差点删掉 `getValue`/`setValue`——它们是 `by remember` 属性
  委托隐式使用的,正则看不见。这是本轮第四次同类风险,靠逐符号核对拦住。
- 最终(run 42):**两条腿都绿**,各 41 条 / 0 failed / 0 skipped,
  抽屉腿另出 24 张截图。三轮才到这里,两次失败都出自同一个测试的相邻两行。
- 设备结果(run 40):`classic` 腿全绿(经典壳没被重构改坏);`drawer` 腿
  41 条里**恰好 1 条失败**——手势冲突这个我最担心的风险**没有发生**,
  导航、`performScrollTo()`、四条抽屉测试全过。
- 失败的那条是 `GalleryScreenTest` 里一句对 `caps` 的 `assertIsDisplayed`:
  能力行搬进抽屉后,抽屉关着时它 composed 但不可见。**这不是测试坏了,
  是它如实报告了我做的那个设计决定**——也正是 `nav:[classic,drawer]` 矩阵
  存在的意义。处置:按壳分支,经典壳上的断言原样保留。
- 这是「节点存在 ≠ 可见/可交互」的**第四个变体**,且比前三个更硬:
  关着的抽屉**滚不过去**,它不在同一条滚动链上。已补进 README 的变体表。
- 修完第四个,第二轮又暴露**第五个,而且是我自己制造的**:`goTo()` 经典分支
  保留了 `performScrollTo()`,抽屉分支漏了。抽屉里十个条目自己也纵向可滚,
  第十项(画廊)在 320×640 上就在折叠线以下——**"打开抽屉"和"够得着抽屉里
  的东西"是两件事**。十个目的地里只有最后一个能暴露它;`ScreenshotTour` 的
  `settle()` 是 best-effort,它当时静默拍到了错误的屏。

## 2026-08-24 · 立规则:任何改动 Qt 与 Android 两边都要验完整

- 起因是这轮反复出现同一种形状:桌面 454 passed 全绿,而 Android 侧同时存在
  编译不过、设备测试失败、或"绿而空"。**桌面测试套件天然只覆盖一半**——
  Kotlin 本地没有 SDK,只在 CI 里编译。
- 规则写进 `AGENTS.md` 硬约束(替换原「验证后才能说完成」那条),完整版进
  `cairn/工程约束与陷阱.md` 的「双前端验证」:改到 `gui_core/`(三前端共用契约)、
  `gui_core/i18n.py`、`padpd_mobile/`、`android/` 任意一处,两边都要验;
  Android 侧的"验过"= **构建 job 与设备 job 两个结论都绿**,不是"应该没问题"。
- 同时钉下三条本轮实际踩到的判据:只看构建绿不够(设备 job 独立失败过多次);
  "绿"可能是空的(金图连续两轮退出码 0 产出 28 张空白图);
  **不要从产物反推步骤成功**(曾因 APK artifact 在就断定金图那步过了,
  实际那个上传步骤带 `always()`)。

## 2026-08-24 · UI 自动化:布局边界 + 截图证据 + 图表金图(JVM)

- 用户提的方案里,`ui-test-junit4` + `createAndroidComposeRule` + 节点断言**本来就在跑**
  (9 个测试类、118 处断言)。真正新的只有截图。评估结论:**截图分两种**——当证据
  (零维护、不拦 bug)和当断言(golden,会漂移)。emulator 版本由 GitHub runner 镜像
  决定,金图放那儿会按 GitHub 的升级节奏变红,所以 golden 放 JVM。
- 先改布局。三处,其中一处不是溢出:`RowTable` 表头和每行**各调一次
  `rememberScrollState()`**,横滚表头数据行不动,列和表头对不上——一直是坏的,
  跟翻译无关。指标卡 140dp 写死无行数上限;对比页时间戳列 96dp 装不下 16 字符。
- **我说英文 label"折成四行"是编的**,没量过,实际约 2 行。缺陷真实(无上限地长),
  数字是我造的。改成 `LayoutBoundsTest` 读 `getBoundsInRoot()` 实测,宽度断言、
  高度只记录不设阈值(行数是字体度量的函数,把猜的数写成阈值就是无谓变红的起点)。
- **这个开发环境下载不了 artifact**(代理拦 blob 主机),所以截图对我是只写的。
  凡"只存在于可下载产物里的证据",对读 run 的人等于不存在——已把实测尺寸和截图
  路径都 grep 进 CI 日志。
- 金图连着两轮**绿而空**:28 张预览全渲染成 800 字节的空图,任务照样退出 0。
  根因是 layoutlib 在独立进程独立 classpath 上跑,`screenshotTest/resources` 和
  `debug/assets` **两条取文件的路都不通**(后者报 `assets=true, classpath=false`)。
  处置:fixture 编进 Kotlin 源码;并加 `check-android-preview-renders.py` 读逐个
  预览的结果文件,让渲染失败变成红色。**绿而空比红更糟,没有人会去问它。**
- 插件版本从 POM 读出来:`compose-preview-detector` 的 31.x 对 AGP 8.x → alpha06。
  凭印象要钉的 alpha08 差两个版本。
- 我在同一个 Kotlin 文件上犯了三次 API 错误(两次漏 import、一次 `concatToString`
  用在 `Array<String>` 上)。**编译器在四分钟外时,该选不可能出错的写法**——减边
  代替扩展属性那次是对的,后面没坚持。生成 Kotlin 没转义那次已补往返校验守卫。
- 结果:37 条设备测试(+`ScreenshotTour` +`LayoutBoundsTest`)、每轮 24 张界面截图、
  28 张图表金图(明暗各半,深色配色第一次被渲染)。桌面 76 passed。
  **待人工**:基准图要由能打开 artifact 的人提交进
  `app/src/debug/screenshotTest/reference/`,之后该步骤自动转为比对。

## 2026-08-24 · Android Phase 3 收尾:总览/联合设计/手册/数据页,九页全部移植

- 第 6–9 页写完。桌面 429 passed / 17 skipped;设备测试新增
  `DataScreenTest`(6 条)与 `SafImportTest`(3 条)。run 22/23/24 已真机全绿,
  数据页这一批待 CI。
- **SAF 给的是授权,不是路径**。`content://` 是指向某 provider 的可撤销授权,
  背后文档可能在别的 app 私有目录/网络/zip 里,没有路径可还原。处置是趁授权
  有效把字节拷进 `cacheDir` 再交真实路径。两个细节:后缀有语义(`pages.py`
  靠它选 loader),显示名由 provider 自由决定、可能带 `/`,只取最后一段。
  详见 `android/README.md` 的「SAF 给的是授权,不是路径」。
- **注释守卫误报了一次**:MIME 通配符 `*` `/` `*` 里的中间两字符被当成注释
  结束符。Kotlin 词法器不会从字符串里闭合注释,守卫也不该——现在跳过字符串/
  字符/原始字符串,并给 `_comment_depth` 补了自测,把当年真吃掉 i18n 包的
  文本和这次误报一起钉住。**守卫误报要修守卫,不要改被守的代码去迁就它。**
- 数据页让另外两页也有了意义:`_SOURCES` 一建立,部署页的 `_eval_source` 就
  不再只能重建合成源,建模页也拿到了真实源的选择。这是**移植顺序把耦合藏起来**
  的一个例子——前几页写的时候注释里都写着"数据页没移植",那不是解释,是欠条。
- 实测(`examples/complete_source_demo.npz`,1.0 MB,五个采集组齐全):
  GMP 拟合 −23.81 dB / 44 系数;采集组工具一次跑出 τ 5.1/29.6 µs、
  状态样条 −23.8→−32.3 dB(+8.5)、RX IRR 30.2 dB · IM3 −28.8 dBc、
  调度器 3 工况点。双音示例:记忆强度 8.5 dB → 深度 5、需交叉项、41 系数。
- **注释里的"实测值"写错过一次**:我按记忆写了 −37.06,真跑出来是 −23.81。
  数值断言的注释必须来自刚跑出来的输出,不是印象。
- 设备测试的等待条件也踩了一次:consume 之后等 `data:note` 会**立刻**满足,
  因为加载时就有 note 了。改成等 busy 标记消失。**等一个本来就在的东西,
  测的是零。**

## 2026-08-24 · Android Phase 3:对比页与部署页(5/9),20 条设备测试全绿

- 第 4、5 页真机通过(run 22)。设备测试 13 → 20 条;桌面 405 passed。
- **顺序上偏离了计划**:对比页原排第 6、数据页第 4,但数据页需要 SAF(新机制),
  而对比页只需要前三页已经在写的东西。它还闭合了一件事:那些页在 UI 上说
  "已注册为 run",此前 app 里没有任何地方读回来过。现在设备测试先拟合一个模型、
  再切到对比页把它读回来——**通过屏幕读,不是直接读 store**。
- 部署页逼出移动端缺的一块会话状态:`_MODELS`(对应桌面 `state.models`)。
  此前只注册 run、把模型对象丢了,于是这个屏没有可扫描的对象。
- 实测(Spline-MP @ 80 MHz):float −51.41 / W16 −51.41 / W12 −51.03 /
  W8 −35.82 dB;直接 160 MAC/样本,走 LUT 24。测试断言的是**权衡的形状**
  (字长变短误差必须变大),不是具体数字。
- **testTag 曾用翻译后的 label 拼**(`multi:模型(勾选):...`),切英文就全变。
  是靠一次测试失败暴露的:我用"第一个 multi: 开头的 tag"找模型,而 `位` 的码位
  在 `模` 之前,勾中了位宽。**label 给人看,tag 是标识符,不参与翻译**——
  26 个调用点现在都带显式 ASCII tag。指标卡 `metric:${label}` 同形状问题已记录。
- 三处"不可用"是**说明原因而不是给占位按钮**:导出 JSON(SAF)、导出交接产物
  (SAF + torch + iverilog 三重阻碍)、DLA/神经族(torch)。**一个按不动的按钮
  比没有按钮更糟。**
- i18n 守卫逼出一条规则:**可翻译串在 Kotlin 里必须是单个字面量**。Python 的
  AST 会折叠相邻字面量,Kotlin 的 `+` 不会,键被拆成两半后哪半都找不到。
- 又一次踩"命令链里 `cd` + 相对路径":两处改动静默没执行。这次跑测试立刻发现。
  **之后一律用绝对路径。**

## 2026-08-23 · Android Phase 3:建模页与 DPD 页(3/9),13 条设备测试全绿

- 第 2、3 页真机通过(run 19 全绿)。设备测试 7 → 13 条。断言写的是**结论**
  不是"图画出来了":ILA 把 EVM 由 −19.2 拉到 −62.3 dB 且 mask FAIL→PASS;
  自适应领先冻结 4.8 dB;三环把失效的原始环回 +32.9 dB 拉到 −31.0 dB。
- **"已注册为 run" 这句话先于注册存在**。写完 Python 侧跑通时才发现 note 这么
  说而我没实现注册。处置是去实现(RunStore 写 `user_data_dir()`,
  `PADPD_DATA_DIR` 已指向 app 私有目录),并加测试断言 note 声称的 run 真在
  store 里。**声称了没发生的效果,只能靠读发现,而读发现不了。**
- 同一机制第二次:一次提交的信息描述了对两个测试文件的修改,而那段 heredoc 因
  开头的相对 `cd` 失败一行没跑,同 block 里用绝对路径的命令照常执行 → README
  改了、提交推了、diff 里没有被描述的改动。**提交前 grep 一下,成本一条命令。**
- 抽取共享件不是免费的:把两页的 `Choice`/`ChoiceRow` 合并成 `OptionRow` 时保留
  了带滚动的那版,而波形页把它放进已在滚动的 Row → 嵌套同轴滚动,Compose 抛
  "infinity maximum width"。**上一轮波形页三条测试是全过的,是这次合并弄坏的。**
  约定:`Common.kt` 的共享控件不带滚动修饰符。
- **"节点存在 ≠ 可见/可交互" 集齐三个变体**(合并语义树 / 横向滚动视口外 /
  纵向滚动视口外),已在 `android/README.md` 并成一张表。前两个表现为"点了没
  反应",第三个表现为"组件不可见",看着像三件事,规则只有一条:查到 tag 只
  证明它被组合了。
- i18n 漏洞补上:`test_gui_i18n.py` 只扫 `gui/` 与 `gui_qt/`,`padpd_mobile/`
  的 `tr()` 在所有守卫之外。同样的 AST 扫描现在也跑 `pages.py`。
- 验证:桌面快车道 394 passed / 17 skipped;Android run 19 三 job 全绿。

## 2026-08-23 · Android Phase 3 第一页:波形工作台真机跑通

- 第一页端到端在设备上通过(run 15 全绿,10 条设备测试 + 26 条 JVM 单测):
  启动 → Python boot → i18n 表过桥 → 点生成 → `pages.py` → `services.py`
  → 四张图由 Phase 2 的渲染器画出。**后面八页复用这个骨架。**
- 新增 `padpd_mobile/pages.py`——移动端的 `gui_qt/pages/` 对等物,一屏一次
  过桥。理由是两条硬约束:`wf.config.fft_size` 挂在活对象上,在 Kotlin 侧读
  就得开一个通用属性读取器,把窄名单变成任意反射;而 `"%.2f dB"` 这类精度是
  桌面端定的规格,两端各写一遍必然漂移,且**漂移只表现为"数字看着略有不同"**。
- **i18n 偏离原计划**:不生成 `strings.xml`(Android 资源名不能是中文 →
  只能生成 `s_9f2a41` 这种合成标识符,Kotlin 就读不成句子了;而资源文件唯一
  的独有好处"跟随系统语言"在这个 app 不成立——语言是 UI 里的控件)。改为
  boot 时整表过桥 + Kotlin 本地查表,源码照写中文串。
  `test_mobile_pages.py` 扫描 Kotlin 源码的中文串守 AGENTS.md 那条 i18n
  规则,否则规则对三分之一的 UI 静默失效。
- **Kotlin 块注释可以嵌套**(Java 不能):KDoc 里写 glob 路径的 `/*` 开了内层
  注释,外层一路吃到文件末尾,吞掉整个 `com.padpd.i18n` 包。产出 21 条错误,
  其中**真凶文件只报 1 条,三个无辜文件报 20 条**,真凶那行还排在中间——按
  "报错最多的文件"查会查错方向。已加本地深度守卫(不需要编译器)。
- **"节点存在 ≠ 可交互"第二次出现**:导航栏横向滚动,画廊是第 10 项、在视口
  外;`Row` 不是 lazy 所以 tag 查得到,`performClick` 不报错但触摸落在屏幕外。
  与合并树那次症状完全相同(点了没反应)。点前 `performScrollTo()`。
- 导航栏一次列出全部 10 项,其中 8 项是"尚未实现"占位——**逐页长出来会让
  完成度 1/10 的 app 看起来像完成品**。
- 验证:桌面快车道 379 passed / 17 skipped;Android run 15 三个 job 全绿;
  依赖天花板 workflow 同样通过。
- 详见 `android/README.md` 新增两条坑。

## 2026-08-23 · Android CI 全绿;一个查了七轮的假产品 bug

- Android workflow 三个 job 全绿:26 条 JVM 单元测试 + 7 条设备测试
  (`PyBridgeTest` 14 规格构建/传输、`ChartRenderTest` 14 规格绘制、
  `GalleryScreenTest` 启动→点开→出图)。
- **根因是测试查错了树**:`Modifier.clickable` 隐含 `mergeDescendants`,把子树
  并成一个语义节点;`onNodeWithTag` 默认查合并树,于是行内的 `chart:` /
  `pending:` / `error:` 标签**一个都查不到**。失败信息完全像"点了没反应",
  连烧几轮去查点击分发、协程、状态传播——查的全是好代码。
- **教训:定位要看该出现而没出现的东西**。真正的线索是每行都会合成的
  `expanded:` 标记一个都不在 tag 列表里,而不是任何一条已出现的信息。
- 顺带修掉一个真 bug:图表原本在行的点击区**内部**,点图表会收起自己那行,
  拖图表与渲染器的平移缩放抢手势。点击区改为只有标题行。
- 另一个自伤:诊断用的第二次点击把 toggle 又拨回去,使"点击无效"与"点击有效
  但没渲染"输出相同——**加观测点不能改变被观测的状态**。
- 第三个自伤:拆脚手架时按"起点注释→下一个函数"切区间,把夹在中间的 `Header`
  一并删掉(run 10、11 编译失败)。**删除区间要看区间里有什么,不能只看两端。**
  build job 34 秒挡下,没浪费模拟器——分层的价值。
- 还有一处 CI 空洞:workflow 的 `paths` 没包含 `.github/scripts/`,而 emulator
  job 的全部逻辑都在那个脚本里,导致一次纯脚本修复**根本没触发 CI**,而"没有
  run"看起来很像"排队中"。
- **悬案**:run 7、8 语义树里同时存在"正在启动 Python"与七行条目,而 `caps`
  与 `entries` 由同一个 `onSuccess` 一起赋值,不该共存;run 9 起未复现,原因
  不明,记为未解释而非已修复。
- 详见 `android/README.md`「Compose 测试:`clickable` 会把子节点的 testTag 吞掉」。

## 2026-08-23 · Android Phase 2:Kotlin 渲染器 + 14 种规格画廊

- 模块从 `com.padpd.spike` 改名 `com.padpd`,删除 Phase 0 的探针屏与
  `padpd_spike/`;CI 的 emulator job 改跑 `GalleryRenderTest`,设备侧守卫
  从"Python 能不能跑"换成"每种图表规格能不能构建、传输、绘制"。
- 一个渲染器覆盖 15 个 figs.py 函数:它们只落在四种原语上(多线 XY、散点、
  柱状、带状叠加)。Phase 3 加图表 = 加一个规格构造函数,不碰渲染器。
- 画廊 14 条标注数据来源:`computed`(真实服务路径)vs `fixture`(真实产出方
  是分钟级/需要 torch/需要设备上没有的仪器 CSV)。**一屏像样的图表极易被当成
  "整条链路能用"的证据,而其中一半不是。**
- 跨语言契约三道守卫,坏的方向都是"静默画出空图",所以都做硬失败:
  builder 与 `*_fig` 一一对应(AST 读,不 import);Kotlin 解析 **Python 真实
  产出**的 fixture;fixture 键集必须与当前 Python 产出一致(防 fixture 过期后
  Kotlin 对着昨天的形状继续通过)。
- 一处故意偏离 figs.py:散点抽稀改向上取整,让 `MAX_SCATTER_POINTS` 真的是
  上界(原式 20 万点溢出到 15,385)。渲染无所谓,传输上界必须是界。
- **Kotlin 侧本地无法验证**(无 SDK/编译器),第一手反馈全在 CI。
- 验证:桌面快车道 369 passed / 17 skipped;14 条画廊全部构建成功
  (最慢 three_loop 1.7 s,总 blob 276 KB)。

## 2026-08-23 · Android Phase 1:Python 适配层就绪

- 新增 `padpd_mobile/api.py`(句柄注册表 + JSON 门面)与 `chart_spec.py`
  (figs.py 的 15 个绘图函数移植成图表规格)。**未改 `gui_core/` 与 `src/` 一行**。
- 三个设计要点:活对象(模型/DPD/波形)留在 Python 侧只给字符串句柄;数组走
  float32 blob 而非 JSON(4096 点 PSD 走 JSON 是 80 KB 文本换 16 KB 数据);
  异常以数据返回而不是抛进 Java。
- `call` 同时返回容器本身的句柄——服务函数常返回"数组+活对象"混合的 dict,
  没有整体句柄的话 Kotlin 得逐字段重组。
- `tests/test_mobile_api.py` 27 条,**核心是契约漂移守卫**:断言 DISPATCH 里
  每个名字在 services.py 真实存在、chart_spec 的 builder 集合与 figs.py 的
  `*_fig` 一一对应(用 AST 读,避免 CI 快车道没有 PySide6/matplotlib)。
- 一处**故意偏离** figs.py:散点抽稀改用向上取整,使 `MAX_SCATTER_POINTS`
  真的是上界(原式 200k 点会溢出到 15,385)。渲染无所谓,但传输上界必须是界。
- 验证:全量快车道 352 passed / 17 skipped;适配层在 Android 版本天花板
  (Python 3.10 / numpy 1.23.3 / scipy 1.8.1)上同样 27 passed。

## 2026-08-23 · Android Phase 0 通过(真机实测,五条全达成)

- 真机(aarch64 / Linux 5.10.43):冷启动到 Python 就绪 **178 ms**(阈值 5 s),
  GMP 拟合 **0.63 s**(阈值 15 s),ILA 三轮 **2.31 s**(阈值 30 s),
  scipy 四子模块全过,服务层 0.01 s 且无 torch,APK 43.6 MB。**Phase 0 门槛已清。**
- **预测方向记反了**:计划里估"手机约为桌面基线的 1–3 倍慢",实测反而快
  (GMP 0.31×、ILA 0.75×)。根因是那份"桌面基线"取自受限的共享云 vCPU,不是
  工作站。**教训:基线必须标明测量机器**,否则倍数外推会连方向都错。
- 仍需注意:以上是单次冷跑,连续长作业会热节流;CI 模拟器数字与真机接近是巧合
  (x86_64 + KVM 原生执行,不模拟 ARM),**不可当手机性能的代理指标**。
- 详见 `android/README.md`「真机实测」。

## 2026-08-23 · Android Phase 0:CI 侧五条验收过了三条

- run 11 三个 job 全绿。**标准 1**(scipy 四个子模块全部 import)、**标准 2**
  (服务层导入 0.02 s 且无 torch)、**标准 4**(APK 43.6 MB / 预算 120 MB)达成。
- 顺带确认:`PADPD_DATA_DIR` 覆写在设备上生效(`/data/user/0/.../files` 可写),
  Chaquopy 的 numpy 链的是 OpenBLAS,`scipy.signal` 首次 import 要 1.37 s
  (UI 需预热)。
- **标准 3、5 仍待真机**。CI 的耗时数字(GMP 拟合 0.59 s)比桌面基线还快,因为
  x86_64 模拟器走 KVM 在 runner CPU 上原生跑,没模拟 ARM——**对手机零预测力**,
  不能当性能结论用。标准 5 则是 instrumented test 根本没测(`Python.start()`
  在计时之外)。
- 教训:`android-emulator-runner` 把 `script:` **逐行**丢进独立 `sh -c`,变量、
  `cd`、`set +e` 都不跨行。它让 `cd android` 静默失效、`./gradlew` 在错误目录
  执行,连烧四轮。我有两轮是在修一段**根本没按我以为的方式执行**的脚本——
  排障时应更早怀疑执行模型,而不是只怀疑脚本内容。
- 详见 `android/README.md`「CI 实测结果」与「这个 spike 已经挡掉的坑」(六条)。

## 2026-08-23 · Android 依赖被平台锁在项目声明的下限以下

- Chaquopy 仓库 **scipy 最高 1.8.1 且最高只有 cp310**;选 Python 3.11 时
  pip 找不到轮子会**静默掉回 PyPI 源码包**交叉编译,死在 meson 缺失。
- 由此锁死:Python 3.10 / scipy 1.8.1 / numpy 1.23.3(scipy 1.8.1 要求
  `numpy<1.25`)。而 `pyproject.toml` 声明 numpy>=1.24、scipy>=1.10。
- **实测这套旧版本套件是过的**(292 passed / 20 skipped),说明那两个下限
  是保守值而非真实约束——Android 路线在依赖上可行。
- 结论有保质期:用上 numpy 1.24+/scipy 1.10+ 的 API 会让 Android 构建断掉,
  且报错指不回肇事提交。新增 `.github/workflows/android-deps-floor.yml`
  在天花板版本上跑套件来守。
- 方法论:**不猜版本,让 CI 去列仓库**。加一个几秒的 job 列出 Chaquopy 的
  全部 numpy/scipy 轮子,一次拿到确定答案,省掉反复试 pin 的多轮 CI。
- 详见 `android/README.md`「依赖版本天花板」。

## 2026-08-23 · Android 化 Phase 0 spike 已就位(未构建)

- 结论修正:此前判断"不适合做 Android app",其中依赖与算力两条**不成立**。
  Chaquopy 有官方 numpy/scipy 轮子;实测 GMP 拟合 2.02 s、ILA 三轮 3.07 s
  (104,448 样本,单线程 BLAS),手机上按 1–3 倍算是可交互的。
- 三个白捡的适配性事实(均已实测,非推断):`gui_core/services.py` 导入时
  不加载 torch 也不导入 matplotlib;绘图数据以数组返回,故 Kotlin 可原生
  绘图;`gui_core/paths.py` 的 `PADPD_DATA_DIR` 覆写在 Android 上直接可用,
  **该文件一行不用改**。全项目无 `multiprocessing`。
- 已知能力缺口:torch 在 Android Python 侧无轮子 → `fit_neural`、
  `run_dpd_dla`、PTQ 位宽扫描、ONNX 导出、`codesign_torch` 五个入口跑不了,
  处置为能力探测 + 灰显。
- 新增 `android/`(spike 工程 + `padpd_spike/probe.py`)。**从未构建过**——
  作者环境的网络策略拦截 `dl.google.com` 与 `chaquo.com`。已验证的只有:
  probe 逻辑桌面跑通、三个 `.gradle` 语法合法;`MainActivity.kt` 未编译。
- 五条验收标准与桌面基线见 `android/README.md`;真机数字回来后补一条 LOG。

## 2026-08-15 · Project Cairn 初始化

- 初始化 Cairn 结构:`AGENTS.md`、`CLAUDE.md`(一行 `@AGENTS.md`)、
  `.cairn/config.yaml`、`cairn/LOG.md`。
- 决策:`git_policy: track`(仓库已公开,与本项目公开记录负结果的做法一致)、
  provider 暂缓对接、`language: zh`、`migration_mode: inventory_only`。
- 原 `CLAUDE.md`(80 行操作性约束)按 Cairn 分层重组:高频硬约束进
  `AGENTS.md`,完整陷阱清单进 `cairn/工程约束与陷阱.md`。
- 逐条核对了迁移完整性(20 项),首轮漏了 3 条(LS 不用 SGD、FnWorker
  控件快照、性能数字三处同步),已补回后复核 20/20。**重组类改动要逐条
  对账,不能只看"读起来都在"。**
- 未建 `cairn/ROADMAP.md`——路线图已在 `docs/03_roadmap.md`,不重复。
- 详见 `AGENTS.md` 与 `.cairn/config.yaml`。

## 2026-08-15 · 既有文档体系盘点(inventory_only)

- 清点 README / CONTRIBUTING / CHANGELOG / `docs/` 七篇 / 手册 16 章 /
  文档站,确认均为当前真相,无需搬运或重写。
- 划定 Cairn 边界:既有文档答"是什么、怎么用、结论如何",Cairn 只装过程知识。
- 识别出三项尚无稳定归属的过程知识(C-IM3 六方案比较过程、GUI 死锁诊断
  过程、各阶段选型取舍),按 inventory_only 边界不搬运,留待触发时建档。
- 详见 `cairn/历史文档盘点.md`。
