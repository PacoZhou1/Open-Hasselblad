# 机背视频 HDR：证据和边界

这里只使用本机已保存的输入。下文实机结论来自操作者保存的日志和 PNG；桌面 Qt 的结果另列。没有改变原厂服务、屏幕设置或相机文件。

## 1.3.16.2 的表和申请

在 [BrowseView.qml:45](../../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/BrowseView.qml:45) 中，原厂相册根据 **列表或网格是否可见** 设置 Constants.hdrRendering，未要求 LUT 先 Ready。[FlickablePreview.qml:747](../../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/FlickablePreview.qml:747) 的 playback 窗口据此显示，窗口自己创建 Lut 并绑定 Constants.hdrFullsizeLut。该绑定可早于窗口可见；收到表和提出屏幕请求没有严格先后保证。[Lut.qml:34](../../../../../resources/gui-resources/62/qt/qml/com/hasselblad/luts/Lut.qml:34) 在 none 和 invalidated 时都给 Image 空 URL。

以下为本机提取件 camera-gui（SHA-256 前缀 b1b643cb36176cd5）的静态定位，地址仅定位代码，不执行固件。面板路径见 [PANEL.md](../PANEL.md)。

| 定位 | 含义 |
| --- | --- |
| PanelMonitor 构造 0x10ea758 | 默认 panelHeadRoom=3.0，hdrFullsizeLut 初设 kLutNone。该值既非曝光范围，也非硬件确认。 |
| CommonConstants::hdrFullsizeLut 0x16963b8 → PanelMonitor::hdrFullsizeLut 0x10eb4b8 | 若当前值等于 kLutNone，getter 触发 enableLut(3)，立即返回当前值。kLutNone 与 kLutInvalidated 分别由 0x16963e0、0x16963d0 返回。 |
| WaylandMonitor::enableLut 0x10f0148、queueLut 0x10eeb00 | 按用途去重，有可用输出才排队；输出准备好另有调用点 0x10ee9b4。用途 3 的原厂查表请求对应 (2,2,0)。循环读空属性不会强制重试。 |
| WaylandMonitor::eagleLutCompleted 0x10ef638、eagleLutInvalidated 0x10efd70 | 上交有效表或空对象；完成路径刷新余量并排下一次更新。 |
| PanelMonitor::onLut 0x10eab38 | 非空时组装带版本的 LUT 地址；空对象写 kLutInvalidated。再分派 setHdrFullsizeLut，发变化通知。 |
| CommonConstants::setHdrRendering 0x1693e38、syncHighBrightnessMode 0x1694258 | 另行更新 UI/快预 LUT，请求主窗口渲染同步；该 setter 不直接生成全尺寸 HDR 表。 |

**判定**：none（实机 image://lutstore/-）是尚无表，不能判为“不支持”；invalidated 是旧内容撤销。两者均不可显示。门控先验证双图、当前页面、主窗口、独占和帧身份。仅收到变更、同窗 LUT 实际加载、尺寸有效、资源与其来源匹配后允许显示。若无有效表则释放；一次无表只能证明本次未获有效内容。若需定位，按同一进程和动作时间看 Creating LUT → Lut received → New LUT → 图层 swap，并单列 Weston 请求、实际 10 位平面和物理测量。余量 3 或屏幕申请成功都不能替代这几项。

### 原厂合成器条件和时序

本地 eagle-backend.so（SHA-256 前缀 7d393c1b0cfecca3）中，EagleOutput::repaint (0x96e40) 合并各客户端请求；VSyncControl::repaint 在本轮平面上执行 eagle_fb_is_10bit 并取逻辑或 (0xa2274–84)，在 0xa27d0–0xa281c 判定。客户端请求 2 映射内部值 1（高亮），若无任何实际 10 位平面则拒绝；请求 1 映射内部值 2（普通），若出现 10 位平面则拒绝。冲突值 3 直接拒绝。拒绝记录 Brightness inconsistency 和客户端内部值，清空该轮 BufferSet 的待提交图层。vsyncWorker 在 0xa349c 再检查 10 位，按需更新场景及显示模式。

窗口名没有参与此判断。满足条件需要当轮有 10 位平面，无须此前一次 Qt swap；反过来，Qt 的 frameSwapped 并不证明 Weston 最终交付。此检查与客户端是否已有表没有等价关系。

queueLut 内调用 Wayland 的发送接口，但不主动 flush；flushWayland 调用出现在输出就绪、表完成、registry、事件和连接回调。以下本地旧日志可见普通取景期间也有下发表，不能把间隔当作固定耗时。两段的收到时间都接近显示输出变化：

- [12/09 请求](../../../../../local-verification/video-standby-usb-noise-20261209/fast-wake-device-stage-v2/native-current.log:11911) → [Weston 完成](../../../../../local-verification/video-standby-usb-noise-20261209/fast-wake-device-stage-v2/native-current.log:13651)：隔 12.289s 收表，实际填表 10,749μs，期间仅见普通模式，紧邻输出停用。
- [12/13 请求](../../../../../local-verification/shutter-20261213/cam.log:21312) → [完成](../../../../../local-verification/shutter-20261213/cam.log:21797) → [收到](../../../../../local-verification/shutter-20261213/cam.log:21855)：隔 3.173s 收表，填表 23,461μs，紧邻显示模式切换。

## 各候选

- B6/C1 借用已显示的原厂相册单张上下文。两张纹理均 Ready，但 ShaderEffect.status 在机身实测保持 1（Uncompiled，枚举 0/1/2）；原厂同窗也是 1。B6 等待 0 造成假阴性。C1 补记 frameSwapped；只有状态 2 直接判错。swap 说明窗口发生提交，不证明面板实际显示正确像素。
- C2 使用同客户端独立 playback 窗口。c2_gate.py 保留 B5 两处申请照片预载的原条件；短时将实际 active 改成原请求且未停用，等待旧 Loader 退出。恢复时去掉临时 Binding，进入前无预载则保持未预载，原来有预载或期间出现有效申请则重新加载。保留主窗口视频控制条、按键处理和 SDR 图层。默认 active=false，支持的播放器通知仅暂停、终帧。C2 机身出现成对图片未等到 ready 的超时，未申请 HBM。
- C3 通过 c3.build 在内存变换 C2，不改此前文件。修正恢复播放时 current 重入；失效表可以先申请，空表则不申请。原机 [C3 日志](../../../../../local-verification/recovery-20261216/20261216c3/on3-after.log) 记录 60ms 双图齐全、none=true、requested=false、H=3，因此未触发申请。C4 由集成方扩展空表申请条件。
- [C4 首次](../../../../../local-verification/recovery-20261216/20261216c4/on4-late.log) 和 [再试](../../../../../local-verification/recovery-20261216/20261216c4/late-wood184.log) 均为有效申请但未得到表，951/952ms 回退，恢复 Loader 后 714/691ms 原相册预载完成。没有实际图层时不为等表长时间持有高亮。
- [C5 同 PID](../../../../../local-verification/recovery-20261216/20261216c5/table-album-ready.json) 照片相册收到 LUT/3-3，再过 66ms 换 LUT/3-9，回取景保留 URL，但 H 变回 3。其后 [首次视频帧](../../../../../local-verification/recovery-20261216/20261216c5/prearmed-after.log:8) 已 swap，71ms 后正常切换至 LUT/3-31、H≈2.9565，原逻辑把仍保留旧表的 Loading 状态误判为资源丢失。
- refresh.build(name,c5bytes) 不改原申请条件。在首张正确的 28×28×28 全尺寸表提交后，允许同窗同类表按原厂 retainWhileLoading 更新，最久 500ms；只有新表状态 Ready、来源匹配才能记作新表提交。退页、失效、资源错误、退回普通模式仍立即撤销。独立 [异步回归](../../../../../local-verification/recovery-20261216/audit-hdr/stream/refresh.json) 17 次通知各回收一次，连续更新全程未隐藏，超时 500ms。C6 的初始窗口和申请由集成方处理。
- C2/C3 显示必须同时满足：视频相册安全、机背可见、未抢占其他请求，原照片窗口已退出，文件同会话/请求/代次/相位，972×728 两图同窗、原厂 LUT Ready、有效下发表匹配、非错误的着色器。原厂申请前 1.8s 资源等待，申请后 950ms 首帧守卫，显示最长 10s。撤销时先隐藏窗口恢复 SDR，再取消自己的请求；等待主窗口提交或最多 4×65ms 后恢复照片加载。异步状态看 restored 后的 restore-loaded，不把刚恢复 active 但 item 仍空误判成完成。
- 窗口声明不接焦点与输入；离屏插件仍可能尝试激活它，候选要求恢复主窗口焦点，失败时退回。离屏事件直接发主窗口，实际触控、实体键、菜单、原生图层顺序仍需机身复核。没有调用全局 setHdrSurfaceFormat、自动亮度或背光接口，窗口标题不能证明位深。
- 独立 VideoPanel.qml 原型是**已授权**上下文的消费器，不申请 HBM。实现动态帧只保留最新候选、超时退 SDR、暂停/终帧保持、释放后回执。未接入 C2/C3 实时播放。

## 复核

项目根目录使用 .venv/bin/python -B 运行本目录各脚本。只在 [离线输出目录](../../../../../local-verification/recovery-20261216/audit-hdr/stream/) 生成结果。test_c2.py、test_c3.py 以 B5 原始 UI 和原厂 HblLoader、Lut.qml 编译，并用 Qt 软件场景图、模拟环境和真实 PPM 执行交互。test_stream.py / test_b5.py 验证旧原型消费契约。test_observe.py 验证信号观测，不验证硬件。

| 证据 | 结果 |
| --- | --- |
| [c3.json](../../../../../local-verification/recovery-20261216/audit-hdr/stream/c3.json) | 19 次通知全部单次回收，播放/寻位/返回/键盘事件各一次；无 current 绑定循环，预载恢复。覆盖失效表续接、超时、无表、缺图、撤权、离页和恢复播放。 |
| [transaction.json](../../../../../local-verification/recovery-20261216/audit-hdr/stream/transaction.json) / [b5-state.json](../../../../../local-verification/recovery-20261216/audit-hdr/stream/b5-state.json) | 分别 28 组和 8 组，释放无漏无重复；动态测试为模拟时序，不是播放帧率。 |
| [card-geometric.json](../../../../../local-verification/recovery-20261216/audit-hdr/stream/card-geometric.json) | 原机 C1 四张图，按实测 H=2.9565000534、机背 180 档表，图层宽高 1024×766.946502、原点 (0,1)。每张全部 785,408 像素量化后与参考 RGB 最大差 1 码。8 与 18 同底图由拍摄计划给出，18 的零增益文件另验。高增益 >0.125 的 14,292 像素全提亮，平均 +18.9932，零增益区域不变，差值相关 0.9997136。这里只是 8 位图层回读。 |

compare_card.py 是粗采样比较多组 LUT 的初筛；card_geometry.py 按 Qt 整数居中规则和精确双线性采样做逐像素复核，用后者作误差结论。默认读取 C1；其他组以 --folder 指定 PNG 目录、--source 指定 PPM 目录、--h 和 --lut 指定当次余量与表、--card 回读编号 源编号 指定帧、--out 指定独立报告名。回读包含保存 PNG，约 1 秒耗时，只用于单帧诊断。
