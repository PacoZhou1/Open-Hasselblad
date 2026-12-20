# 拍照控制页 Drive Mode 入口

现场 D2 在拍照控制页显示单拍。可用和可写标记都含 DriveMode，8 个底层驱动位全开，未处理图像、没有活动错误。用同一屏幕坐标 305,707 复现无法打开；相邻曝光模式能打开，进退控制页和更改驱动枚举没能恢复。

[原始控制页](../../../../local-verification/drive-hdr-20261217/drive-p0/original.png) · [故障时自拍文字越界](../../../../local-verification/drive-hdr-20261217/drive-p0/timer.png) · [正常 D2](../../../../local-verification/drive-hdr-20261217/drive-p0/okD2-timer.png) · [候选](../../../../local-verification/drive-hdr-20261217/drive-p0/fAexit-timer.png)。同一自拍 5 秒，右侧分隔线从 365 恢复到 469 列。重启界面后原版也能恢复；首次异常状态没有内部宽度数值，不能把“宽度为零”或某个唯一触发顺序写成定论。

修法：[passive.py](passive.py) 去除对原厂 symbol、width、计时 Loader.active 的三个覆盖。不重新实现拍照、控制页点击或强制开启不可用功能。[显示层](face.inc) 无手势，跟随原厂按钮状态、保留边框，资源失败则显示原图标。机身无诊断脚本版 DriveAttach.qml 摘要 d6462c3f045ccb84e7e0eff77de65ea26665812b6d58420fc08126e896997469，D2 会话临时加载，源文件已还原，复测拍照 → 30p 录像待机 → 拍照 → 再开菜单，机主手点两次都成功。未改开机选择器。A5 增加 4 亿像素图标和第八个选项，整包待机身验收。

[交还记录](../../../../local-verification/drive-hdr-20261217/drive-p0/handback.json)。在仓库根运行 .venv/bin/python -B native-video/experimental/drive-hdr-20261217/drive_focus/test_entry.py local-verification/drive-hdr-20261217/20261217a5/release 复核按钮。纯原厂控件在模拟的自拍退出时也会有锚点提示；未见点击失效。后续继续覆盖关机在视频、回放、插拔和长时间拍摄。
