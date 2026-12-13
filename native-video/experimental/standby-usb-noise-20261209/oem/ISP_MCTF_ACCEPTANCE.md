# 原厂 ISP 降噪：独立取景分支的首轮验收

验收边界来自本地 r 配置与原厂固件。实机启动试验见末节；尚未测得降噪效果。

## 输入格式、缓冲与上游

| 路线 | 输入到输出 | 人工或原厂图缓冲 |
| --- | --- | --- |
| 原厂 `still_4x3_16bit` | GDC → `async_mctf` → 下游；1600×1200 NV12，行对齐 256，50fps | 5 + 5 |
| 原厂 `still_4x3_16bit_cht` | 物理 SOUT1 → `async_mctf` → shadow／编码代理；1300×970 NV12，行对齐 256，60fps | 5 + 5 |
| r/25 group13 稳定路径 | 物理 SOUT1 1300×970 NV12 → `color_null` 显示、`vot_copy` 复制 1280×960 到 VOT | 原 6 + 3 保持不动 |
| 独立探针 | 与 VOT 同参数取 1280×960，x=10、y=4、独立拷贝 → `async_mctf` → null 显示接收 | 原候选 3 + 5 只有静态生成证据。首轮采用 OEM 的 5 + 5。 |

5 + 5 的新增可见图缓冲共 18,432,000 字节（约 17.6 MiB）。它不含 HAL 参考帧、运动向量、对齐和通信池，因此用它做内存下限，不作容量承诺。OEM 的 5 + 5 在相近尺寸和更高的帧率已有静态契约；何时被保留、复制链的实际吞吐，以及 group13 是否有可用 MCTF 硬件上下文，还须观察。`mctf_eng_create` 中 `0x1c1588/0x1c15ac` 对输入输出各建内部队列，但其队列参数不等于外部图缓冲数量。

AUTO 首轮仍固定 1280×960 NV12，UV 均匀偶数对齐，输入、输出匹配，且不用可变分辨率。MCTF HAL 有“尺寸变化必须是首帧”检查；拍照与视频切换、放大和其他动态尺寸留到建立稳定退出证据之后。当前 group13 有 ISO 和 sensor FPS metadata；不假定带有全部 stock IQ 参数、运动估计或 MCTF 子设备。`E2_SUBDEV_MCTF is not valid`、无法获取 IQ 对象、输出尺寸异常、buffer outstanding 或无法退出时，回到 unchanged r；禁止用替换 IQ 或改 sensor register 绕过去。

现在基线 `color_null` 回调只在现有预览网格未对齐时才会原地处理色带。首轮需要已有网格对齐，或者同帧保存 MCTF 输入再对照；仅仅增加同一 SOUT1 的一个独立拷贝，不能承诺它在未对齐时读到的像素已经过 `color_null` 修正。试验可以丢掉新支路；原来的 VOT、LCD、RAW 和颜色逻辑不换路。将来若使用降噪代理，须把它显式排在有效校正之后。

## 证明硬件真的工作

`libdcam_plugins_AIO.so` 中 `_update_mctf_bypass_state` 在 `0x1ba5ec–0x1ba650` 查 ISO metadata 并与原厂给的两个门限比较，`0x1ba67c–0x1ba6d0` 查 sensor-FPS metadata，把 rational 换算为帧率，与原厂 `frame_rate_bypass_ctrl=100` 比较，判定超过或等于门限为帧率绕过。保留 OEM 阈值 `iso_bypass_ctrl=800,1600` 与 `support_bypass=true`；首轮用明确高于两门限的机内实际 ISO 3200 及固定 25fps，以避开边界，随后用 ISO 200 对照。显示值须与 native metadata 对上。额外的 `DCAM_FILTER_ASYNC_MCTF_BYPASS` 会参与最终状态，不能凭菜单 ISO 判断是否在滤波。

真正启用的最低证据是本会话、新节点的 `mctf bypass: 0`（同时记录三个原因），可用 MCTF engine／硬件且确实有完成的输出。有帧也可能只是 bypass 转发；因此需要检验 MCTF NON-bypass 输出码值与同源的 OFF 或输入分布不同，并且亮度／色度随时间波动下降。不要打开 `dump_mctf_ref` 或全量 IQ tuning dump。不要把用户正在看的 VOT 或屏幕抓图当成新支路的输出。

## 最小实机步骤（初次不录制）

1. 先用现有临时本地配置的单一设备所有者，准备原 r 返回路径。记录稳定的当前取景、模式、帧速、机背与 GUI 状态。先试 OFF *只加独立复制和丢弃接收*，固定 M、25fps、明暗均匀的中灰测试面；不需要碰录制。核实 RAW 源心跳和屏幕仍正常、重复退出后没残留，再启动 AUTO；不要直接改永久项。
2. 枚举这次运行的 native debug XML；先证明动态 schema 有 null 接收器的**实际** `<运行时名>_basic-inport0Dmp`，或匹配 MCTF 输入的个别端口。`x2v_nr_sink` 是配置中的 filter id，不保证 runtime selector 名相同。仅以 null 接收输入为输出样本，其 generic listener 在丢弃前观察。没有真实 selector、全局 dump 路径无法排除双触发，或只能看到 `color_null` 时，就保持只读日志，不从其他位置猜。参照本地 `research/full-fov-pipeline/disp-null-portdump/README.md` 与 `diagnostic-paths/README.md` 的既有单端口、异步有限帧处理。一次只开一个已证明的端口，初次 `total=1`，帧写出、保留对象真正释放、解除采集后才停流；`ACK`、文件长度、watchdog 时长都不能单独代替 drain。
3. 单帧贯通后，只在稳定亮度和固定快门、实际 ISO 与帧率下，从 OFF 与 AUTO 各取 8–12 帧。用 timestamp/帧号证明序列单调、NV12 的两平面／尺寸／stride 一致。同场景平场统计每像素的跨帧噪声；保留亮度与色相的对照，用斜边和小范围平移观察细节和拖影。另观察十余秒输入与输出持续和使用内存回落，再退回拍照、重进 25fps。此时只证明硬件代理降噪闭合；RAW 录制和 30fps 的吞吐各是后续闸口。

原厂依靠 `still calibration → DBPC/RDNS → DSP` 的部分是从 Bayer 出发，MCTF 这里读的是已经解拜耳的 NV12。它即便通过，也不会降低 ProRes RAW 里面已经存在的 ISO 颗粒。是否能复用 Bayer RDNS，要先找到匹配 MODE21 的输入尺寸、黑电平、校准对象和 native FROG contract；给原厂 still 的 11656×8742 split window 喂 3920×2946 不成立。

## 2026-12-09 实机：OFF 未通过启动

用 r 原服务、原库与独立的 25fps 临时配置测试。只连接额外复制和空接收，录像入口在试验脚本内禁用，未装入 AUTO。机身原厂服务正常退出；试验服务完成 source adapter 初始化（返回 0），记录到打开被替换的 `.sp`。其后 DSP 结束，未出现控制脚本的 `owned_ready` 或任何新支路产帧证据；40 秒后结束候选并恢复原厂拍照。恢复后 r supervisor、拍照就绪和 `active_error=false` 已读回。无本轮新增 tombstone。

原始日志：`local-verification/video-standby-usb-noise-20261209/isp-device-stage/off-{service,session}.log`。这一轮未到 group13 实际出帧，更未启用 MCTF。

随后以相同的临时启动器、25fps 和曝光设置，只换回原样 `.sp/.conf`。原配置正常进入取景，RAW 计数 106→222、彩色 68→184，约 4.6 秒内各增 116 帧；正常退出拍照。这将差异收窄到新增支路的配置与初始化，不能仅凭日志断定是其中哪条声明。

随后从轮转的原厂相机日志找到直接原因：`CamStream` 拒绝在已经连接 `listen` 消费者的 `liveview` 流后再接 `x2v_nr_copy`（push）。紧接着 `cam_stream_profile_load` 报 `-1001`。这不是滤波器的吞吐问题。

v2 在配置里保留 `vot_copy`、`color_null` 的相对顺序，将 `x2v_nr_copy` 插在监听器之前，其他图还原后逐项等同 r。这轮先跑 OFF，确认新端口真实出帧、退出正常后再做 AUTO。

## v2 后续实机：独立支路启停通过，降噪效果待证

- OFF 在 25fps 上收到了真实的 1280×960 NV12 首帧（源 PID 25927、帧 536）；原有 RAW 和彩色计数各增加 118。测试正常退出并恢复 r。
- AUTO 的原厂 e2_MCTF 引擎建立成功，独立输入和输出均接到 1280×960 的帧 556。同期原有 RAW / 彩色计数增加 116 / 117，机内曝光日志显示 Video ISO 12672。测试正常退出，曝光设置还原。
- `update mctf bypass state to [1]` 是原厂旁路控制请求。静态代码显示每帧有效状态还取决于帧上的 Video ISO（tag 0x3ee）和 sensor-fps rational（tag 0x58f）。当前日志没有最终输出级 `mctf bypass: 0` 或同源像素对照；不能凭有帧断言已降噪，也不能凭这个请求断言每帧必然直通。原厂 still 和试验视频启动都曾报告无法读取 `DCAM_FILTER_ASYNC_MCTF_BYPASS`；仅凭这条共有提示不能当根因。
- 仍未切换机背显示或 ProRes RAW 数据。继续验证时优先读真正送入 MCTF 的同一帧 metadata、模块最终判定，再做 OFF/AUTO 的低照度实物对照。证据在 `local-verification/video-standby-usb-noise-20261209/isp-device-stage-v2/evidence-{off,auto}/`。
