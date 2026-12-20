# 12 月 16 日下午实拍：高光显示验证

在 Mac 上用 QuickTime player 打开 [左右对照](../../../../local-verification/recovery-20261216/afternoon/screening/X2V-AB-HLG.mov) 或 [单画面](../../../../local-verification/recovery-20261216/afternoon/screening/X2V-HLG.mov)。均为 30 fps，12 秒，360 个连续采样帧（每 90 帧切换片源）。左右两半来自同一帧，两边均为 10 位 HLG。左边只用基础图，右边按固定 2 档屏幕余量合成。模拟的是显示条件，不是增加两档传感器动态范围。每侧 972×728 对应机背暂停的取样方式，不是全分辨率母版。未写回相机、未重新标记原始 MOV。

| 片段 | 原始 MOV 尾号 | 源帧（从 0 起） | 观察重点 |
| --- | --- | --- | --- |
| 0–3 秒 | 144643 | 146–235 | 木廊暗部和日照地面 |
| 3–6 秒 | 174240 | 149–238 | 湖面高光，部分位置源数据已近顶 |
| 6–9 秒 | 172827 | 1130–1219 | 逆光栈道与天空 |
| 9–12 秒 | 145619 | 80–169 | 大面积天光、远山的色彩 |

[采样记录](../../../../local-verification/recovery-20261216/afternoon/screening/sources.json)保存实际逐帧观测摘要、输出文件和解码器哈希。每组的 fullspeed.json 保存源片帧号、字节偏移、长度和压缩样本 SHA；索引根据原 MOV 的 co64、stsz 与末尾 moov 复核，未计算整条原片的哈希。四段各自的 12 个颜色参数逐帧无变动。机身的原片不参与覆盖写入。

[生成器](afternoon_movie.py)使用同一版 C 暂停渲染器和实际机身的局部修点坐标，经 PRRF 元数据线性还原、亮部偏色保护、P3 基础图与增益、BT.2020 HLG、10 位窄范围 YCbCr 4:2:0。目标颜色编码按 [ITU-R BT.2100-3](https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.2100-3-202502-I%21%21PDF-E.pdf#page=7)。核对 HEVC VUI 及 QuickTime colr/nclc 均为 9/18/9；[Apple 读回检查](verify_apple.swift)验证 HDR 特征、每帧 10 位和精确时间戳。此项与机背实际显示、屏幕亮度或原片材质另计。

[正曲线](X2V_Linear_to_LogC4_Curve.dctl)和[反曲线](X2V_LogC4_Curve_to_Linear.dctl)只对浮点线性 RGB 做 [ARRI LogC4](https://www.arri.com/resource/blob/278790/bea879ac0d041a925bed27a096ab3ec2/2022-05-arri-logc4-specification-data.pdf#page=5)传递函数，不变换色域，不是 ARRI 机型标记，不对已经显示映射的 HLG 或 SDR 再套。保留浮点负值和超白，不能用会在 [0,1] 硬截的中间环节验证可逆性。
