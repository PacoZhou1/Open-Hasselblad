# 30fps 初始化与短时连续录制已通过；q 已永久安装

最新q两轮通过：22.781秒681帧、另30.306秒907帧，1588次接收/成功处理/实际MOV样本逐项相等；整片首尾和中段均无原生ID/时刻缺口、程序弃帧、丢失或错误。所有成功预处理行数2912、块数91，完整trace无溢出。动态分配后主线程平均分担约1419行，其余各477–510行；等待其他分片由p约10.48ms降至约1.0ms，预处理平均21.2–21.4ms/P95约26.2–27.4ms。直方图保持开启、真实融合采样有效。q保留l初始化guard与原有图像、编码算法；Host真实RAW/边界码字测试中，动态与固定分区的完整预处理输出、padding及直方图逐值一致；设备沿用原NEON对象。此为两段短录证明，不等于无限时长稳定性或全部产品回归。证据：`local-verification/30fps-dynamic-rows-20261117q/device/q-two-trial-summary.json`。

两次较长短测后已完成q持久交付：装机24/25/30各106/118/170帧通过，回放/暂停/菜单/照片恢复通过；一次原厂正常重启已验证自动加载q，重启后30fps另141帧通过，最终恢复q照片取景与保活。物理断电重启未测试。下列失败记录是保留的历史实验，不能读作q最新结果。

p优先级实验已完成并回滚：660次作用域均实际从nice0提升到-8并成功恢复，各pool线程实际-8，无系统调用错误/冲突；但3.014秒处仍缺原生ID845。因此不能把单纯nice调整称为修复。详细四路计时显示，part0平均6.87ms，其他三路平均12.38/12.94/12.74ms，主线程另等10.48ms；缺口前三帧part0只用6–10ms而慢分片用28–42ms。下一受控候选q保持原数学和编码并行，只将固定四等分改为32行动态领取任务，并先验证逐行覆盖及完整像素/直方图一致性。证据：`local-verification/30fps-prepare-nice-20261117p/device/priority-trace-validation.json`。

o异步复制对照已完成并回滚：22.159秒中，原生ID859至1519的661次回调全部连续；但仅444帧成功写入，217帧因自有源槽满而弃帧。后台把预处理34.345ms与编码提交15.410ms串行执行，合计49.757ms/帧，与约20fps实际吞吐吻合；回调复制自身平均15.283ms。这一版不发布。它提供了本片源交付连续的证据，同时证明不能把重活简单移到单一后台线程。直方图正常96份、内存准入通过，原有并行处理版n保持冻结，下一步只针对其调度长尾做受控试验。双trace证据见 `local-verification/30fps-owned-copy-20261117o/device/o-trace-validation.json`。

最新验收标准：用户接受小范围首尾掉帧，中段必须连续。n逐帧证据录制完整22.365秒，668帧全部成功写入、程序弃帧/丢失/错误均0；但10.28秒处原生ID1240直接跳到1242，未收到1241。668条记录全部提交、无溢出、无回调重叠或乱序、无坏格式，因此此处确为进入自有处理前的交付缺口，不能只当作旧桶统计误报，也尚不能区分传感器、ISP和驱动的责任。详见 `local-verification/30fps-native-trace-20261117n/device/trace-validation.json`。

n预处理平均24.68ms、最大56.197ms；59/668帧超过33.333ms。其余自有handler开销中位约26µs。缺口前出现过52.317ms长帧，支持同步回调积压假设，仍不是唯一因果证明。直方图正常累计102份，未关闭。完整停止和回滚已通过，永久版仍为17b。

本轮实现了源码修复，并进行了三次全新 owned camera-service 初始化、三段机内 ProRes RAW 录制。初始化均通过，实际记录到 `current39=255 / init_property5_admitted / bits_read=1`，各代 source 持续存活，无原生 SIGSEGV 或 active error。直方图全程开启并有真实融合采样。**这不是相机物理关机重启验收，也不是持续30fps零丢帧验收。**

## 保留的初始化修复 l

源码：`native-video/experimental/30fps-init-fix-20261117l/fps_guard_session.c`。

冻结 DSO：`bc5df942ffc0b3aeb637c46fdeffdef70776a3d16aad8977c89597aac0efe5c9`，199264B。

在已有自有 descriptor 接口增加 stream-info 边界处理。current255 时，只对已核对的 PDAF init_filter 调用点提供原厂完全相同的12B统计格式；bitdepth来自真实 HB cache。逐帧 pre_filter 等其他未就绪查询返回错误且不写输出。current0–27 时原参数、原返回值交原厂函数。完整976B关键指令 pin 和原有 descriptor/ops 校验约束固件版本。

没有修改原厂机器码、构造跳板/影子 context、写 native context、扩大模式表、提前调用 SetMode 或修改图像处理/传感器时序。它明确属于 **owned callback interception**，不是对原厂库源文件的修改。

Host：297项格式/边界/原样转交检查，ASAN/UBSAN通过；仅一个guard TU重编，110项导入和版本、exports、DT_NEEDED与冻结17i30一致。最终 AArch64 产物已独立确认正确捕获调用方 LR。

## 实机结果

| 测试 | 实际录制 | 初始化 | 录制结果 |
| --- | --- | --- | --- |
| l，source27450 | 8.039s，seen240、写239 | FF例外见证PASS | bucket1有一次 input-slot stage2丢弃；源gap桶均0 |
| m，source12238 | 12.194s，seen362、写360 | FF例外见证PASS | wait3/recovered1/timeout2；bucket8源gap2、bucket11丢2；不能裁成前8秒PASS |
| 同m，低干扰，source24306 | 17.216s，seen513、写511 | FF例外见证PASS | wait2/recovered0/timeout2；首桶与中途bucket5存在源gap，尾部亦有丢弃；整片FAIL |

三片均 lost=0、writer error=0，正常完成停止和返回照片。MOV样本数量由真实moov读取，标称30fps由固定1000/30000 PTS产生，**不能用MOV标称帧率或有drop时的kept-span比值替代真实source连续性**。

证据：

- `local-verification/30fps-init-source-20261117l/device/observe17l30-evidence-summary.json`
- `local-verification/30fps-flow-control-20261117m/device/observe17m30-evidence-summary.json`
- `local-verification/30fps-flow-control-20261117m/device/low-interference15/low15-evidence-summary.json`

## m流控实验不是已通过的发布修复

m仅将无空input slot时的立即丢弃改为现有condvar的一次2ms期限等待，原输入槽归还仍完全由硬件 `frame_empty` 回调负责；未加池或提前释放。冻结 DSO `8cbb7a55b865ae8f194ffd504f3cdaa7130d401f5a02228c49cd522416f710ce`，199952B。3类pthread/ASAN/UBSAN检查通过，ABI未变。实机有一次成功取得槽，但另两次超时；recovered不是单独的最终写入证明。该实验没有消除持续录制缺口，因此暂不发布。

旧测试runner每轮启动约33个外部程序，名义1s循环实际约3–4s，导致8s目标延后发stop。低干扰对照已改为builtin read/case确认录制、sleep15期间零状态/SDK/文件采样、host每2s仅读done。它仍有中途源gap，所以不能将全部缺口归给旧runner。新的停止请求至完全停止仍存在延迟，17.216s完整保留计分。

## 尚需处理的数据流问题

已明确区分两个机制：1. encoder input三槽全busy时，准备阶段EAGAIN丢弃；2. callback之前已有source ID/time缺口。输出pair由harvester释放、input由frame_empty释放，不能混为同一种槽，也没有证据可提前清busy。现有峰值只能说明瞬时积压，不能唯一归因SSD、CPU或缓存同步。

候选下一步是先减少RAW回调内的处理阻塞并审计队列所有权；若使用已有自有源缓冲做异步处理，必须测实际内存余量、保持FIFO、携带源时刻的曝光/WB/直方图语义和完整stop/drain，绝不能把借用的native指针交给异步线程。尚未实现或验证该重构。

另有条件性既存问题待单独处理：HAL若直接返回-EAGAIN，底层可能已清input busy，而上层仍将同一fs重试；本次没有证明发生，不将它当作已证丢帧根因。

## 最终设备状态

每次试验均完整回滚。最终实际为17b照片取景、source0、无错误、Low、screen idle0、保活健康；原i24文件恢复、l/m system库移除、system只读、永久启动项17b不变。所有ownership交接期间host factory请求为0。没有发布或永久安装未通过连续性测试的候选；源代码、构建配方及原始失败证据均保留。
