# X2V · 哈苏 X2D II 100C 视频扩展

**唯一开发线是 `main`。** [Git 归档基线](BASELINE.json)和已装机版本分开核对。当前机身以启动读回和[验收清单](TODO.md)为准，不按目录日期或聊天记录选择包。

这是已有 X2V 依赖的机身升级包，不是哈苏官方固件或裸机安装包。原厂升级后应重新核对兼容性。

**稳定基线 [20261220a2](releases/x2v-20261220a2-field/verification.json)，回退 20261219a1。** 录像构图安全区和自动 M / 手动 ISO 联动，已重启核对首次加载与常驻标记，机主已确认两项功能以及切回拍照的恢复。[操作与验证说明](native-video/experimental/framing-manual-20261220/README.md)。

**历史 [20261219a1](releases/x2v-20261219a1-field/verification.json)，回退 A7。** 录制时跟踪状态恢复候选。实机已确认 A1 冷启动、控制页和文件；录制中能再次提交点选，原目标跨开录保持仍须明场复测。使用 AF-C＋单点扩展、识别关闭。[本轮边界](native-video/experimental/vot-rec-20261219/README.md)。

**历史 [20261217a7](releases/x2v-20261217a7-field/verification.json)，回退到 [D2](releases/x2v-20261216d2-field/verification.json)**。已在拍照、视频两种状态下分别正常重启并读回。30p 四段共 1,599 个原生帧号连续，含重启后首段；AF-C、人物识别和高感降噪同时工作。4 亿像素从 Drive Mode 选择，单独使用 16 位拍照路径，已验选中与双向切换，真实六张和 DNG 成像待机主测试。视频回放仍是 SDR，独立 HDR 试验不随此包发布。[A7 操作与边界](native-video/experimental/drive-hdr-20261217/README.md) · [D2 历史实测](native-video/experimental/recovery-20261216/README.md)。

当前稳定标签 **`x2v-20261220a2`**。保留 `BASELINE.json` 列出的全部依赖。A2 → A1 → A7 是回退顺序。历史标签 **`x2v-20261213b`**，与[实机重启核验](releases/x2v-20261213b-drive/verification.json)一致。**13b 是增量包，不能单独安装。** 本次归档包含 12b 的图像处理与播放器、13a 的会话和快门保护、13b 的界面。校验失败时 13b 启动脚本回退到 13a；不要清除旧依赖。新降噪和额外坏点名单不在本版内。

**12 月 14 日对照版 [20261214h](releases/x2v-20261214h-controls/verification.json)**。已核对新启动周期的加载器、监管进程、界面和 30p 画质组件。它用低速连拍保护替换 13b 的自拍定时，沿用原画质和播放器；当时的 Git 回退基线为 13b。机主确认 AF-C 正常，单点扩展、人物／动物识别关闭时双击能锁定和取消。[14i 提示与开录反馈](native-video/experimental/record-response-20261214/README.md)已临时实测，未设置为开机版。历史 30p 的中途漏帧需独立核验；测试结果见 [TODO](TODO.md)。另见[快门与 AF-C](native-video/experimental/af-drive-20261214/README.md)、[三档画质](native-video/experimental/quality-20261214/README.md)和[全高 50p](native-video/experimental/full50-20261214/README.md)。

## 13b 历史基线：历史故障与原保护逻辑

- **拍照菜单**：旧入口要求 11 个原厂项按固定顺序全部加载，网格存在但子项尚未建好时可能错过挂载。现在跟随可见网格和空位，网格或内容重建就重新挂载，不依赖视频模式。末格已有原厂功能时不覆盖。
- **视频快门**：机身快速拍照可绕过按键转发。视频服务接管后，在建图前、发布就绪前验证驱动保护及原生按键计数；不调用拍照或自拍倒计时。借用原厂延时驱动仅阻止快速拍照，切勿因看见 SelfTimer(2) 就在视频中改回单拍。确认拍照已接管后才恢复原驱动；异常退出的恢复记录位于 video/drive-before-video。视频 UI 分别覆盖控制页图标并隐藏原生秒数和取景提示，离开视频恢复原绑定。日后回归必须覆盖 MF、不放大、换镜和重启；GUI 注入不经过实体快门计数，不能代替实按。
- **故障证据**：这次原厂静态拍摄先请求了不存在的流，随后服务异常退出，测距线程错误出现得更晚。崩溃前没有录像计数或开始命令。可以判断请求走错了链路，不能据此断言已拍下一张照片，或所有崩溃都来自同一调用者。验证数字见 [更新记录](CHANGELOG.md)。

## 模块边界

| 模块 | 职责 | 不能破坏的行为 |
|---|---|---|
| 启动脚本与加载库 | 校验整套 GUI、会话、监管和 AF 依赖；失败时调用上一版启动脚本 | 不混用跨版组件。启动文件存在不代表实际加载，还要核对进程和界面库。 |
| supervisor.sh | 接收 gui.cmd 中带 ID 的意图，串行调度并发布 state.json | mode 是目标，session 是实际会话，phase 是片段阶段。命令信箱只有一个槽，必须等待确认。 |
| session.sh | 交接相机服务，建立读出与取景，管理视频源 PID | RAW 有帧不等于彩色画面可见。缺流只补对应子流。不能只看一个 stream_group 值。 |
| main.qml、X2VMainContent、BodyKeys、ShutterCounter | 实体计数 → 排队 → 启停，处理曝光等待和遮挡页 | 一个动作只能有一个启停来源。换源取消旧回调，首次读取仅建基准；长按和重复事件不得多录一段。 |
| ExperimentalVideoUi、ExperimentalMenuEntry | 拍照和视频共用主菜单入口，视频参数栏单独显示 | 不依赖菜单名字和排列。子页隐藏入口；重建后只允许一个入口。 |
| AF、跟踪、曝光 | 按机身状态和用户意图驱动镜头与曝光 | 待机停发会唤醒机身的操作，MF 不停彩色取景，回 AF 不自行锁定；曝光应用完才执行排队的录像。 |
| SSD、回放与 USB | ProRes RAW MOV 集中存放，元数据按片段关联；DNG 每段一目录、帧号连续 | 存储交给电脑时禁止开录。先完成封装再刷新相册。文件、索引、缩略图和回放分别验收。 |

## 一次交接看哪些状态

状态来自 `/tmp/x2v-product/state.json`，界面诊断来自 `gui-state.json`。界面遥测有时限；旧快照不能代替当前服务和机背画面。

0. 开机：核对本次开机标识、实际控制者、界面是否只加载一次。视频关机残留的驱动记录与跟踪偏好，必须在原厂仍持有设备且可恢复时处理。不要绕过开录前检查。用户取消、关机或导出存储优先。
1. 拍照：`mode=photo, session=down, photo_ready=true, source_pid=0`，没有在途任务；原厂拥有快门。
2. 进入：先确认服务归属和全按转发。原厂按键策略 0/1 允许拍照，2 只拦半按，3 同时拦两段。未确认不能宣布视频就绪。
3. 视频：session up、状态新鲜、档位匹配、有效 PID、RAW 和彩色帧增长，过渡结束。控制页不启动录像；取景时才能开始，已开录时停止优先。视频图仍在走帧时原厂弹窗仍可让控制页停留；另外核对原厂页面为 liveview、live_view_state 为 Active 及 AF 上下文为 viewfinder。
4. 片段：`starting → recording → finalizing → saved`。开录只让本次视频源持有接收器。以同片写入进展显示红框，不能把按键、后台确认和首帧写出当作一个时刻。[首按与回退对照](native-video/experimental/recording-incident-20261215/COMPARISON.md)。切档只排队一次；换源或退出取消。查实际 MOV 和逐帧记录，区分启动和中途丢帧。
5. 短待机：醒来确认同一源的 RAW 与彩色帧都恢复，否则受保护重建。此前 25fps 约 2–3 秒只覆盖短待机，不代表深睡。
6. 退出或故障：先保片，再归还原厂，清理过渡和旧输入。服务死亡不得无限重进。检查真实画面、快门归属和电源响应。

## 开发与发版

- 13b 后续验证见[坏点、ISP、动态范围及菜单](native-video/experimental/high-iso-20261213/20261214-review.md)和[高帧率可行性](research/full-fov-pipeline/PRORES-RAW-FEASIBILITY-20261214.md)。它们是实验记录，不改变基线。半按菜单的离线候选：依次运行 `.venv/bin/python native-video/product/shutter/menu_candidate.py` 与 `.venv/bin/python native-video/product/shutter/test_menu_qt.py`。发布时必须同步核对启动等待条件、加载器和 GUI 主文件三者版本，含使用 `$ROOT` 的相对路径。
- [源码与回归](native-video/product/)：下次以 BASELINE 指定的包及其 dependencies 为父版。图像处理见 quality/，快门和界面见 shutter/。旧的 release.py 和 input.patch 只对应 12a。
- 在根目录运行 `.venv/bin/python native-video/product/check_baseline.py` 核对整条依赖、启动与回退链。快门回归：`sh native-video/product/shutter/test_guard.sh native-video/product/shutter/drive.sh`；界面回归：`.venv/bin/python native-video/product/shutter/test_ui.py`（PySide6）。不需要连接相机。
- 真机一次仅一个操作者，按 [设备协调](TESTING.md) 登记。确认机型、固件和上一版，拍照空闲、无 USB 导出、无存储任务、温度电量正常，保留回退。临时验收和正式装机分开。
- 发布顺序：隔离目录准备 → 正式加载器启动验证 → 实体与片段验收 → 发布启动项 → 系统恢复只读 → 正常重启，核对 Boot ID、实际监管进程、GUI 库、输入归属、错误状态。失败时停止发布、回到上个完整版本，不删除其依赖。
- 一个发行提交一并更新 BASELINE、源码、回归、正式包、验收摘要、CHANGELOG，标记不可变版本标签。分支开发先对齐 main；合并后删除已合入的临时分支。不要把调试日志、原片和临时工作目录当发布包。

## 插件改动的最小回归

| 改动 | 必查的相邻功能 |
|---|---|
| 菜单、加载器、曝光页 | 冷开机不进视频打开实验性功能 → 退出 → 视频菜单返回 → M→A→M 立即按快门；满格和子菜单无重叠 |
| 快门、读出、AF、帧率 | 24/25/30 各真机启停；半按、长按、快速二按、切档、回放、退出后拍照；核对一次开始和一次停止，不能只发软件命令 |
| 自动对焦、跟踪 | MF↔AF 画面正常、丢失后不继续旧目标、跟踪取消、菜单与电源及时响应 |
| 待机、USB、存储 | 短按不自亮；唤醒有新 RAW 和彩色帧；USB 倒卡期间不写盘；正常关机、重启；历史相册与新片均可回看 |
| 画质、帧调度 | 保留原始同帧证据。核对分辨率、解码、持续帧号、丢帧时间与写入错误。任何录制中段丢帧都不能算稳定通过 |

这是后续回归清单，不代表本次重测了所有历史功能。实际覆盖见 [本版验收摘要](releases/x2v-20261220a2-field/verification.json)。

## 联机防休眠

Mac 登录代理 `local.x2v.usb-awake` 每 30 秒尝试续期，只作用于指定机身。机身看门狗按自身时钟管理 120 秒租约，无全局唤醒锁。正常到期恢复原 300 秒；进程被杀或关机时不能依赖退出回调，重连会核对进程和设置。此功能随这台 Mac 登录运行，不随相机发布到其他机身。

状态：`.venv/bin/python local-verification/usb_awake.py status`；关闭：`.venv/bin/python local-verification/usb_awake.py uninstall`。查看时间与返回值，不能仅凭代理进程存在判定保活成功。
