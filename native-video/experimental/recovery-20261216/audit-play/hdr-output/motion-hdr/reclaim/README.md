# C8 三槽回收：独立原生小改

**建议作为下一次限开关试测的生产端，与窗口保帧修复配合。** 现有 C8 仍可能在连续运动或暂停切换时闪烁。单改生产端不能证明屏幕已经消除闪烁。

## 从机上记录定位

原文件位于 `local-verification/recovery-20261216/20261216c8/`，仅解析已保存数据。[汇总](../../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/reclaim/c8-analysis.json) 使用同一 epoch、同一段连续 playing 计数差，不把窗口 swaps 当不同图像数。

| 测试区间 | 秒数 | SDR 代次推进 | 观察到的 HDR 序号增量 | 接收 | 已加载 | 不同提交 | 提交/秒 |
|---|---:|---:|---:|---:|---:|---:|---:|
| path-open → path-play | 19.084 | 369 | 250 | 233 | 234 | 232 | 12.16 |
| path-run → path-run2 | 6.369 | 127 | 88 | 83 | 82 | 79 | 12.40 |
| hdr-speed-open → hdr-speed-finish | 12.433 | 260 | 167 | 156 | 155 | 153 | 12.31 |

不同计数器的采样边界可能相差一张在途图片。序号增量近似生产量，不等于原生发布成功计数；屏幕物理亮度、每一帧实际可见时长不能从计数器得到。第三组记录最大间隔 216 ms，前两组分别达 202 和 250 ms。旧显示层最长保留期为收到图片后 180 ms，即使平均帧率尚可，也可能来不及换图；暂停点旧窗口撤回至静帧重新提交还可跨约 2 秒。生产端缩短空档不替代同窗持帧。

172827 同片、每种 52 个 `*-speed-moments.json` 样本：媒体位置仍约 30 帧/秒，SDR 与 HDR 原生代次分别为 25.05、20.66 次/秒。预读等待中位均 0，解码 7.05→8.75 ms，绘制含坏点和前写入收尾 30.65→35.40 ms，上次后台写 3.8→10.1 ms。后台工作与前台重叠，不可相加。原生到运动序号的落差比界面收到后的损失大。数据不能单独证明具体原因；旧码在上一帧刚占满三槽时锁住下一次绘制的决定，即使解码期间已有回执，仍跳一次 HDR，符合这三段约 2/3 的序号/代次比。

## 调整与测试

[reclaim.py](reclaim.py) 只在旧版判满或低空间、当前仍为运动、上一项写入确已发布时，于绘制选择前先收取一次回执、检查余量。若上一项仍在写，不为回收等待它。使用原 3 槽及 8 MiB 余量，不提前释放持有中的图，不改变颜色、读写协议、时钟、普通 SDR 或静帧。SHA-256 `b426689f5facc34231b22f6b832c1c9c6b1048b61d870a396d2bbdc7e899b410`；[构建收据](../../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/reclaim/receipt.json)。原 C8 变换仍从上层目录导入，打包原生候选改用 `motion-hdr/reclaim`。

```sh
REC=native-video/experimental/recovery-20261216/audit-play/hdr-output/motion-hdr/reclaim
.venv/bin/python -B "$REC/reclaim.py"
.venv/bin/python -B "$REC/analyze.py"
.venv/bin/python -B "$REC/test_reclaim.py"
.venv/bin/python -B "$REC/test_inflight.py"
```

[ASan/UBSan 和 TSan 对照](../../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/reclaim/comparisons.json)：用实际 MOV 读取、原生文件写入、原片 Bayer 注入，模拟保持最后显示的一组，以及等待加载的后续组。延迟 N 个生产周期后，下一张完成才释放前一张。在 90 帧片段中最后一帧照旧切入静态路径，因而最多 89 组运动输出。

- 一周期延迟，174240：C8 在第 3、6、9…87 帧错过 29 组，60/89 → 89/89；145619 新版同样 89/89。
- 二周期延迟，172827：45/89 → 60/89；即时回执，144643 新版 89/89。所有输出逐帧核对 SDR、双图与在途持有文件哈希。
- TSan 覆盖前后写入交叠、三槽满、坏回执、低余量、恢复和主动关闭。另做 [未提前 join 的测试](../../../../../../../local-verification/recovery-20261216/audit-play/hdr-output/motion-hdr/reclaim/inflight.json)，上一帧已经发布但仍挂在播放器写任务中，172827 迟一周期时仍为 89/89。

测试按帧强制到期，延迟是模拟条件；这些是实际发布数量对照，不是机身 FPS。若增加双图输出影响总绘制速度，需以同片实机的实际独立提交数、最大空档和机主观察决定是否保留。
