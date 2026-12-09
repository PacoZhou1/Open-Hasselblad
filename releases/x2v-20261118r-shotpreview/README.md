# X2V 20261118r：M 档彩色取景和快门路由

以已交付 q 为基线。三项修复：只在视频会话接管半按并保留原生全按录像；M 档启动时检查真实彩色帧、必要时一次启动已有取景子流；相机服务异常退出时回拍照，结束旧的过渡界面。

录像算法、三档 DSO、胶片校正、曝光设置和直方图规则未更换。安装包带独立 GUI 资源路径和新启动项，保留 q 完整回退。先 stage 支持文件，再从新 supervisor 验证原生 24/30 短录，把照片待机／存储可用和独立的 25fps 实体快门记录作为 publish 前提。完成后还要核验正常重启真实加载的版本。

本地构建入口：native-video/experimental/shutter-recovery-20261118/prepare_combined.py 和 build_release_r.py。参考现场：local-verification/shutter-black-screen-20261118-132807/M_ENTRY_AND_CLIP.md。真正的高光恢复对照另行验证，不由这个装机包改变曝光红灯阈值。

25fps/M 档可回退合并版已通过用户实机确认（直接可见、半按、全按启停）；相机存 172 帧，报告丢失、写入错误均为零。照片模式恢复后接管为 None。独立 r 包修正了设备端校验命令的标准输入参数后，24fps 和 30fps 均直接进 M 档并取得实际彩色帧；两次分别保存 150 帧和 179 帧，零丢帧、零源帧缺口、零写入错误。每次均正常回到拍照。

20261118r 已写入永久启动项，旧 q 保留。正常重启后核对 Boot ID 已变化、相机运行新版 supervisor 且 GUI 进程映射新版资源库。重启读回时，机背尚在等待选择 USB 联机模式。2026-12-09 再次只读确认运行的是 r，六个关键安装文件与本包 SHA-256 相同。验收范围见 [verification.json](verification.json)。

### 作为回滚点使用

这是对 X2D II 原厂 1.3.16.2 上已验收 [q 扩展](../x2v-20261117q-dynamicrows/README.md) 的增量。回滚到 r 时，保留对应的 q 后端、三个帧率的录像库及匹配的原厂 IQ；本包不包含原厂固件、IQ 或机身校正数据。已有 r 安装的机器先核对版本路径和摘要，无需重复覆盖。恢复时使用原来的版本化安装路径，不把这个 tar 当原厂固件包刷入。q 的外部条件见 [SOURCE_AND_PREREQUISITES.md](../x2v-20261117q-dynamicrows/SOURCE_AND_PREREQUISITES.md)。

2026-12-09 从仓库中的 q／17s 输入运行 `prepare_combined.py` 和 `build_release_r.py`，重生的 44 个文件与冻结包的摘要清单全部匹配。此处验证的是 r 增量文件，不代表继承的 q 原生库可从干净克隆逐字节编译。包内 tar 元数据可能随构建改变，验证以 `payload.sha` 为准。
