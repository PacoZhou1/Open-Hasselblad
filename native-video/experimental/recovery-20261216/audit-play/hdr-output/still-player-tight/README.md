# C2 暂停 HDR · 单组小空间候选

独立于原始三组播放器，不改 B5 普通播放、接收器、固件或 GUI 共享源码。当前 [AArch64 产物](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player-tight/x2v_prr_play) SHA-256 为 `101bff98b23f9b7fadbc9fee57a9acfd45e65ef7a60fff9d46660ee34df1660d`，248,064 字节。默认关闭。仅在确认可消费同窗 HDR 后才需要启用。

## 对接

1. 从仓库根目录运行以下三个独立步骤，编译及验证均离线。

```
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/still-player-tight/tight.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/still-player-tight/test_tight.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/still-player-tight/test_qt.py
```

2. 保留原 `--banks --compact-motion --dir "$PLAYDIR"`，启用时才加 `--hdr-dir /tmp/x2v-prr-hdr`。不要预建该目录，不与照片探针混用。播放器和 GUI 需同用户；其他路径或已有同名目录回退 SDR。关闭时不追加参数。
3. 用 `tight.surface(s)` 处理 B5 的最终 PrrFrameSurface.qml，或仅对旧的 `still_player.surface(s)` 产物应用 `tight.accept_tight(s)`，二选一。新 QML 哈希为 `60a887d86769140b6a8df328ce44895bf617eadb184df1bdf134af55400910f1`。它继续接受原 `sdr-N.ppm` 清单，也接受 `sdr:"", sdrVia:"B5"`。原来只校验 sdr-N.ppm 的 QML 会拒绝新双图并退回 SDR。显示端的 `hdrPair(snapshot/null)`、`releaseHdr(serial)`、状态通道和序号裁决保持不变。
4. 只读 `/state.hdrSerial` 指向的 `ready-N.json`、`base-N.ppm` 和 `gain-N.ppm`。不再写额外 SDR、预合成 HLG、全局 ready.json。原 SDR 直接使用 B5 已有的 RGB 图像槽，不复制、不硬链接，也不通过 HDR 目录寻找。

## 空间、生命周期和证据

每组最多两张 972×728 RGB8 P6，各 2,122,863 字节，以及一份 <1024 字节清单。在 4096 字节页模型中，载荷和清单最多 1,039 页，即 4,255,744 字节（4.06 MiB）。已创建目录后用 fstatvfs 按实际分配单位向上取整，开写前、底图后、增益后及清单提交前分别确认剩余空间，另留 8 MiB。4 KiB 页下起写至少要可用 12,644,352 字节。其他进程同时消耗空间时无法作硬预留，失败时仅回收本组文件并继续 SDR。这个上限不包含 B5 原有画面、目录元数据、打开但尚未关闭的旧文件句柄、应用堆或 GPU 纹理。

单组已有消费者时只排队最近一次静帧的源数据引用，不保存额外 Bayer 副本，也不启动空等线程。释放旧序号后生产最新组；迟到回执不会误删新组。恢复、切片、停止、错误关闭撤销请求并移除原有组；与写入重叠时由非常驻任务结束前清理。仅正常关闭路径有清理保证，系统强杀、掉电、文件系统错误不在此保证内；遗留目录不会被自动覆盖。

- [构建记录](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player-tight/receipt.json)：保留原硬解入口和 ABI 导出。
- [ASan/UBSan 和 TSan](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player-tight/state.json)：实际 MOV 压缩样本、预解码帧替代硬件输出。停帧、跨帧双点修正、终帧、重开与独立图像逐字节一致。四次延迟跳转只生成最后一组。32 MiB 模型检测到最多两张 PPM；四处空间不足、查询错误和少一页六种情况均保持 SDR、移除不完整文件，空间恢复后可重新发布，漏回执停止时目录清空。
- [Qt 状态联测](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/still-player-tight/b5-state.json)：移除所有额外 SDR 图，验证双图交接、重复状态、终帧保持、错代清单、在途取消、播放/无高亮/EVF 回退，8 次均各自回执一次。并非机身 tmpfs、面板亮度或播放速度证明。
