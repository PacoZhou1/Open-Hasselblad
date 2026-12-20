# 藤编伪色：离线读出与补行检验

只读项目内已归档的静帧、比较图、暗场 MOV 和工厂点表前缀。脚本不连接设备。数据、图像和[结论](../../../local-verification/remaining-20261214/weave-sampling/report.md)在独立本地证据目录，不把私有坐标写到结果中。

从项目根目录依次执行：

```sh
.venv/bin/python -B native-video/experimental/weave-sampling-20261214/spot_projection.py
.venv/bin/python -B native-video/experimental/weave-sampling-20261214/forward.py
.venv/bin/python -B native-video/experimental/weave-sampling-20261214/spectrum.py
.venv/bin/python -B native-video/experimental/weave-sampling-20261214/colour_guard.py
```

- `spot_projection.py`：用原厂点先预测坐标，再对关坏点修正的历史盖镜头录像计数。排除旧的 28 个发现坐标、修复行和边界。每个纵向偏移独立投影，不能把不同偏移、帧率的样本数相加。以 5000 次组内点位自助抽样描述横向响应比的波动，不把它当光电响应的置信保证。
- `forward.py`：从 B0004389.JPG 未缩放图像裁取对应区域，反 sRGB 曲线、乘固定线性亮度系数 0.62 使亮度近似，以同一曝光、白平衡与色矩阵构造相机三通道代理；按给定核取样、每轴间隔三点，Bayer 化，按指定方式处理缺行，OpenCV EA 去马赛克并显示。原厂 JPEG 已经过处理，无法撤销机内锐化、降噪、色调或恢复 RAW。不模拟视频噪声与压缩。采样相位取 18 个联合位移，覆盖竖向六个视频行相位及三种原始行起点，横向轮换六种起点；是敏感性扫描，不是独立样本或全部二维组合。
- `spectrum.py`：在编织 ROI 内再取 x=[115,265)、y=[22,272)，各列以 Hann 窗做竖向功率谱并平均，排除低于或等于 0.055 周期/行的区域。用镜像扩展、余弦滚降后的去色输入切分纵向和双轴频带。单频灰阶正弦是没有超限成分的独立对照。
- `colour_guard.py`：真正抹掉整行后交给重建函数，仅比较留出行的原始 G、B 预测误差，并对有共址真值的图像比较最终颜色。B0003648 是不同场景、不同日期的物理静帧 RAW，只用于评估对实测 G、B 预测的误差，不能用它给藤编定真值。

## 交叉验证接口

```python
from forward import source, cases
from colour_guard import compare, mean_row

scene, _ = source()
for c in cases(scene, mode="x3", rggb=True, neutral=False):
    u16 = c["raw"].copy()          # 未缺行；黑 256，满幅跨度 65279
    u16[5::6] = 0                  # 不让重建器偷看真值
    preview_truth = c["truth"][c["roi"]]  # 共址 RGB，uint8 sRGB
    # c["x"], c["y"] 是本块起点；默认 GRBG，rggb=True 切到 RGGB

# candidate(raw) 仅可替换 y%6==5，返回同形状 RGGB uint16。
# scores = compare({"row": mean_row, "candidate": candidate})
```

所有相位统计均为 [最小值，中位数，最大值]。`Chf` 和原 `spatial.py` 同口径，取 R−Y、B−Y 的归一化拉普拉斯残差合并后，以 MAD×1.4826 估计离散度。它衡量高频色信号，不判断色彩是否正确。`C_rms` 比较重建图与同一滤波足迹下的共址 RGB 真值，取两种色差残差的均方根。`Y_mae` 是亮度平均绝对误差。两者单位都是 8 位显示码值。`C_detail_gain` 用真值色差高通（减去 σ=3 视频像素高斯低通）作轴，输出高通在该轴上的投影除以真值能量；1 表示沿原色纹方向等幅，0 表示信号丢光，不能单看增益而忽略正交伪色。

## 保留真实彩色纹理的验收

下面是候选的离线筛选约定，不代表厂商标准或实机放行：

1. 用同一原始 Bayer 数据给基线与候选，核对未缺行样点逐值相同；单独报被遮盖行 G 和 B 的误差。在去色藤编上降低色差，同时比较亮度误差和全部六个行相位，防止把条纹从一组行移到另一组。
2. 用真实彩色货架、恒定线性亮度的红绿及蓝黄细纹（竖向 0.08、0.18 周期/像素）和三色独立变化图逐项比较。要求中位数 C_rms 和 Y_mae 不恶化、真实色纹增益不远离 1；看最差相位，不能用跨场景平均掩盖单项损失。平滑 RAW 区分别检查暗帘及蓝光，蓝色预测变差须解释和复核，不把含噪 RAW 断言为无噪场景真值。
3. 通过后才适合用同模式、关闭补行前的实测 Bayer 测试：同一画面放置中性和真彩条纹、分横竖和斜向、缓慢移动约一个纹理周期，同时检查色闪、细边、亮度与噪点。原始缺行值不可信时，另外在健康行做遮挡验证；不能把已经插值的编码帧当成该行的原始真值。
