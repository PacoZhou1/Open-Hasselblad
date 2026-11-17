# 20261117q 更新备注

发布检查点日期：2026-11-18（Asia/Shanghai）。相机固件基线为 X2D II 1.3.16.2；扩展版本为 `20261117q`。

这版已永久安装到开发相机，并通过一次原厂 `reboot_system` 正常重启验证：Boot ID 改变，q 启动项、q supervisor 和 17h GUI loader 自动加载；重启后的 30fps 录制也已通过。

## 修复与优化

- 修复 30fps 初始化时未选模式值 `255` 被用于索引 28 项模式表的问题。自有 stream-info 回调在已核对的初始化调用点提供真实 HB cache 对应格式；有效模式仍交原厂函数处理。
- 将四等分预处理改为四个执行者动态领取 32 行任务，保留完整线程交接。较快的执行者可以继续处理剩余行，减轻等待慢分片造成的回调长尾。图像计算、NEON、编码及既有校正对象保持原版本。
- 较长短测的平均预处理从约 24.8ms 降至 21.2–21.4ms，P95 约 26.2–27.4ms；等待其他分片从约 10.5ms 降至约 1ms。
- 直方图保持开启，数据来自真实 RAW 融合采样；未以禁用直方图换取 30fps。
- 保存当前启动/AF/录制入口、17s GUI、24/25fps 直方图、运动数据导出开关等继承依赖。保活脚本新增实际续租健康记录，并限制重复错误刷屏。

## 实机验收

| 范围 | 实际记录 | 结果 |
| --- | --- | --- |
| 30fps 两段较长短片 | 22.781s / 681帧；30.306s / 907帧 | 完整源帧号、时刻、处理计数与 MOV 样本核验通过，0源缺口、0弃帧、0写入错误 |
| 装机后 24/25/30fps | 106 / 118 / 170帧 | 实际源密度约23.99954 / 24.99947 / 29.99929fps，正常启停，0缺口/弃帧/错误 |
| 正常重启后 30fps | 4.75s / 141帧 | q实际映射、初始化FF见证、完整逐帧记录、MOV141样本和直方图通过 |
| 界面 | 实际播放、暂停、进度推进、原厂菜单、返回照片取景 | 通过；保留现场结果，未以模拟器代替 |

30fps 四段合计 **1899帧**，在本轮记录中均未观测到视频丢帧。Host 对真实 RAW 和边界码字的固定/动态分区比较中，完整预处理像素、padding、直方图 packet 和统计逐值相同。

重启后一次统计样本因单调发布保护被丢弃：22份捕获/归约，21份发布、1份 stale；时间戳未回退，未产生视频丢帧。旧的“stale必须始终为零”测试要求已更正。

最终相机处于 q 照片待机，保留25fps/A档偏好，默认录制上限5分钟；直方图与视频防抖开启，陀螺仪导出关闭，保活正常，温度Low、无错误、系统只读。

## 交付与恢复

- 增量安装包：`x2v-20261117q-permanent.tar`，337920B，SHA-256 `bdf2c6074d91d4f791b8e7f85db0b54e6de41c3ab32ecc8ec676639b5e24fee2`。
- 已验收 q DSO：`045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6`。
- 启动链：q boot wrapper → 原17b偏好恢复 → q system stub → 已测blackbox q supervisor；保留17b恢复链。
- 仅在完整备份后退役未被q/17b引用的旧g30试验库以腾出空间；发布后实际可用172032B，系统已恢复只读。
- 安装、发布和两阶段回退步骤见 [README](README.md)，现场当前状态见 [CURRENT_STATUS](CURRENT_STATUS.md)。

## 验收边界与源码保存

这是多段短录与原厂正常重启验收；物理断电、长时间录制、所有曝光/温度/场景尚未完成完整回归。Gyroflow 的真实镜头/轴向/曝光相位标定与达芬奇原生 Camera Gyro 支持不属于本次完成项。

Git 保存已交付二进制、对应源码/补丁、必要继承依赖及轻量原始计数证据。构建收据中的 `installed:false` 等字段保留其生成时状态；最新装机事实以最终验收报告为准。原始RAW/MOV、原厂固件/IQ和旧对象缓存不随本检查点上传，重建约束见 [SOURCE_AND_PREREQUISITES](SOURCE_AND_PREREQUISITES.md)。

主要证据：

- [两轮30fps汇总](../../local-verification/30fps-dynamic-rows-20261117q/device/q-two-trial-summary.json)
- [装机三档录制](../../local-verification/30fps-dynamic-rows-20261117q/device/permanent/three-rate-recording-validation.json)
- [最终正常重启与冷启动录制验收](../../local-verification/30fps-dynamic-rows-20261117q/device/permanent/final-accepted-after-normal-restart.json)
