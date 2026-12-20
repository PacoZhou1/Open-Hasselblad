# 高光、机背 HDR 与 8K · 2026-12-16 离线复核

**回放有可复用通道，取景未证实；现有固件没有找到 8K 23.976p/24p 档。** 本次只在 Mac 上使用已提取固件及既有录像，未改录像、播放器或相机。回执：[原厂着色器实跑](../../../../local-verification/recovery-20261216/audit-hdr/photo-bridge.json) · [固件模式复核](../../../../local-verification/recovery-20261216/audit-hdr/modes.json)。

### 机背回放

补充：[原厂页面权限、渲染线程与 Weston 审核条件、下次只读采集步骤](PANEL.md)。

[A9 暂停亮点、高光保护修正与 Log 实拍输入范围](PAUSE.md)：18 帧近顶区域误差修正后最多 0.5 码，暂停画面逐字节不变。仅离线候选，窗景绘制开销另验。

[高光平台捷径反例](PLATEAU.md)：phase_flat 在高增益品红渐变出现 77 码差，建议优先验精确版。

- 固件 1.3.16.2 的 `system/etc/dispalgo/ab_{mp,evf}.json` 中 `hdr_display_en=0`，对应 `*_pb.json` 为 1。照片的 [独立 playback 窗口](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/FlickablePreview.qml:747)有自己的 GL 上下文和颜色表。[HblImageShader](../../../../resources/gui-resources/3/qt/qml/app/qml/components/HblImageShader.qml:41) 用 P3 γ2.2 底图，转至 2020 色域，按 panelHeadRoom 加权合成对数增益，再按屏幕余量归一、转 HLG、查 3D 表。机背与取景器各有 6/5 档 28³ 的 10 位 HDR 表，另有缩略图及 SDR 表。以上为静态配置，不代表实测亮度。
- [引导视频](../../../../resources/gui-resources/3/qt/qml/app/qml/MainContent.qml:658)在创建窗口前设置表面格式，退出时[先关 HDR 再延迟 50ms 切回](../../../../resources/gui-resources/3/qt/qml/app/qml/mainmenu/FirstTimeGuide.qml:305)。它的 video.frag.qsb 只采样外部纹理并乘透明度；[连网格也会触发开关](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/BrowseView.qml:45)。打开 hdrRendering 不能证明看到了 HDR。当前播放器给普通 Image 的是 sRGB RGB888 PPM，分支应在 [prr_view 的 SDR 映射前](../../../../local-verification/next-20261215/play/overlap-guard/src/prr_view.c:40)。

### 实拍检验

Apple M5 Max 离屏运行固件 `photo.frag.qsb` 内置 GL330 版本。独立计算对照 33 组颜色表，最坏差 0.744 个 10 位码以内；SDR→HDR→SDR 着色器输出逐码一致。六色块直接把 sRGB 当 P3 底图最多偏 50.98 码，先转 P3 后约 1.46 码。对原有三段 ProRes RAW 各解码 12 帧、分析 0/5/11 帧，输入哈希不变。

| 同一线性画面送原厂 3D 表 | 九帧高光 P99 最坏误差（10 位码） | 972×728@30 理论输入 |
|---|---:|---:|
| P3 底图 + 增益图，均按 8 位 RGB 量化 | 1.864 以内 | 127.4 MB/s |
| 预合成 HLG，单张 RGB8 | 3.355 以内 | 63.7 MB/s |
| 预合成 HLG，单张 RGB10_A2 实际打包 | **0.917 以内** | **84.9 MB/s** |

条件：模拟 H=2、机背表 sdr_ref_white=180；相对未量化的同一映射逐像素取 RGB 最大绝对差。双图参数为实验值：增益和容量 0–4，γ1，偏移 0。单图直接送 LUT，需随屏幕余量重算。这里未计生成、解码、拷贝和合成成本，不能推断帧率。首选先用双图做单帧验证，再评估 10 位单纹理。现有 PPM 不保证承载 10 位。

**高光边界：** 每帧约 3.35–3.63% 的 4×4 块在 P3 峰值超过 1、所有编码 Bayer 样点仍有超过 2% 码值余量且在实验域内。全权重时双图重建相对误差 P99 ≤0.89%。原 709 线性硬裁为纯白但样点仍有余量的区域，模拟机背绿色输出分出 96–110 种码值；这是对硬裁参考的比较，当前候选已有肩部曲线。相位保护未改变任何保守余量块，七组彩灯反例未漂白。另有 1.38–1.65% 的块全 16 点≥65408，只中和假色，不能还原原色或纹理。LogC4 正反曲线只做编码；传感器增档仍需固定场景逐档曝光、未处理 RAW 与首尾暗场。

**现场缺口：** 原厂照片同帧 HDR 长按关闭、松手、退出，读屏幕余量、使用中的 LUT、实际表面位深与显示层；固定曝光外测亮阶。确认普通 2D 与 OES 纹理分支及独立上下文；底图和增益图须同帧，一起切换。验证暂停、拖动、切 EVF、出错退出恢复原 SDR 与亮度。取景另需找到 ISP 截断前的帧源、验证色域和延迟。不能拿播放模式、引导视频 10 位标记或截图代替。

### 8K

直接读出 librcam 与 libsensor 的 56 行同一驱动表（9408 字节逐字节相同），再核对 24 条 HB 模式及 8 条 HB722 图配置。唯一 `IMX861_8K5K_12b_M1_2397P` 在 HB0 指向驱动 2，实际为 0_C，标记 11656×8742；静态时序 36 MHz/(500×9024)≈7.98 fps，驱动边界约 9.28 fps。表外唯一同前缀字符串是 INVALID。

能容纳 7680/8192×4320 的 14 档最快约 10.785 fps。在 72 MHz 和现有最短行周期 754 下，即使只读 4320 行且零消隐也仅 22.104 fps，23.976p 需 ≤695。新读出若能缩短行周期则另议。UHD 8K 24p 单向 RAW16 约 1.59 GB/s；四输入加三份 10 MiB 输出槽至少 283.1 MiB，未计 ISP 等，现有 10 MiB 槽需每帧至少约 6.33:1 压缩。8 对齐仅满足软件入口，编码器硬上限未证。5K24 的 20_C/D/F/G 未映射到现有 24 档，仍需确认采样比例、CFA 和画幅。

复现：仓库根目录用 `.venv/bin/python -B` 分别运行 [photo_bridge.py](photo_bridge.py) 和 [inspect_modes.py](inspect_modes.py)。着色器与固件只从本地读取。
