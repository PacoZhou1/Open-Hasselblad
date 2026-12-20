# P / R：原生回放上的高光曲线（未装机）

现有系统仍是 D2。仅供父级隔离构建取文件；P、R 是**相互独立**的播放器，不叠加。所有输出位于 [native](../../../../local-verification/drive-hdr-20261217/playback/native)；[players.json](../../../../local-verification/drive-hdr-20261217/playback/native/players.json) 记录完整 SHA-256、实际输入文件、原包、依赖、ABI 与复编结果。

| 目标 | 路径 | 来源及作用 | SHA-256 |
|---|---|---|---|
| P | [P/release-player](../../../../local-verification/drive-hdr-20261217/playback/native/P/release-player) | D2 原播放器，普通 SDR，无 HDR 参数 | `05d5c8f4e9315a57e72a31cea834d1b69a8a43a7e1999bb0bdade74728c3e277` |
| R | [R/release-player](../../../../local-verification/drive-hdr-20261217/playback/native/R/release-player) | C9 的三槽回收、静帧、运动双图，SDR 同 P，HDR 须另行明确启用 | `9a7cef201b70f836642a34b4cb00acb186b305dc8c47257f0916083669c85ac9` |

[build_players.py](build_players.py) 核对 D2/C9 归档与每一个打包成员、播放器原件、源清单和坏点映射头。分别复编原版本，与包内播放器逐字节对齐。随后将同一份 [x2v_rolloff.h](../rolloff/x2v_rolloff.h) 接入两条显示链。在两个不同目录重编候选，两份输出逐字节一致；剥离调试信息前后核对所有加载段、入口和映射节。保留原 Bionic 解释器、依赖、符号、硬解、8× / 4× 采样、三线程、原厂坏点映射、播放时钟、进度、回执及错误处理。只有 R 支持运动双图；仍为 RGB 三通道 P6，未使用单通道压缩。R 的上层必须配合[单次授权保护](README.md)。

- SDR：原来判定伪色的 CFA 阈值不变，压亮从线性 0.5 开始。四通道向量用同一公式展开为 `d=max(x−0.5,0), n=0.5+5d+16d², scale=n/(n+16d³)`。伪色保护朝压缩后的同一峰值褪色，等价于在线性空间先保护再应用曲线。低位通道不单独截断。白点修复重绘与普通图像使用同一公式。
- HDR：在 SDR 映射前分流，P3-D65、γ2.2、单值三通道增益 [0,4] EV。运动用头文件提供的插值表；暂停用直接计算；12 以上逐渐压入最高 16，原始视频未改动。

### 实片验证

[matched.json](../../../../local-verification/drive-hdr-20261217/playback/native/matched.json) 对四段 30p、3888×2912 实片各 90 帧逐包核对来源与散列。主机解为 Bayer，交给实际三线程绘制池。为逐帧比较，夹具在所有 360 张上调用运动路径（与整机自然播放不同：每段末帧还会切入静帧）。D2、C9 核对旧像素散列。P/R 的 SDR 在 360 张上逐字节相等；144 次坏点替换计数与原版一致。每段首、中、尾共 12 帧另验 4× 静帧与 8× 运动、5,091 项原厂点位、整帧修复后绘制与局部重绘。相对独立计算，SDR、P3 底图、增益图最大误差各 1/255；模拟 3 EV 余量重建，最坏 P99 为 1.70/1023，最大 2.81/1023。

同一帧运动与暂停的亮度差，先把 4× 图在编码域做 2×2 均值，再与 8× 图比较。旧版边缘也有局部差异，不能用整幅均值掩盖。按每帧新旧差异再相减，12 张最坏绝对值：

| 亮度编码 | 新版运动减暂停的 P99 | 旧版 P99 | 曲线新增差异 P99 | 新增差异全幅有符号均值的绝对值 |
|---|---:|---:|---:|---:|
| SDR /255 | 15.43 | 15.59 | 1.75 | 0.00794 |
| HDR /1023 | 35.12 | 35.13 | 2.15 | 0.00466 |

[固定亮阶](../../../../local-verification/drive-hdr-20261217/playback/native/ramp.json)：合成 486 个从 0 到 24 的线性输入、7 组中性与彩色平块，控制原始采样不剪切。相同面积下 P/R 运动与暂停 SDR 码值相同；R 增益相同，底图最大差 1。中性阶单调，0–0.5 的 SDR 保持 D2 原值。此特定步长下，≥1 的 SDR 不同亮度数从 22 到 27；按 4 EV 解码时，≥16 的 HDR 从 1 到 7，但 ≥12 的总数从 26 到 23。压缩上段换取原来封顶区的层次，不等于提高传感器动态范围。

### 性能与边界

这轮在主机每帧轮换四个版本的执行顺序。统计的是绘制和坏点修复，排除解码、读写、逐帧设置、图像加载及面板。单位毫秒：

| 8× 运动 | D2 | P | C9 | R |
|---|---:|---:|---:|---:|
| 中位 | 1.041 | 1.082 | 1.323 | 1.373 |
| P95 | 2.360 | 2.649 | 2.808 | 2.784 |

在 12 张静帧上，包含额外静帧 HDR 计算的合计中位为 C9 45.69、R 40.61 ms；不是实机暂停等待时间。

D2 [开机后回放归档](../../../../local-verification/recovery-20261216/20261216d2/pb-postboot/late.json)：5.1667 秒的 155 帧素材，末代次 113、请求 106、加载 106、独立交换 98，首帧 285 ms，最大间隔 150 ms，97 个交换间隔共 5.298 秒，约 18.31 fps。末代次可能包含更早发布，不直接当作本片发布数。加载没有报错，不能据此把全部差额归为窗口、硬解或存储。缺少该轮逐阶段时间；应在同片同取景状态补齐实际读取等待、解码、绘制 / 修点、后台写入和从发布到交换的计数。

[单独加速实验](../../../../local-verification/drive-hdr-20261217/playback/native/optional.json)利用非负相位和的上界，提前排除 8× 图中必然不存在接近饱和子块的区域。360 帧像素一致，但 P 中位 1.043→1.007、P95 1.639→2.072 ms，R 中位 1.383→1.288、P95 2.222→2.244 ms。收益不稳定，**未加入 P/R**。

### 复现

从仓库根目录运行，需要本机归档、原摄像机库和既有虚拟环境。只在本次 playback 验证目录写入。

```sh
.venv/bin/python -B native-video/experimental/drive-hdr-20261217/playback/build_players.py
.venv/bin/python -B native-video/experimental/drive-hdr-20261217/playback/test_native_players.py
.venv/bin/python -B native-video/experimental/drive-hdr-20261217/playback/test_wedge.py
.venv/bin/python -B native-video/experimental/drive-hdr-20261217/playback/probe_bound.py
```

