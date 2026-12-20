# 机背 HDR 的申请、合成与回收

**可复用的是原厂照片显示链；单独打开 HDR 开关不足以显示 HDR。** 结论来自本地 1.3.16.2 的 QML、GUI、Weston 和已存日志。未操作设备。下文把客户端高亮请求、实际图层、增益合成、面板结果分开判读。

| 场景 | 谁发出或撤销请求 | 画面含义 |
|---|---|---|
| 原厂相册单张、网格、仍显示列表的评级等浮层 | [BrowseView.qml:45–59](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/BrowseView.qml:45) 在列表或网格有效可见性改变时写入共享 `Constants.hdrRendering`；二者都隐藏则写 false。父页面 [MainContent](../../../../resources/gui-resources/3/qt/qml/app/qml/MainContent.qml:716) 负责显示相册 | [playback 独立窗口](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/FlickablePreview.qml:747)随此值显隐。网格 [allowHdr=false](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/BrowseGridItem.qml:69)，有窗口仍可只有 SDR。预加载时子状态 list 也不能证明可见 |
| 单张 HDR 按住、松开 | [默认将 disableHdr 绑定到按下状态](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/FlickablePreview.qml:1015)，调试模式才点击切换 | 仅停用、恢复增益并更换相应 LUT；窗口与高亮请求可全程保持。不可要求按住期间出现回退日志 |
| 首次引导视频 | [创建前请求 10/10/10/2](../../../../resources/gui-resources/3/qt/qml/app/qml/MainContent.qml:658)，进入 video 时关闭自动亮度、设引导亮度并申请高亮。Done/Error 置 false，50ms 后结束，默认页打开自动亮度 | [ftgVideo](../../../../resources/gui-resources/3/qt/qml/app/qml/mainmenu/FirstTimeGuide.qml:274) 独立窗口，不能当作任意片源自动 HDR 的证据。只在此 QML 路径找到显式格式设置，不据此推断普通相册实际输出位深 |
| 拍后预览、联机、实时取景、新视频相册 | 拍后 [allowHdr=true](../../../../resources/gui-resources/3/qt/qml/app/qml/exposescreen/Exposing.qml:88) 只是内容许可；联机预览为 false。未找到这些界面独立申请同一开关的证据 | [原厂视频状态固定 false](../../../../resources/gui-resources/3/qt/qml/app/qml/viewmodels/BrowseViewViewModel.qml:66)，[播放命令体仅日志及注释](../../../../resources/gui-resources/3/qt/qml/app/qml/viewmodels/BrowseViewViewModel.qml:374)。本机视频相册绕过原厂 browse_view，现有 RGB888 PPM 不包含可逆高光 |

### 原厂内部证据

1. 这是共享布尔值，没有按页面计数。主窗口 [注册在 Constants.window](../../../../resources/gui-resources/3/qt/qml/app/qml/MainContent.qml:40)。`CommonConstants::setHdrRendering` 更新 UI/快预 LUT、发变化信号，并将主窗口 `beforeRendering` 连到 `syncHighBrightnessMode`。渲染线程等待 BufferConfig 就绪，仅在缓存值不一致时发送请求，状态对齐后断开回调。这个缓存不是面板回执。
2. `BufferConfig::setBufferHbmMode` 向 Eagle 提交 `set_buffer_display_mode`：true→2、false→1。Weston 在 `EagleOutput::setBufferDisplayMode` 按客户端保存请求；资源销毁时也清理。与输出 `Mode:`、`set_user_scene`、`set_display_mode` 是不同字段。Eagle shell 对标题 playback 有独立分类，标题并不授予亮度。
3. `EagleOutput::repaint` 合并客户端要求；`VSyncControl::repaint` 对当前平面执行 `eagle_fb_is_10bit`。要求高亮却没有 10 位平面、普通请求与 10 位平面相遇、客户端相互冲突时，会出现 `Brightness inconsistency`，清空本轮待提交的图层设置。帧到达后显示场景还要经垂直同步协调。**10 位纹理、10 位窗口请求、实际 10 位平面不是同一件事。**
4. `EagleOutput::lutFilled` 下游将余量乘 10000，`WaylandMonitor::eagleLutCompleted` 记录 `Lut received: …::HdrPixels N x y` 后把 H=N/10000 传给 PanelMonitor；着色器用 2^H 作为线性显示上限。此值可随面板和环境更新；[旧日志节选](../../../../local-verification/recovery-20261216/audit-hdr/lifecycle-baseline.json)中同一 GUI 进程依次见 H=0、3，却只见 Weston 请求 1，没有 HDR 窗口显示记录。不能把 H=3 或收到 HdrPixels 当作已经上屏或传感器增档。

核查版本 SHA-256 前 16 位：camera-gui `b1b643cb36176cd5`、eagle-shell.so `7408894835344ecd`、eagle-backend.so `7d393c1b0cfecca3`。均为本地提取件；升级后重新核对。

### 色彩与高光条件

原厂 `photoFragmentShaderFilename` 对应外部 OES 纹理；`imageFragmentShaderFilename` 对应普通 2D。两包桌面程序哈希一致；只适配 GLES 语法与纹理入口后，16 种条件×12,288 像素同一 RGB 输入和桌面版差异小于 0.00001 个 10 位码，见[对照脚本](shader_parity.py)和[回执](../../../../local-verification/recovery-20261216/audit-hdr/shader-parity.json)。没有验证 OES 解码、YUV 转换和机身 GPU。

- 先于 SDR 肩部与硬裁，从同帧白平衡、矩阵和增益后的线性值取色；底图用 P3 γ2.2，增益参数、图像帧号、LUT 和屏幕余量必须匹配。底图与增益图都可用后才换帧。HLG 预合成路径只走一次原厂 HDR LUT；余量或面板变化要重算暂停帧。原有 sRGB PPM、LogC4 码值、8 位截白后的图像均不可直接代入。
- 未触顶的明亮原色保留线性 RGB 比例，不按“亮就变白”处理。分开核对白纹、肤色与彩灯、单相位剪切、四相位全部到顶；全剪切只能抑制假色。负通道、超色域需另验；[九帧试验](REPORT.md)不是标准色卡或面板标定。

### 不改原厂服务、不主动写共享状态的复用边界

**现有原厂 QML 中没有已验证的独立视频 HDR 入口。** 原厂应用仅见主窗口、相册 playback、首次引导 ftgVideo。普通视频页既不持有相册窗口，也不能通过同名窗口获得高亮；单独创建 10 位窗口仍可能与主界面的普通亮度请求冲突。`GuiConfig.setHdrSurfaceFormat()` 改变的是默认格式，不是当前某个视频窗口的本地设置。引导页还会写自动亮度与背光，不应借用。

只存在**条件性研究方向**：若用户本来就在原厂相册列表，原厂自己已授予高亮且实际 10 位层与 LUT 均确认有效，才可研究同一 GL 上下文中的内容层。窗口与 [hdrContentContainer](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/FlickablePreview.qml:782) 是组件私有 id；[BrowseListView 对外别名](../../../../resources/gui-resources/3/qt/qml/app/qml/browseview/BrowseListView.qml:40)不提供视频挂载点。还需本地 UI 适配，处理遮挡、按键和缩放，并在离开列表、失焦、换面板或授权失效时立即撤下。该方向不是可调用接口。若要求连原厂页面自然产生的共享状态变化也没有，就只剩已建立的窗口，不可主动开启 HDR。实时取景和独立视频相册保留 SDR。

### 下一次只读取证

使用已有可读日志的**短单段副本**，同次启动、同一 GUI 进程、相同环境光和屏幕，固定外部观察曝光，记录动作时间。无须改设置、打开调试项、清日志、重置引导或向显示服务发命令。

1. 由操作者按日常方式展示：取景基准→普通照片→网格→已确认带增益图的 HDR 照片→按住 HDR 图标再松开→返回取景。另取一段视频相册播放/暂停/拖动/退出作对照。机背、EVF 分开。预置素材不存在时记录缺口，不为取证新拍或修改原件。
2. 对各副本运行 `python3 -B native-video/experimental/recovery-20261216/audit-hdr/lifecycle.py 片段.log`；可加 `--first`、`--last` 选择行。只解析本地文本，不连接设备；按时间保留窗口、合成层尺寸、请求、LUT、余量和冲突。滚动日志不可跨重启合并，客户端地址可能复用。
3. 窗口证据看 `HDR window visible`、playback 图层已显示且未滞留 staging；申请看同一 Weston 客户端 2→1。检查同段的冲突、LUT 失效与错误。窗口显示和合成就绪仍非物理 HDR。若没有实际 10 位平面或面板测量，明确留空。退出后复核图层消失、亮度/自动亮度和参考白恢复，排除闪白、粘住高亮。
4. 按住/松开用同帧固定曝光的外部亮阶观察或亮度计，核对白纹层次与颜色，不用截屏亮度代替。默认日志未必输出 `disableHdr`；仅凭 `Flickable HDR preview visible` 或直方图日志不能判增益生效。实际光度、面板模式与原始动态范围分别验收。
