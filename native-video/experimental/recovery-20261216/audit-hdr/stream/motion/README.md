# C6 连续窗口候选

机背视频的运动与静帧共用一个 playback 窗口、同一张原厂全尺寸色表和一个照片着色器。只能用于临测视频相册；候选没有安装代码。原厂表、屏幕、输入与回收的约束见 [上一级说明](../README.md)。

## 接线

由上游生成 C6，使用同级播放工作区的 motion.py:surface 改 PrrFrameSurface.qml，motion.py:main 打开按需供帧绑定；提供 --hdr-motion 的三槽播放器。将当前目录加入 Python 搜索路径，依次对 main.qml、C2HdrWindow.qml、C2Surface.qml、StreamPair.js 的字节串调用 carry.build(name,motion_window.build(name,data))，最后追加 motion_window.assets()。这一版关闭旧的每张 PNG 回读，独立窗口每 15 次提交可在 diagnostic 下记录 X2V_HDR_MOTION。不要用原 SDR 预览计数器代替此窗口的提交证据。

- 播放中读取 486×364 底图和增益图，暂停、终帧为 972×728。都使用 P3-D65、底图 γ2.2、增益 γ1、容量 0–4。按同一帧的完整影像对切换，不交叉采样两个序号。主窗口仍保留 B5 的 SDR 双缓冲和控制条。
- 同片对齐到会话、操作、请求、相位、代次；刚送到的帧代次必须精确一致。加载完成的运动帧最多落后 3 代且不超过 180ms。正常原厂色表加载中的旧内容仅限同窗、同片、已交换过的那帧，carry.py 给这张帧放宽至 8 代，180ms 上限不变。其他情况保持原限制。
- 一个当前图像对、一个加载中的图像对、最多一个可替换的候选。未使用的排队帧直接回收；已建纹理节点的图像在节点销毁时 releaseHdr。运动供帧端据此更新已见序号和仍持有的三组槽位，不依赖固定延时清理。
- 同片暂停、继续、拖动时先给主窗口 SDR 前景，最多保留原窗口 900ms。过期运动帧主动隐藏；恢复要有新鲜帧成功交换。真实换片、回到取景器、停止、退出、失去授权或错误时销毁。10 秒临测上限由新帧的提交续期；停在一张图不会永久持有。保留 C6 的初始 950ms 守卫和 500ms 正常色表换代守卫。

## 离线证据

在项目根目录使用 .venv/bin/python -B 运行本目录相应脚本。依赖已验证 C6 包和 audit-play/hdr-output/motion-hdr 的实片 PPM。这里的屏幕测试通过 Qt 软件后端及模拟原厂服务执行；显卡数学检验另用桌面 OpenGL，均不证明实机 10 位输出、物理亮度或持续帧率。

| 检查 | 结果 |
| --- | --- |
| [test_motion.py](test_motion.py) · [lease](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/lease.json) | 22 次通知，各归还一次；初始播放→暂停→播放→终帧→播放→过期→恢复共用一次申请，换片和 EVF 另测。 |
| [test_joint.py](test_joint.py) · [joint](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/joint.json) | 使用真实 C6 PlaybackSession 和供帧 QML，替换外部传输。首 16 次运动通知各一次提交。整段含更新、拖动、错源、重复、无槽、正常结束：28 通知、27 加载、26 提交，28 次归还，无遗留槽位。 |
| [test_controls.py](test_controls.py) · [controls](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/controls.json) | 原 SDR 双缓冲与真实控制条，主窗直接点击暂停、拖动、继续、返回，另送键盘事件。16 代 SDR 与 HDR 同步准备，最后主窗有焦点，原相册预载恢复。实体触控还需现场确认。 |
| [test_streamload.py](test_streamload.py) · [默认](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/stress.json) · [--carry](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/stress-carry.json) | 每组 96 个输入时点、限三槽，模拟两次 95ms 读图线程阻塞；20ms 组另人为屏蔽首 335ms 交换通知。40ms 组实际接收/提交 94/92，20ms 组 88/67。启用 carry 后两组均一次申请，正常运行中意外隐藏次数 0；不代表没有丢帧。 |
| [test_motion_gpu.py](test_motion_gpu.py) · [GL 结果](../../../../../../local-verification/recovery-20261216/audit-hdr/stream/motion/motions-gpu.json) | 16 张实片原厂 GL330 程序与独立 CPU 的最坏差值 0.63707/1023。统一 180 档表、H≈2.9565，湖面第 149 帧按运动分辨率比较：暂停与运动亮度码差平均 −0.294/255，P95 绝对差 1.523，平滑区域 P95 0.222；边缘最大 17.94。仅调 H 从 3 至 2.9565，固定表时平均 +0.521/255。 |

[timeline.py](timeline.py) 仅读取操作方已保存在本机的版本目录日志。参数为版本号；按进程和窗口申请批次汇总，剔除重复截取片段和缺少原机日志前缀的桌面测试。若日志不完整，仅输出最后看到的累计值与覆盖到的区间，不能把未观察到的事件视为未发生。
