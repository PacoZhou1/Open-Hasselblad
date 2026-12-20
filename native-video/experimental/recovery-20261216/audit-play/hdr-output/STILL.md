# B5 静帧 HDR 播放器：独立候选，默认关闭

仅在原播放器已完成 **暂停、暂停时跳转、自然片尾** 的 SDR 发布后生成同帧双图。不申请亮度、不打开窗口、不改变解码器配置，不与单帧诊断工具争抢硬件。此候选未装机或实际测帧率。

## 构建及开关

从仓库根目录运行，所有生成物在 [still-player](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player/)。

```
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/still_player.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/test_still.py
```

1. 对 B5 的 `player-detail/src` 校验 SHA 后，生成独立源码和 [AArch64 播放器](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player/x2v_prr_play)。[构建记录](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player/receipt.json)还记录导入变化。当前候选 SHA-256：`d156106441dc00396e376927ed1d06258450244faf97e4155f4690b8f881657c`。
2. 在原参数 `--banks --compact-motion --dir "$PLAYDIR"` 后按需追加 `--hdr-dir /tmp/x2v-prr-hdr`。仅此路径允许启用；不要预建。程序仅使用自己创建的 0700 私有目录，文件 0600，需播放器与 GUI 同一用户。已存在目录、错误路径、初始化失败都保留 SDR，不能复用上一进程的过期帧。旧目录的回收只应在上一进程停止且画面都已退休后由目录所有者处理。它与 B6 的照片试验目录完全分开。
3. GUI 在 B5 最终 `PrrFrameSurface.qml` 上调用 [still_player.surface(s)](still_player.py)，加入 [StillPair.inc](StillPair.inc)。对照产物 SHA-256 为 `c5b422d87d109db79a43bb81f08e148ca03634d546ba8be8d8b0df07488d13f8`。接入 [VideoPanel](../../audit-hdr/stream/VideoPanel.qml) 的前提是实际获得独立、合格的显示窗口与同上下文颜色表；缺失时保留 B5 原 RGB 图。不要把本候选理解为已经取得显示层。
4. 关闭时移除新增启动参数，或继续用完整 B5。关闭后不创建 HDR 目录或线程，不做额外媒体解码、帧拷贝、磁盘查找或定时轮询。B5 的 `decode_index`、`paint_current`、渲染、预读和写图函数保持原字节。普通播放没有 HDR 请求，原 `/state` 不增加 HDR 字段。

## 交接与回收

- [生产端](still_worker.inc)只处理 4 倍静帧，要求原生 `X2V_PRR_` 文件名、安全路径字符、24/25/30/50p、显示修补表、成功同步且已发布的 SDR generation。沿用原 SDR 像素，不再次渲染 SDR；从仍有效的解码缓冲重算 [P3 底图和逐像素增益](README.md)，确认补点个数相同。没有连续视频 HDR，没有额外的整张 Bayer 副本。
- 一个非常驻任务处理当前和最新排队请求。跳转、恢复、关片先使旧代次失效；若工作线程正在读解码内存，按四行检查取消条件，等待其交回内存后再解码。文件生成与写入不持有解码内存或主管锁。失败时不改变 B5 的状态、画面或时钟。取消仍可能等待当前内存复制、修补判定或四行计算，未在机身量化。
- 当前静帧成功后，现有 `/state` 才带正整数 `hdrSerial`；读取同号 `ready-N.json`，不根据全局 latest 猜图。校验原 MOV 路径、帧号、generation、serial、色彩契约、尺寸及文件名，并复查 sessionId、requestId、operationEpoch 和相位后发出 `hdrPair(snapshot)`。每个序号只读一次；清单加载 1.5 秒超时，切片和中断发出 `hdrPair(null)`。没有接收方时不应启用开关。
- 接收方在纹理不再使用后调用 `releaseHdr(serial)`，经既有命令通道发送 `hdr-release N`。仅回收已登记同号的三张图和清单，不复用序号；重复或迟到回执不会回收当前组。未交给 GUI 的失效结果自行回收；最多保留三组未确认图（约 19.1 MB 文件数据），没有空位直接回落 SDR。单一 ready.json 可指向已经退休的序号，不能将它当作当前播放器授权。无永久保活线程。

## 回归范围

[状态机检查](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player/state.json)用 172827 栈道三个实际 MOV 样本、真实读取和播放控制代码，逐字节核对递交的压缩数据。硬件解码入口由预解码线性 Bayer 和本帧参数代替。暂停、静帧跳转（2 个修补点）、末帧、退出重开时，P3、增益和原版 SDR 均与独立单帧工具逐字节相同。ASan/UBSan、TSan 均通过；还覆盖关闭开关、目录占用、三组上限、回执迟到、输出失败、快速取消及关片。

[Qt 双图联测记录](../../../../../local-verification/recovery-20261216/audit-hdr/stream/b5-state.json)由显示端独立使用相同的 QML 变换。实机仍要核实真实解码元数据、帧率和返回播放的延迟、独立 HDR 权限、表面位深、换屏、头尾、异常退出及原有 SDR 恢复。
