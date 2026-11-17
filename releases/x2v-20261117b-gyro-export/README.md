# X2V 20261117b

依赖 20261117a 的增量包。增加“实验性功能 → 导出陀螺仪数据”，默认关闭，与“视频防抖”相互独立。

关闭后，新录制只保留原来的视频及回放元数据，不生成 GCSV 和运动记录。开启后保存同名 MOV/GCSV，以及 `.x2v-meta` 中的原始运动观测。历史文件不会删除。录制期间不能修改该选项。

已永久安装；实际GUI开关 off→on→off 三段短录和原厂正常重启验证通过。开关保持关闭，保活已恢复。证据见 `local-verification/gyro-export-20261117b/CURRENT.md`。实际安装状态以 `receipt.json` 为准。

Gyroflow 的真实镜头 profile、轴向、比例和曝光时序标定仍在待办中；本包不宣称已实现可靠的自动后期增稳或 Resolve 原生 Camera Gyro。
