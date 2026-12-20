# 4 段 ProRes RAW → 3 档 Rec.709 高光过渡

[同步四画面](../../../../../local-verification/drive-hdr-20261217/rec709-strengths/X2V-709-4Up.mov) ｜ [D2](../../../../../local-verification/drive-hdr-20261217/rec709-strengths/X2V-709-00-D2.mov) ｜ [01 轻](../../../../../local-verification/drive-hdr-20261217/rec709-strengths/X2V-709-01-Light.mov) ｜ [02 中](../../../../../local-verification/drive-hdr-20261217/rec709-strengths/X2V-709-02-Reference.mov) ｜ [03 强](../../../../../local-verification/drive-hdr-20261217/rec709-strengths/X2V-709-03-Strong.mov)

144643、174240、172827、145619 各 90 帧。由归档的连续 ProRes RAW 码包分别解码，同一份线性画面经相同白平衡、颜色和坏点处理后，分四路。每条 12 秒，30p、10 位 hvc1、视频范围、Rec.709。独立片 1944×1456；四画面在图像外加文字。容器和码流均为 1/1/1，Apple 全片 360 帧连续，非 HDR。[交付证据](../../../../../local-verification/drive-hdr-20261217/rec709-strengths/delivery.json)

以 [ARRI LogC4 4.1](https://www.arri.com/resource/blob/278790/bea879ac0d041a925bed27a096ab3ec2/2022-05-arri-logc4-specification-data.pdf#page=5) 和 [ARRI 官方 Rec.709 D65 LUT](https://www.arri.com/en/learn/image-science/log-c) 灰阶轴为曲线参考。沿相同的线性 RGB 比例压缩，未将 Hasselblad 数据直接当作 AWG4。18% 灰约 40.9 IRE 不变，输入白 1.0 对应原 90.2、轻 81.4、中 72.6、强 64.7 IRE。中档最接近参考，强档用于观察上限。显示高光变柔不等于传感器增加宽容度。三档未写入相机。

在编码前，亮度不高于 0.18 或峰值不高于 0.20 的 713,714,759 个像素样本，三种处理的 Y 码值均与 D2 一致。H.265 有损，在每条选段中间抽一帧，原本不变部分的编码后平均漂移绝对值 <0.004 个 10 位亮度码值，不代表逐像素一样。按强档降幅至少 32 码值的相同样本，轻档的平均降幅约 4.3–5.3 IRE，中档 8.6–10.6，强档 12.5–15.7。

复现需原始素材、参考包、解码器及本机 Apple 工具链。保留官方 zip 在本地证据目录（读灰阶轴，见 curves.json 中的条目哈希，不分发）。按顺序运行本目录 response.py、raw.py build、raw.py 加每个六位片号，再运行 movie.py 0 1 2 3 4。将 ../apple.swift 用 swiftc 编译至证据目录 scratch/verify-apple 后运行 verify_all.py；核验后可以删除 scratch。
