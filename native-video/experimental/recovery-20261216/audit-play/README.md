# 机背回放和 RAW 直方图：离线检查

打包时在已有 `player_ui` 和 `main.qml` 变换之后、计算文件哈希之前，按顺序套用 `play_audit.TRANSFORMS`、`exit_guard.TRANSFORMS`。前者加入回放断连/卡帧处理、末帧重播和显示计数，后者取消已排队但还没执行的重播/切片，避免退出后重开。

从仓库根运行，测试只读本地 tar 和留存数据：

```
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/test_ui.py 20261216a6 --guard
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/test_edges.py 20261216a4
```

- A4/A5 的 UI 测试先离线套用两项变换；A6 已打入第一项，`--guard` 只在主机上补第二项。已含两项的版本用实际版本号且不加 `--guard`。测试验证每个读取文件的 SHA，模拟播放器命令、状态和本地 PPM；Qt 双图加载、触控及换帧用真实界面代码。结果在 `local-verification/recovery-20261216/audit-play/`。界面测试并不测硬件解码速度。
- 直方图测试使用 A4 留存的 50-human 样本和七组构造边界。最暗线性档（约 1/256 可用范围）达到单通道样本的 1% 才亮低光灯；高光灯要求截断样本达到 0.1%。柱子表示分布，灯表示覆盖率，不能把高光柱非空算作截断，也不能把低光报警解读为全部不可恢复。

实机需由持有设备的操作者独立验证：

1. 进入固定片段前开现有 `diag30:` 诊断，选相同取景状态与同一段已知帧数的 MOV，避免测速中截图。保持自然播放，不暂停或拖动，等到 `ended` 后再读稳定结果。独立交互测试另开一轮。
2. 播放器 `/state` 的 `count - playback_skipped` 是自然播放完成时的发布数，须核对与开播前、结束时 `generation` 差值一致。它不是显示数。
3. `gui-state.json.prrMeter` 应有 `active=true`、`interrupted=false`、`errors=0`、`last=generation`，且 `swaps ≤ loaded ≤ requested ≤ 发布数`。报告不同序号进入交换回调的次数、首帧延时、最大间隔及 `1000 × (swaps - 1) / playMs`。中断过的轮次不算平均帧率。回调是界面交换的近似，不能证明实体屏逐帧扫描。
4. 单独验证暂停、进度轨道拖到头尾和中间、松手只跳转一次、末帧重播、跳转时返回和重播时半按退出。退出后播放器应回到 idle，且不再打开已退出的片段。

## 可关闭的界面交换实验

在以上两项变换后追加 `swap_trial.TRANSFORMS`，同时处理 `main.qml`、`PrrFrameSurface.qml`。仅诊断指定片段时启用，日常播放沿用原行为。A7 原包没有该实验入口。主机运行：

```
.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/test_swap.py 20261216a7
```

测试从包内读取原版 QML、核 SHA、补当次实验变换，使用四个本地 972×728 PPM、模拟播放器和真实 Qt 换帧回调。结果在 `local-verification/recovery-20261216/audit-play/swap/result.json`。两次双发对照先后顺序相反；留存 24 次更新的交换数分别为普通 19、23，实验 24、24，均匀供帧两组都是 24。主机渲染时序有波动，这些数不是机身帧率或对机身提升的预测。

实验包通过已有诊断入口接受 `diag30:playtest101-0-0`（A，原样）或 `diag30:playtest102-1-0`（B，上一帧交换后再切换）。101/102 是每次更换的数字，末位是已载入相册的 0 基索引。先等待闲置、无待截图任务，选择同一 MOV，保持取景条件和播放器配置一致；这两个实验命令不触发额外截图。B 只延后已经加载但上一帧还没交换的图像，不增加帧槽；32ms 计时器兜底，暂停、跳转和退出均解除等待。自然结束后再等一次界面状态刷新，比较 A/B/B/A。

`prrMeter.supply` 复用现有状态请求。只比较自然播放完成、未拖动/暂停、最后序号一致、没有图像错误的轮次。按 `count → published → requested → loaded → swaps` 查损失；`held` 计暂存，`expired` 计兜底。需要同时看首帧、最大间隔和总时长，不能用更多交换次数掩盖延迟。状态抽样 `meanMs/maxMs` 顺序是读取、实际等待读取、解码、绘制和交接、前帧写入；`loadMeanMs/loadMaxMs` 是界面从送入图像到 Ready。读取和写入会与其他步骤重叠，不能直接相加。

历史参考见 [旧八组对照](../../preview-player-20261214/screen-results.json)。视频待机、972×728 旧结果为 404 → 200 → 196 → 195 → 192，主要损失是供帧。若新结果仍如此，先在同清晰度和同取景状态对比播放器绘制线程 3、4、2；当前默认是 3，帮助文字 2 已过时。旧 486×364 结果当时未作该尺寸显示端坏点修正，不与新版等价。不可关闭取景流、改时间轴或用录制丢帧数替代回放结果。
