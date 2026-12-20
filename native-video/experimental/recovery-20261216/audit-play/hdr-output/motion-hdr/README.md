# 视频连续 HDR 候选（C6 → C8，离线）

建议限于诊断开关试验。沿用 3888×2912 原始 Bayer、单个原厂硬解、B5 读写和显示时钟。播放时在 486×364 已计算的线性 RGB 上、进入 SDR 曲线前分出 P3-D65 γ2.2 与 RGB 三通道相同的 0–4 档 log2 增益图，保留原高光保护和坏点修复。映射固定，不按帧更改亮度。暂停、暂停拖动和终帧保留 C6 的 972×728 路径。普通 SDR 播放只走原有函数，不分配新像素池、无运动目录、无二次解码、新线程或新增定时器。

## 接入和空间

- [motion.py](motion.py) 离线构建 AArch64；输入为 `still-player-tight` 构建收据及源文件。主线打包器按路径别名导入，对 C6 完成后的 `PrrFrameSurface.qml`、`main.qml` 分别应用 `surface(s)`、`main(s)`，再接 `audit-hdr/stream/motion` 的窗口、队列和 LUT 变换。不要覆盖旧 C6 文件。
- 两道开关：播放器同时带旧 `--banks --compact-motion --hdr-dir /tmp/x2v-prr-hdr` 和 `--hdr-motion`，且打开片子前 `root.hdrTrial=true` 才发 `open-hdr <source>`。正常为 `open <source>`。`motion-off` 收尾关闭当前段的额外生产，恢复需重新打开。两个临时目录均由播放器自行按需创建，已有目录或空间查询失败时退回 SDR，不删除已有目录。
- 新运动临时目录 `/tmp/x2v-prr-motion/`。复用原 `bank*.ppm`，不复制 SDR。每个 P6 含 15 字节头，486×364×3+15=530,727 字节。三对最多 3,184,362 字节，4 KiB 分页为 3,194,880 字节（3.047 MiB），另有微小回执；与原 C6 的单对静帧独立。半写或空间不足丢弃本对。每次写入前后检查至少保留 8 MiB，不等价于系统空间锁。30 对/秒额外写入约 31.84 MB/s。只在运动打开时分配两组交叠缓冲（2,122,848 字节）和一次 LUT 初始化（约 23 KiB）。
- 原子的 `serial` 文件先写 generation 和 source 两行；仅运动时第三行为 `M1 <serial> <frameIndex>` 或 `M0 <最近已发布 serial> <frameIndex>`。M1 表示同一解码帧的 `base-N.ppm` 和 `gain-N.ppm` 均已关闭，M0 不可拼旧图。整数 N 全进程递增，使用相同的静态/动态序号池。普通版本的两行文本不变。界面校验源、会话、请求、操作代次与 generation，沿原 16 ms 读取通知，发出 `hdrPair(snapshot)`；不在连续成功帧间发 null。撤销手势、切源或停播走原撤销协议。
- 视图销毁一对图片时 `releaseHdr(N)`。运动回执由异步、串行且可合并的本机文件 PUT 写入 `ack`，格式 `M1 <最高已见序号> <仍持有1> <仍持有2> <仍持有3>\n`（不足补 0）。发布端只释放水位以下且不被持有的组；坏回执不能释放有效组。三组占满或空间不足后停止额外绘制，仍用原通道出 SDR；收到有效回执或空间恢复后下一周期重启。回执永久丢失或私有目录无法创建时可关闭再打开，不重用已有文件。停止后回收目录。

## 复现和验收边界

在项目根目录顺序执行，全部离线，临时输出只在 `local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/`：

```sh
MOTION=native-video/experimental/recovery-20261216/audit-play/hdr-output/motion-hdr
.venv/bin/python -B "$MOTION/motion.py"
.venv/bin/python -B "$MOTION/pressure.py"
.venv/bin/python -B "$MOTION/test_native.py"
.venv/bin/python -B "$MOTION/test_qt_ack.py"
```

| 校验 | 结果及证据 |
|---|---|
| AArch64 | [receipt.json](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/receipt.json)：未裁剪 SHA-256 `b1c996b37972d067305ca5d655d950aae86e0859be1d20cdb7b0e1f8cf08ba39`。原导出、依赖不变，新增 libc read。C8 tar 内播放器与裁剪后的本地文件同为 `a3e6c6f74bd4c001d10a2899bd50d376cb6021573bddcb4cac12a717d4e6b960`；同包界面适配器哈希 `2a3b3d9d…`。 |
| 绘制和信号 | [pressure.json](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/pressure.json)：原片 174240 的 149–238、172827 的 1130–1219、144643 的 146–235、145619 的 80–169，均 30p。先核对原片索引、大小和压缩样本 SHA-256，再用本机解码器取得 Bayer。4×90 帧中 SDR 与原绘制路径逐字节一致，360 对双图互异，坏点修复 144 次。抽查每段第 0/22/45/67/89 帧，对照独立 4× 线性保护后缩小再编码，底图和增益各最大偏差 1/255。按 C6 已观测余量 3 档模拟重建，20 帧逐帧最差 P99 为 1.869/1023，最大 2.687/1023。 |
| 像素成本 | 同一 M5 Max、3 线程、交替先后，原 SDR→附加运动 HDR 墙钟中位 0.657→0.850 ms，P95 1.678→2.046 ms；进程 CPU 中位 1.708→2.223 ms，P95 2.757→3.582 ms。仅含绘制与坏点校正，不含解码、文件或图形界面；不可外推实机帧率。 |
| 原生读写及回退 | [native.json](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/native.json)：真实 MOV 读取与预取、压缩内容逐帧匹配，在硬解返回位置注入对应的预解码 Bayer；逐帧强制到期以免测试等待被当成跳帧。ASan/UBSan 四段共 356 对动态输出与像素测试哈希匹配，四个末帧走 972×728 的静态路径，逐段清理。另四段 90 帧覆盖普通开关、三槽满、八种坏回执、空间限制、恢复、停止，含 TSan 不等待写入的流水回归。 |
| Qt 文件实测 | [qt-ack.json](../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/qt-ack.json)：本机 Qt 6.8.3 对已发布原生文件执行实际 C6 定时器 GET、MotionPair 两张异步 P6 加载和 XHR PUT→原生回收；174240 共 89 个成功运动帧、89 个有效回执、峰值 2 槽，最终 `M1 89 0 0 0`。本机关闭所有 HTTP 命令和状态轮询；逐帧等待，仅证明端到端文件路径。另见 [窗口状态联测](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/joint.json)。 |

C6 现有 [静帧日志](../../../../../../local-verification/recovery-20261216/20261216c6/first6-late.log) 只证明第 73 帧在 1024×768 窗口首次交换耗时 464 ms、余量 3 档，以及随后 LUT/3-1 → LUT/3-10 的变化。运动须与同片、同范围、同状态的关闭分支比对：先查原播放时长和跳帧，再查 `X2V_HDR_MOTION` 同一连续播放段的 `1000 × Δsubmitted / Δt`，分别列出 received、loaded、stale 与最长空档；剔除首次建窗、暂停、拖动和终帧。swaps 可对同一幅图重复计数。若收到 M1 后持续 M0，先看 ACK 水位是否推进及可用空间。面板实际亮度和光学可见帧数仍须实机独立确认。
