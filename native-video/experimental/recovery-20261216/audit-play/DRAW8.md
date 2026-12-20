# A9 8 倍回放绘制：仅保留离线候选

**下一次不建议装入这项性能变换。** 在 A9 原曲线上有小幅主机收益；叠加 12 月 16 日的高光匹配实验后，三线程的配对耗时改善不到 1%，强高光样本反而变慢。高光修正应按画质和实机成本独立判断。A9 文件、打包和硬件调用均未修改。

## 选路与范围

[A9 自然回放留存记录](../../../../local-verification/recovery-20261216/20261216a9/pb30-compact/late.json) 中 623 → 455 发布 → 434 加载 → 400 次不同序号的交换回调。132 个状态抽样平均等待预读 0.55 ms、硬解 12.15 ms、绘制连同上一帧交接 35.23 ms。后者是复合阶段，不能全归因到缩图函数。选择只优化 8 倍绘制，无额外解码缓冲、硬件参数变动或线程重叠。

[draw8.py](draw8.py) 的 `adapt(source)` 默认原样返回；离线调用 `adapt(source, enabled=True)` 仅接受哈希锁定的 A9 prr_view.c。它用 [draw8.inc](draw8.inc) 将奇偶行分组在寄存器中求和，每四个输出像素只做一次预读边界判断；保留 8×8 内全部 64 个采样和四个独立相位，单相位最大和 1,048,560，32 位累加后可精确转为 float。按 A9 原次序做四次 FMA，肩部、查表、标量尾列和局部重绘判断沿用原实现。4 倍暂停与末帧不修改。按工程 AArch64 参数交叉编译后，原 8 行内循环每行两次 32 字节成对载入和写回临时和；候选展开了四个同行相位的加法，消除这组循环内中间数组读写。导入导出相同，代码段 5676 → 5984 字节；仅目标文件编译，不是装机证据。

## 验证

主机 Apple M5 Max，Apple clang 21.0.0，C11、-O2，保留元数据与显示补点。使用 6 张本机留存的 3888×2912 U16 实拍帧，计时前全读入内存，行距 7936 字节，复用 5091 个机身局部坐标，只留摘要。A/B 共用 A9 原绘制线程池与调度、相同帧、矩阵、固定增益和坏点表，交替先后次序和目标缓冲。分 3/1/1/3 线程四段；每段预热四轮，随后 96 轮 × 6 帧。每组 2304 对，未筛除慢帧；所有配对均比较 RGB 和实际补点数。仅比较同一组内两列，不横比两组绝对时间。

| 基线 → 叠加 8 倍优化 | 线程 | 绘制+修正中位 ms | P95 ms | 单对节约中位 | 每 24 对分组节约中位 |
|---|---:|---:|---:|---:|---:|
| A9 原样 | 3 | 0.5660 → 0.5475 | 1.1809 → 1.1671 | 2.97% | 4.14% |
| A9 原样 | 1 | 1.1075 → 1.0530 | 2.0258 → 1.9557 | 4.57% | 4.16% |
| 仅高光匹配 | 3 | 0.4150 → 0.4095 | 1.6946 → 1.6798 | −0.22% | 0.74% |
| 仅高光匹配 | 1 | 0.9830 → 0.9645 | 4.4629 → 4.4934 | 0.42% | 0.93% |

单对节约按每对 1−候选/原版 计算，中位比不等于两列中位的比值。分组使用同四轮 24 对的总耗时之比，抵消执行顺序和缓冲分配。高光匹配组的样本 2（大片近饱和）三线程中位 1.540 → 1.578 ms。初测 768 对另存 pilot.csv，三线程单对中位仅约 0.95%，主机波动明显。主机耗时无法预测相机的内存压力、硬解等待或机背显示帧率。

两组均通过 ASan+UBSan，各 312 次、161,387,904 个 RGB 字节完全一致，包含 152 个短行/预读边界用例、四种 Bayer、紧凑及对齐步幅、全暗/全白/随机/高光及强制坏点、尾部 DPC 小块和 4 倍回退。前后两次比较含原绘制和修正后的结果，累计触发修正 124 个样点。组合验证基线为 `motion_match.transform(source)`，候选为 `motion_match.transform(draw8.adapt(source, enabled=True))`。它证明性能变换保留被测高光版本的像素，不评价高光修正本身。

## 复现

从仓库根运行。第一条测 A9，第二条只在两个对照端同时加入 [motion_match](../audit-hdr/motion_match.py)。可加 `--check` 只验证目标编译与消毒检查。需本地 A9 源、原六张帧和已有补点表，所有生成物只在本目录对应的 local-verification 目录内。

```
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/test_draw8.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/test_draw8.py --match
```

[A9 汇总](../../../../local-verification/recovery-20261216/audit-play/draw8/summary.json) · [逐对数据](../../../../local-verification/recovery-20261216/audit-play/draw8/paired.csv) · [目标编译](../../../../local-verification/recovery-20261216/audit-play/draw8/target.json) · [检查回执](../../../../local-verification/recovery-20261216/audit-play/draw8/sanitizers.json) · [组合汇总](../../../../local-verification/recovery-20261216/audit-play/draw8/motion-match/summary.json) · [组合逐对数据](../../../../local-verification/recovery-20261216/audit-play/draw8/motion-match/paired.csv) · [组合检查](../../../../local-verification/recovery-20261216/audit-play/draw8/motion-match/sanitizers.json)。每份组合目标文件另有对应 `target.json`，两项 SHA-256 变化时应把高光变换当作新版重新验证。
