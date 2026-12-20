# X2V 高光过渡与日光偏色 · 12 月 17 日

**推荐先看 [日光版 HLG](../../../../local-verification/drive-hdr-20261217/rolloff/X2V-Daylight-HLG.mov) 和 [同帧局部对照](../../../../local-verification/drive-hdr-20261217/rolloff/edge-refined.jpg)。** 局部图左边是现有 RAW 近顶保护加新曲线，右边额外启用日光补绿。两侧都按线性 Rec.709 → γ2.2 显示。四行是木廊 #190、湖面 #193、栈道 #1174、湖畔 #124。湖面碎光偏粉、天空粉圈减轻，仍有少量彩边和暖边。

[仅换曲线的 HLG](../../../../local-verification/drive-hdr-20261217/rolloff/X2V-Rolloff-HLG.mov) 可隔离补绿的影响；[12 月 16 日版](../../../../local-verification/recovery-20261216/afternoon/screening/X2V-HLG.mov)用旧曲线。均为四段同源、同帧序、每段 3 秒的 972×728 取样视频，模拟 2 档显示余量。两个新文件经 [Apple 系统解码](../../../../local-verification/drive-hdr-20261217/rolloff/apple.json)，各 360 帧、30p、10 位 BT.2020 HLG，时间戳连续。没有装机、实测面板亮度或在 Resolve 中渲染，也没有改变曝光、传感器或原始 MOV。

## Resolve 使用

在 Resolve 的 LUT 文件夹放入两个 DCTL 并刷新。以非自动色彩管理的 DaVinci YRGB 测试时间线为例，Color 页使用 DCTL 效果，各选下列一条路径。输入必须是**线性浮点**，18% 灰为 0.18，允许分量超过 1。可先导入[湖面 #149 的线性 EXR](../../../../local-verification/drive-hdr-20261217/rolloff/EXR-Lake149/X2V.0000000.exr)，该文件是 972×728 的同帧练习样本。普通 RGB 文件不具备原始相位信息，DCTL 本身不做补绿。

- **SDR**：线性 P3-D65 EXR → CST 转线性 Rec.709（关闭额外 tone mapping 和 gamut mapping）→ [X2V_Linear_Rolloff](X2V_Linear_Rolloff.dctl)，Headroom EV=0 → CST 仅转 Rec.709 Gamma 2.4。已在线性目标色域则省略第一个 CST。Enable 旁路逐值返回输入。输出仍是线性，负值保留至最后的输出处理。非零档位可向浮点工作链传递超过 1 的值。
- **HLG**：线性 P3-D65 EXR → [X2V_P3D65_to_HLG](X2V_P3D65_to_HLG.dctl)，默认 2 EV → 直接以 BT.2020 HLG 输出。此节点已包含肩部、P3 负值裁切、转 BT.2020 和 HLG 编码，不串联上一节点、第二次映射或另一条 HLG 输出变换。导出时另设 HLG、BT.2020 标签。Headroom=0 在这个节点仍输出 HLG。两节点均不接受已限幅的 SDR、HLG、Log 或 Bayer。

如果软件没有给出可用的未裁切线性输入，可在此仓库根目录用 [exr.py](exr.py) 对本机 X2V 的 3888×2912 RGGB、aprn、固定 24/25/30/50p 文件导出线性 P3-D65 浮点 EXR。例子只取一帧，输入子片第 0 帧对应原片 #149：

```sh
.venv/bin/python -B native-video/experimental/drive-hdr-20261217/rolloff/exr.py local-verification/recovery-20261216/afternoon/174240/fullspeed.mov LakeExample --start 0 --count 1 --daylight-green
```

输出在 [本次验证目录](../../../../local-verification/drive-hdr-20261217/rolloff/) 的新子目录 LakeExample；重名拒绝。默认全尺寸 OpenCV EA 解拜耳，每帧实测约 128 MB；`--step 2` 和 `--step 4` 为 1944×1456 和 972×728 的相位均值代理。默认保留原 CFA 近顶保护；`--daylight-green` 开启可选日光估算，`--no-guard` 关闭两种保护。均不烘焙肩部。工具依赖本项目解码器和本机修点表，不适用于其他机身。输出逐帧写入色域和帧率，并解码比对 RGB 位值。按 [全尺寸回读](../../../../local-verification/drive-hdr-20261217/rolloff/exr.json)，此帧线性跨度 −0.371 至 4.041，三种尺寸的浮点读回一致。全尺寸不是原厂 RAW 开发器的色彩或解拜耳质量标定。

## 机内接入边界

[x2v_rolloff.h](x2v_rolloff.h) 只处理完成白平衡、增益和矩阵变换后的线性图像。在现有原始相位保护完成后，令 x=max(R,G,B)，对三个通道乘一个比例。F(x) 在 x≤0.5 原样通过，否则为 1−(3x−1)/(4x−1)²。在 0.5 处值、一阶、二阶导数连续，单调压缩。最高档的函数 T 在 x≤12 保留输入，以上为 8+8F((x−8)/8)。两者在 H 档的峰值按 F·(T/F)^(H/4) 插值。18% 灰不变，同色通道比例不变；出色域裁切、近顶去色、量化另计。

```c
static struct x2v_roll_lut lut;
/* 初始化时一次，完成后才发布给像素线程。 */
x2v_roll_init(&lut);
/* p3 是同一帧校正过的线性 P3；每个像素取一次。 */
float x = fmaxf(p3[0], fmaxf(p3[1], p3[2]));
struct x2v_roll u = x2v_roll_fast(&lut, x);
for (int c=0;c<3;c++) base[c] = gamma22_u8(fmaxf(0.f,p3[c])*u.scale);
uint8_t gain = (uint8_t)lrintf(255.f*u.gain);
```

上面 gamma22_u8 表示已有 γ2.2 量化函数。LUT 占 12,296 B；不建表可用 `x2v_roll_pair(x)`，仅 SDR 用 `x2v_roll_scale(x)`。保持原厂单通道增益语义，RGB 纹理时复制三份，容量 0–4 EV。旧版 0.625 以下跳过、≥16 直接写 255、NEON 旧公式、暂停/播放/局部修点若仍保留任一，都会造成不一致。原始饱和保护自己的阈值不随新肩部改动。不能从已经裁切的 NV12、直方图或上一帧推回逐像素增益。

可选 [x2v_green.h](x2v_green.h) 只在同格校正后的绿色原始样点接近 64512–65408 时估算：先按**未补绿**的 Rec.709 和四相位和计算旧 dr_fade；向 `x2v_green_adjust(rgb, gain, greenMax, rbPeak)` 传入矩阵前、已白平衡且含 gain 的相机 RGB，greenMax 是格内最亮绿色单点，rbPeak=max(红相位均值, 蓝相位均值)。函数原位调整绿色，返回原 dr_fade 的乘数。再转目标色域、向峰值混合去色，最后过肩部。[4×4 实现](check.c)和[全尺寸 3×3 支撑](full.c)均从同帧采样。只有四个相位均值时不能冒充单点证据。数据不可靠、单色灯、肤色/舞台灯要求严格时先关闭补绿。此估计借用红蓝几何均值，上限为当前绿色的 1.85 倍，无法知道被剪掉的真实颜色。全通道触顶时保持旧保护，不捏造纹理。

## 实测与取舍

[灰阶与彩色反例](../../../../local-verification/drive-hdr-20261217/rolloff/curves.json)：0–32 共 262,145 级灰阶，六种显示余量下 10 位灰阶无倒阶。SDR γ2.2 底图的 1–4 倍亮区峰值码从 20 增至 23 个，名义白从 232 降至 227。固定 2 档显示余量、8+8 位底图与增益合成的 HLG：1–4 倍仍为 132 个码；1–16 倍从 259 降至 250 个，16–32 倍从 1 增至 8 个。这是高光分配取舍。实拍峰值上限 4.214，12 倍以上仅合成验证。85,066 个非负亮色向量的归一 RGB 比例最大误差 5.96×10⁻⁸。DCTL 按宿主 C 数学核对；另用本机原厂 GL330 程序离屏验证底图和增益，不等价于机身驱动或 Resolve 编译。

[四段逐帧复算](../../../../local-verification/drive-hdr-20261217/rolloff/film.json)使用与前日相同的 4×4 相位单元及原厂修点坐标，按源索引、长度和每个抽取样本的 SHA 核对。可用亮区限定为全部 16 个源点均低于 256+0.98×65279、线性 P3 非负且峰值大于 1，共 8,426,407 个块次。表中码数是这部分实际占用的不同峰值码，不是测得的动态范围档数。

| 时段 / 场景 | 原帧 | SDR γ2.2 旧→新，8 位 | 同口径 10 位 | HLG 直出 Y 中位差，新−旧 | 疑似偏粉块次，日光关→开 |
|---|---|---:|---:|---:|---:|
| 0–3 s 木廊 | 146–235 | 19→23 | 74→86 | −3 | 35,672→2,690 |
| 3–6 s 湖面 | 149–238 | 14→16 | 49→55 | −4 | 442,369→43,060 |
| 6–9 s 栈道 | 1130–1219 | 12→14 | 40→44 | −4 | 46,819→5,777 |
| 9–12 s 湖畔 | 80–169 | 11→13 | 40→43 | −4 | 11,529→1,806 |

HLG 以窄范围 876 码计，量化双图与直出在可用亮区相差至多 2 码。单换曲线的 356 组相邻帧，新旧亮度差的逐帧变化全幅中位数均为 0，单点最大直出 5、双图 9。4 档完整解码在 12 个抽帧的可用亮区，按原 P3 峰值归一，逐帧第 99 百分位误差最大 0.886%。

[补绿独立复核](../../../../local-verification/drive-hdr-20261217/rolloff/daylight.json)固定未补绿的 P3 峰值 >0.95，统计 min(R,B)−G >0.12×峰值。536,389→53,333（少 90.06%，另有新出现 13 个）；这是偏色代理，真正紫色也可能符合。246,255,592 个全部样点有 2% 余量的块次和 484,112 个全 16 点都近顶的块次与关闭补绿时逐值相同。相邻帧差值变化全幅中位数均为 0，但局部峰值 161 码、绝对变化 ≥24 码的面积最多 1.69%。该项包含浪尖移动，不能断言没有局部跳色。所有时序均剔除切镜和 8 像素边界，在 HEVC 编码前计算，未测面板频闪。

[已知原色的模拟剪切](../../../../local-verification/drive-hdr-20261217/rolloff/reclip.json)：8 段各 3 帧，原本未剪切的数字样点乘 1.25 或 2，取只有绿色触顶、红蓝仍有 2% 余量的位置。4 段未用于初始调参的素材合计 238,828 个块次，颜色比例误差中位数 8.69%→3.81%，亮度相对误差中位数 3.68%→1.93%；0.276% 色比误差增加超过 5 个百分点。看过中间回执再收紧了参数，因此不是盲测。[合成彩灯](../../../../local-verification/drive-hdr-20261217/rolloff/stress.json)中七种高饱和灯与不开补绿一致；浅紫色渐变亮度最大步长同为 9 码，原有剪切色差仍在。需要有已知亮阶、彩灯和暗纹的固定同景实拍才能验收传感器端的曝光取舍。

仓库根目录以 `.venv/bin/python -B -W error native-video/experimental/drive-hdr-20261217/rolloff/<脚本>.py` 复算。数值用 curves、stress、reclip；实拍用 film、daylight、edge_study；check_exr 使用上述留存 EXR；最后 readback 复核两片及源码版本。仅写本实验输出目录；批量脚本会重新生成同名派生件。
