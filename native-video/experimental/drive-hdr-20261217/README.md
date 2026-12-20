# X2V · 2026-12-17 · Drive Mode 与高光

**本机常驻 [20261217a7](../../../releases/x2v-20261217a7-field/verification.json)，回退目标 D2。** A5 的 80 MiB 实机写盘等待使其止于临测，已撤下。A6 扩容后使用 128 MiB，但沿用录像的保护档会使六张分支卡在 14 位。A7 分开保护档，沿用 A6 四档录像库。T8 独立临测，不单装 P1。交接以 [TODO](../../../TODO.md) 和每次开机读回为准。

| 从 D2 出发 | 适用范围 | 限制 |
| --- | --- | --- |
| [20261217a7](../../../local-verification/drive-hdr-20261217/20261217a7/release/manifest.json) | 日用候选。Drive Mode、AF 回执、RAW 直方图、普通回放肩部 | 30p 使用自适应写盘缓冲，其余三档录制库与 D2 一致；按机主要求只验 4 亿入口、选中、准备和切换，实际合成未验 |
| [20261217t8](../../../local-verification/drive-hdr-20261217/20261217t8/release/manifest.json) | 独立临测。同一 Drive 修复加手动 HDR 回放、24p HDR 待机监看，不含 30p 新写入和红框修复 | 禁止永久发布。24p 有试验取样，25/30/50p 的录制库与 D2 一致。初始 HDR 关闭 |

两个包都以 X2D II 100C 1.3.16.2 上已安装的 D2 及其依赖为前提，不可叠装。A7 已转为开机版本，重做 T8 对该基线的依赖、切换、回退和验收，再临测。不改变 [Git 回退基线](../../../BASELINE.json)。[本轮包校验](../../../local-verification/drive-hdr-20261217/verified.json)。

## 优先事项

- [30p 漏帧与红框](capture/README.md) · [Drive Mode 现场](drive_focus/README.md) · [三档 709 对比](rec709/strengths/README.md)。用户镜头、人物识别、AE 和文件设置以交还时实读为准，禁止从旧清单覆盖。30p 的交接测试按 capture/review_take.py 验三份独立素材目录，另核对真实录制体验和温度。
- 只有 A7 是日用合包；T8 只能单次 opt-in 调试，不能替代日用。之后按新的机身版本重做 HDR 包。

## 4 亿像素

[驱动模式预览](../../../local-verification/drive-hdr-20261217/drive.png) · [接线](drive_six.py) · [模式与按键](SixDrive.qml) · [偏好与回执](six_integration.inc)

- 在驱动模式第四行右侧点「4 亿像素」。点选不拍，选中后回取景、半按请求对焦、全按一组。等待期间不排队，完成后仍选中。选择原厂驱动或录像退出。菜单半按返回的同一手势不会触发。MF 不主动驱动镜头。旧实验菜单保留单次确认入口。
- 这是独立的拍照选择状态。原厂 1.3.16.2 的 MultiShot(7) 只用于内部会话，设置接口对其不落盘。单独配置 Auto6(2) 也不能保证按键变六张。录像单独使用 SlowBurst(6)，由原厂维持 AF-C。4 亿模式用 SelfTimer(2) 阻止原生快速拍照并接管两段按键，使用原厂 AF-S 或镜头 MF；不改自拍延时。4 亿的界面隐藏原生倒计时标志，拍摄由独立 Auto6 会话请求。不能直接用 SlowBurst(6)，实测它会强制进入 Still14bitHs(18)，导致 16 位准备检查失败。这里的半按调用原厂 AF-D 使用的对焦方法，尚未证明等同完整的原厂半按测光和跟焦策略。真实快速按下仍需机身确认，尤其要排除多出一张普通照片。
- 每一次新全按先核对会话、取景和归属，再走已有单次原厂 Auto6 曝光调用。开机仅在偏好和原厂保护档相符时恢复选择，不回放旧命令；捕获后恢复曝光锁、文件格式和 MultiShot 设置。拒绝无法确认的保护或系统调试选项。已在 [34 项模拟](../../../local-verification/drive-hdr-20261217/20261217a7/job-tests.json) 和 [三次界面加载](../../../local-verification/drive-hdr-20261217/20261217a7/drive-preference.json) 中验证，A7 已验证机身双向切换与 16 位准备，机主选择暂不实拍；六张、合成、可读性和真实细节增益待机主拍摄后另验。
- 实拍要求：无卡使用内置 SSD，空余大于 4 GiB。三脚架、静物、稳定光线、画面中心和边缘均有清晰纹理，先确认合焦。机主自行触发。六张 3FR 保留在 DCIM，对齐通过才另存 SSD/X2V_400MP 的 23310×17482 DNG；约 815 MB，需在电脑检查。既有两组弱纹理实拍均未通过对齐，不能用模拟几何通过替代实景解析力或色准。参见[原测试](../field-20261215/README.md#4-亿像素)。

## HDR 与回放

1. A7 和 T8 均使用[新肩部曲线和双图](rolloff/README.md)。中灰不变。白平衡和颜色矩阵之后，按线性峰值缩放三通道。不是传感器增档，不把已有剪切还原成纹理，不改原始 MOV。日光补绿是独立后期估算，未默认进入相机。可用[对照图](../../../local-verification/drive-hdr-20261217/rolloff/edge-refined.jpg)检查影响。[原生播放器交付](playback/NATIVE.md)。
2. T8 [相册](../../../local-verification/drive-hdr-20261217/gallery.png)的「下一段 HDR」只作用于下一次选取，点第二次取消。缺帧保持已显示的图；断流、退出或资源异常只退一次，不自动重亮。C8 禁止重用。覆盖重复打开、换色表、长暂停和超时的[离屏对比](playback/README.md)。实际 OLED、播放速度仍待机身验证。
3. T8 的[实验性功能](../../../local-verification/drive-hdr-20261217/monitor-menu.png)仅在 24p 视频待机、状态允许时可选「HDR 监看」。返回取景后发起一次，切菜单、EVF、开始录制等撤销。原始取景流不改，HDR 试验取同帧底图和增益。新帧按时间、进程和槽位校验；额外取样有开销。见[原生取样](monitor/README.md)与[实文件时序](../../../local-verification/drive-hdr-20261217/monitor/cadence-t8.json)。
4. [端到端离屏回放](../../../local-verification/drive-hdr-20261217/20261217t8/present.json)使用已有 24p 素材、模拟机身代理和色表、真实 C 主机取样与 Qt 文件读取和交换：52 对全收到，提交 52 帧，第 47 号恢复，最长间隔约 93 ms。高亮、前景各开关一次。不是硬件播放帧率，未证明无物理频闪。

## 复核

在仓库根目录运行 `.venv/bin/python -B native-video/experimental/drive-hdr-20261217/verify.py`，只读候选文件和已有证据，生成汇总。依赖本机已有源码、工具链、参考包和私有素材。A7 的构建入口是 `build.py 20261217a7`；保留已装版本与旧 T8，只用新版本号进行后续开发。候选只输出到本机 local-verification，不创建装机通过标记。相关检查：

- [Drive](test_drive.py) 传实际 release 文件夹；[偏好](test_session.py) 传版本；[六张事务](test_jobs.py) 传 A7 release 文件夹。后者使用临时目录和模拟机身边界，实际执行包内脚本。
- [回归](regress/README.md)传各 package.tar 路径。AF 写入需确认同代回执；未截断的最高码与真正饱和分列。9 次模拟触屏跳转和 3 种中断通过。[A7](../../../local-verification/drive-hdr-20261217/regress/20261217a7-om6_uqjq/result.json) · [T8](../../../local-verification/drive-hdr-20261217/regress/20261217t8-iib_bufa/result.json)。
- T8 以 `test_hdr_ui.py 20261217t8` 和 `test_live.py 20261217t8` 检查，另跑 [test_present.py](test_present.py)。主机交换数字受负载影响。
- D2 录中防抖模式与 11 月代码对照：实际依赖为同一 `libx2v_motion_capture_20261117b.so`；模式选择、设置及录制启停逻辑相同。运动遥测与画面收益需分验，参见[原片限制](../recovery-20261216/audit-af/SUBSET-A6.md)。不更换行程或绕过保护。
