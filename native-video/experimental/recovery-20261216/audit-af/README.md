# 2026-12-16｜防抖与连续 AF 离线复核

截至 A6，仅分析本地包、旧片和主线已保存的回执。没有单独连接相机或更改设置。结果在 [audit-af](../../../../local-verification/recovery-20261216/audit-af/)。

**防抖。** [12 月版本对照](../../../../local-verification/recovery-20261216/audit-af/packages.json)中，所有带会话脚本的包均启用 20261117b 运动库；13b 是增量包。17a→17b 新增按片锁存导出偏好，录像模式策略未变。接收器在开始、结束分别调用 `x2v_motion_recording(1/0)`，与 `x2v_motion_begin` 是否生成旁车分开。正常录制用 Half(1)；关闭视频防抖走 Normal(0)，保留原厂启用、供电和强制模式约束。预览依赖原厂状态，刚进入时可以是 Normal。模式位掩码 2 表示 Half；`ibis_active_observed` 只统计 Active(2)，不能用作防抖成败判据。代码见 [运动策略](../../gyro-export-20261117b/motion_capture.c#L192)、[原厂重判](../../gyro-ibis-20261117/motion_probe.c#L85)。

- [Z6 进视频中](../../../../local-verification/recovery-20261216/device/z6normal.json)为 Normal、AF Idle，此时 backend 未就绪。[Z6 稳态及录中](../../../../local-verification/recovery-20261216/device/z6-clip.json)同源 4753 已为 Half、RunningCont。现有片段未证明防抖模式变弱，也没有同机同动作手持增益证据。
- [历史原生位移](../../../../local-verification/recovery-20261216/audit-af/historical-motion.json)：065441 录 1,883 帧、2,769 次 Half 位移，44.06 Hz；070542 关闭时 143 帧、0 次位移。054749 模式回调在首帧后约 3.585/6.115 秒切换 Normal/Half。导出关闭时没有自动位移查询，旧 `responses` 不代表新数据。位移、陀螺轴和相位未标定。
- [同宽静机光流](../../../../local-verification/recovery-20261216/audit-af/historical-optical.json)：052220 早期停车试验 23/23 帧，最大纵移 46.82 px、旋转跨度 0.308°；054749 正式策略 5/6 帧，最大纵移 0.038 px、旋转跨度 0.00355°，暗帧 40 未计入。停车模式不能作为正常关防抖对照。完整手持验证沿用[固定镜头、曝光及轴向动作](../../../../research/ibis-video-20261117/MOTION_CAPTURE_PLAN.md)，同帧率、同裁幅比较旧版与候选，保留配套机身运动量与画面位移。

**连续 AF。** 14h 文件通道 18/20，Q/S 21/20、Z6/Z8 23/20，A1–A6 25/25；超额是累计使用时的风险，不能单凭静态数量归因。A1 引入空闲复查和文件实读。A4/A5 同一 PID 暂失再返回会提前解除保护，部分代理状态缺失也会误判已空闲。A6 接入 [fence.py](fence.py)，失联时撤销旧观察及延迟回调，同 PID 返回仍需 AF Idle、四个忙标志明确为假、没有旧目标且原始帧继续增加。真换 PID 沿用原有处理。

[A4](../../../../local-verification/recovery-20261216/audit-af/replay-a4.json) 与 [A6](../../../../local-verification/recovery-20261216/audit-af/replay-a6.json) 包内函数配模拟时钟重放 20 场景：修正 7 个误放行点；正常静默 1.5 秒后恢复，菜单、MF、旧目标、忙状态仍阻止抢占。并非 Qt 真机验收或现场根因复现。A3–A6 的 50-human/gui.json 仍为 photo/down 旧快照，不能据此判断录中 AF。

**复现时最小采样。** 同一 PID 下对比预览、首录中、停录后、续录、唤醒与重进；对齐 `motion-status.json` 的 pid/mono_ns 与 `position-status.json` 的 responses/last_mono_ns 增量（状态约每秒刷新）。对焦卡住时用已有 GUI 的唯一 `votdiag<数字>`，核对消费 token，约 6.5 秒后取匹配的 `vot-diagnostics.json` 与 `video/video-afc.log` 尾部；结合原厂 live_view_state、focus_mode 与 af_status 区分离开取景、未归还目标、请求忙和工作进程退出。

本地复查（仓库根目录）：

```sh
python3 -B native-video/experimental/recovery-20261216/audit-af/replay.py 20261216a6
python3 -B native-video/experimental/recovery-20261216/audit-af/packages.py
python3 -B native-video/experimental/recovery-20261216/audit-af/motion.py local-verification/gyro-ibis-20261117/*065441.motion.json
.venv/bin/python3 -B native-video/experimental/recovery-20261216/audit-af/optical.py local-verification/gyro-ibis-20261117/*054749.sparse
```

位移脚本读取同名 .motion.displacement，.frames/.ibis/.imu 可选，亦可单独读 position-status.json。画面脚本接受同帧率本地代理或含 FRAME_*.png 的目录，报告不能跟踪的帧；不推断真实手持收益。
