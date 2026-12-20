# 视频快门与 AF-C · 20261214h 已装

[机身写入与三档核验记录](../../../releases/x2v-20261214h-controls/verification.json)。14h 仅调整控制路径，仍使用 13b 的画质和播放器。已读回新启动周期的 14h 进程和界面，机主确认 AF-C 工作。 [13b](../../../BASELINE.json) 保留用于回退。

**操作**：镜头在 AF，选择 AF-C、单点扩展，人物／动物识别选关闭。点选同一点后第二击不再取消锁定。开启识别可以使用原厂 AF-C，但不能给自选目标发起跟踪。机主在 14h 实测关闭识别后能锁定和取消；开识别时的双击提示已在 [14i 临时版](../record-response-20261214/README.md)。跟踪模型和原厂偏好未改。

## 1.3.16.2 的两个判断

- camera-service 中 CameraObjectImpl::enabled_focus_modes 和 updateFocusMode 都在实际驱动号为 2–5、7 时排除 AF-C（标志值 4）。不是定时器图标导致。还要看镜头能力、镜头对焦环、电子快门和原厂支持掩码。
- X2DCameraStateMachine::checkUpdateFastCaptureAllowed 的函数内偏移 +0x340 读取 sessionDriveMode。0/1 可以过这道判断。6（[原厂枚举](../../../local-verification/shutter-20261213/dcam-observation.log:708) SlowBurst）仅当 System.debug_options 的第 21 位值为 1（0x200000）时通过。+0x1558 将此判断的反值并入禁止条件。sessionDriveMode 对某些会话标志会返回单拍、MultiShot 或退出驱动，所以不能只读 UI 的 6 就认定成功。常规驱动中，6 是两个条件的交集。只读调试选项，未知、状态异常或不支持时不启动。已有两段按键接管 Override(3) 仍必须生效。
- 13b 的 X2VLiveViewImage 中，原厂手势组件第一下释放先发 clicked，第二下发 doubleClicked。后者原本取消跟踪并放大。新逻辑在视频 AF-C、Spot Plus(2)、对象识别关闭且可用时，保留第一个请求；不同点允许换目标。MF 仍双击放大，长按和取消保留。白框是反馈，绿框仍需跟踪器回执，确认焦点还要核实镜头实际运动与清晰度。

## 14h 已装版本的离线核验

在根目录用 .venv/bin/python -B 运行本目录中的 verify_controls.py，参数依次为 local-verification/af-drive-20261214/20261214h 和 local-verification/af-drive-20261214/acceptance/20261214h-results。脚本核对现有本地证据，不执行装机。验收顺序见 [清单](../../../TODO.md)。

## 14b 早期原型，仅作回溯

以下仅描述 14b 原型，不作为 14h 的装机步骤。

在仓库根运行，均不操作相机：

```sh
.venv/bin/python -B native-video/experimental/af-drive-20261214/build.py
sh native-video/experimental/af-drive-20261214/test_guard.sh
sh native-video/experimental/af-drive-20261214/test_watch.sh local-verification/af-drive-20261214/20261214b/af-watch.sh
.venv/bin/python -B native-video/experimental/af-drive-20261214/test_touch.py
node native-video/product/verify_keys.js local-verification/af-drive-20261214/20261214b/ui
```

1. 先读原拍照的驱动、AF 环、电子快门、AF 模式、对焦区域、对象识别和调试掩码。先在原厂流做不按快门的驱动对照；只用本次切换起的新日志和准确 PID 跑 [inspect_log.py](inspect_log.py)，要有 SlowBurst → Fast capture allowed: false → 更新成功，且不能有后续 true。无记录不作已通过。服务更新成功不代表已用实物验证快门。
2. 候选启动后核对实际加载的试验 GUI、Group 13、Override(3)、SlowBurst(6)、调试位、AF-C(4) 与实时跟踪帧；复查快拍状态。先触屏，随后半按并松开，最后全按启停。镜头环往返 MF/AF、菜单与回放、换档、休眠、停止后保持视频另测；保护失效立即退出，不尝试拍照。
3. 正常退拍照、确认驱动恢复与记账文件清空，再恢复 13b。若中途断电，先核对 drive-before-video；slow6:前缀是本轮账，只有在仍为 6 且拍照已就绪时由本轮 drive_restore 处理。旧 13b 不识别此前缀，核清前不要另开视频覆盖原值。
