# 20261117q 已永久安装并完成正常重启验收

更新：2026-11-18。发布的是已经过两轮机内验证的同一个 q 二进制，SHA-256 `045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6`。

- 30fps 两轮分别22.781秒/681帧、30.306秒/907帧，完整原生帧号与实际MOV样本一致，全片无源缺口、弃帧、丢失或错误。直方图开启。
- 装机复核24/25/30fps分别106/118/170帧，全部对账及正常停止通过。实际回放、暂停、菜单与回到照片取景通过。
- 永久选择器是 `/system/etc/x2v/x2v_product_boot_20261117q.sh`，调用原17b恢复入口与q system stub后启动已测blackbox q supervisor。原17b恢复链保留。
- 原厂正常重启接口只请求一次，Boot ID已变化，q supervisor与17h GUI自动加载。此证据不等于物理断电重启验收。
- 正常重启后USB40按原厂Phocus确认路径清除；额外30fps短录141帧与实际MOV样本完全一致，全片无源缺口、弃帧或错误，初始化FF见证及完整双trace通过。

最终为q照片取景、source0、保留25fps/A档偏好、5分钟录制上限、gyro导出关闭/视频防抖开启/直方图开启；温度Low、无错误、系统只读、保活正常。本轮多段短录不构成无限时长或全部场景零丢帧保证。

证据：`local-verification/30fps-dynamic-rows-20261117q/device/`，部署与重启结果位于其 `permanent/` 子目录。原始失败实验与脚本误判记录保留。

最终部署验收：`local-verification/30fps-dynamic-rows-20261117q/device/permanent/final-accepted-after-normal-restart.json`。30fps合计四段1899帧（其中两段较长短测681/907帧、装机170帧、重启后141帧），均无观测到的中段丢帧。
