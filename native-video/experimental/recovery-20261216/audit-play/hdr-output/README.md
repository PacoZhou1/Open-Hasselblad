# B5 播放器单帧 HDR 输出候选

[九帧测试包说明](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/afternoon/README.md) · [逐帧身份和 SHA-256](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/afternoon/manifest.json) · [机背／EVF 表离屏对照](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/afternoon-gl.json)

输出端已做主机验证和 AArch64 交叉编译。**未在机身执行、未接入系统显示窗口，尚无实测 HDR 上屏或传感器动态范围增益。** 适合暂停单帧和离散样本验证，不是 30p 运行方案。没有安装步骤和设备连接脚本。

## 接入边界

- [hdr_frame.h](hdr_frame.h) / [hdr_frame.c](hdr_frame.c)：在已有独占解码循环成功解码并同步后、下一次解码前，令 `hdr_render` 读取同一 `prr_dec`、`prr_dec_meta` 和已验证的本机显示补点表。输出结构约 6.37 MB，请在堆上分配。可选 `hlg` 需调用方另备 972×728×4 字节缓冲，`h` 为已经确认的显示余量 0–4 档；不需要时指针设空。传入的 Bayer 只读，支持带对齐的行距。暂只接受 3888×2912、四相位 Bayer、黑点 256、范围 65279。
- 与 B5 共用 `x2v_dpc_plan` 和修补逻辑，只复制有异常点的四行，重新核对修正计数。SDR 原样调用 B5 的 4 倍绘制和稀疏局部重绘。HDR 分别保留四个相位，套用当前帧白平衡、线性增益及相机→D65 XYZ 矩阵，再转 P3。沿用高光相位保护，中和明显饱和区域的假色但不把峰值裁为 1。负 P3、越出增益域和全近顶单元分别记录。
- P3 峰值固定膝点 0.625，保留 0–4 档对数残差，γ2.2 底图及三通道一致的 8 位增益图。独立 HLG 路线直接用未量化线性值转 BT.2020，按同一余量模型预合成，输出 RGB10_A2。两条路线都不做场景自适应。映射见[参考算法](../../audit-hdr/photo_bridge.py)及[面板边界](../../audit-hdr/PANEL.md)。
- 返回 0 表示成套可用；1 表示缺少可用矩阵、曝光元数据或余量不支持，只提供原 SDR；负值表示无有效画面。SDR 和 P3 输入不可混用。不要在普通相册或只具备 8 位表面的窗口上声称已显示 HDR。备用 HLG 不可再叠加增益图。
- [publish.c](publish.c) 仅向调用者已有的私有目录发布，先写不可变负载和 `ready-N.json`，最后原子替换 `ready.json`。只接受单调递增正序号，`frameIndex` 独立于发布序号，可向后拖动。同一目录单写者、同账户读取，失败时保持旧指针；文件不回收，调用者应为新会话选择新目录。消费者确认相同目录、同号、全部纹理就绪才换图；撤下和异步加载结束前不回收。若 `hdrReady=false`，仅使用同号 `sdr`。这保证正常运行中的原子可见性，不是掉电持久化保证。

## 本地回归

从仓库根目录运行；输出在 [本次独立验证目录](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/)。

```
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/build.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/verify.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/check_static.py
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/hdr-output/review_set.py
```

[build.py](build.py) 检查 B5 player-detail 源校验，构建主机版、ASan/UBSan 版和单独的机身架构工具。[交叉编译记录](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/build.json)核对解释器及 54 项依赖。机身编译入口 [single.c](single.c) 的六个参数依次是私有输出目录、正序号、当前 MOV 内的零基帧号、余量×10000 或 off、具备完整索引的 MOV、本机原厂坐标表。其直接读取 MOV 的分支只适用于硬解器无其他所有者时的单帧诊断；实际播放器优先复用已持有的解码帧。该工具不申请显示权限、不改变亮度或原件。

[室内实拍及异常回退](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/verify.json)：三帧 SDR 完全相同，P3、增益和 HLG 对独立计算最多 1 码。合成离群点触发 83 次修正；输入截断、错误坐标、重复序号、输出冲突均不覆盖已发布结果。余量变化时双图、SDR 不变，预合成 HLG 变化。[独立色块回归](../../../../../local-verification/recovery-20261216/audit-play/hdr-output/static.json)：12 种亮阶和色块、四种 Bayer 与两种背景，三种 HDR 输入逐码相同。高亮保护不创造已经丢失的原色或纹理。

[afternoon.py](afternoon.py) 可在新目录复现下午三段各三帧，传入一个未使用的目录名，例如 `afternoon-r2`；默认目录已交付，不会覆盖。[review_set.py](review_set.py) 重新读取已交付原始纹理，核对所有摘要并通过本地原厂 GL330 程序比较机背和 EVF 两组颜色表。桌面解码器使用流内线性化曲线；同帧与机身硬解的一致性还需另测。
