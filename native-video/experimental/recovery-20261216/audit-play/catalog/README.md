# A9 / B1 混合视频目录快速索引（可选）

**只建议对已确认走慢扫描的混合目录做一次独立机身对照。** 纯平铺目录原方案更快。本地未安装、没有设备命令，未修改录像、保存、媒体或已发版本。

原版 [flat.awk](../../../transition-20261214/catalog/flat.awk) 对根目录的每项都要求标准时间戳 MOV 和当前版完整旁车。一个旧目录、无关文件、缺旁车或旧字段就会让整批回到逐条 shell 检查，且旧索引可反复读以前缓存的条目。已有相册打开时读取的是上次完整目录；后台扫描完成时间不等于点按到首屏时间。

新实现分两部分，必须同时应用。原包版本路径替换完成、更新发布件哈希之前：

```python
sys.path.insert(0, str(HERE / "audit-play/catalog"))
import mixed_catalog
files[supervisor] = mixed_catalog.supervisor(files[supervisor].decode()).encode()
k = D + "/flat.awk"
files[k] = mixed_catalog.index(files[k].decode()).encode()
```

- [mixed.inc](mixed.inc) 批量列出根目录和隐藏旁车目录，只检查匹配的旧片目录中的媒体与缩略图。媒体只读，不执行文件名内容，也不遍历 DNG 帧。允许的片名是 X2V_PRR、X2V_H264、X2V_DNG 前缀及字母、数字、下划线、短横线。非正式片段、缺媒体、缺旁车、无关文件和链接不入册。
- [mixed.awk](mixed.awk) 一次读取并合并平铺 MOV、旧目录 MOV、H.264 和 CinemaDNG 代理。相同 ID 优先合法平铺片，按时间戳和 ID 倒序，保留时长及大文件大小原始数字。只接受已知生成器的单行字段；错误码非零、零长或零大小不展示。旁车结构或数值损坏、读取错误、超时、单份清单超过 65,536 行均保留上次完整目录、按既有流程重试。损坏的已匹配旁车可使后续重建一直延期，应留意返回码 75，不把延期当作已修复。
- [mixed_catalog.py](mixed_catalog.py) 保留原版录制和 `catalog_add` 代码。后台只写独立候选，在同一主管理线程收回结果，挂载身份和目录状态仍有效时才原子发布。第一遍非空变空返回 76；重复确认须同挂载。新片抢先发布时，旧候选作废并按原流程再扫。录制中或另有作业，取消此次发布。保留旧目录不能保证已离线媒体仍可播放。

## 本机对照

从项目根运行 `.venv/bin/python -B native-video/experimental/recovery-20261216/audit-play/catalog/check_catalog.py`。使用本机 mksh R59、系统 awk、临时文件和模拟挂载表，从 A9/B1 的 tar 校验发布件 SHA 后仅提取目录函数。旧版和候选的索引逐字节相同；两版各核对 9 份真实侧车，包括旧 H.264、旧 RAW 和 50p。两版均通过同名去重、同秒跨格式、缺文件、畸形/错误数据、链接、超时和重命名失败、挂载切换、两次空盘确认、扫描与保存交错和录制中止发布检查。

[最终原始计时与版本摘要](../../../../../local-verification/recovery-20261216/audit-play/catalog/timings.json)。B1 目录函数、ABBA 两次均值，单位毫秒。建模只重建文件名、缩略图占位与元数据，未复制视频，未模拟机身文件系统、处理器或并发负载。

| 构成 | 首次：原版 → 候选 | 重复：原版 → 候选 |
|---|---:|---:|
| [纯平铺 233](../../../../../local-verification/remaining-20261214/transition/catalog/final.json) | 116 → 215 | 160 → 205 |
| [历史 132](../../../../../local-verification/prr-flat-storage-20261017/live-catalog.json)（130 旧 MOV、1 H.264、1 平铺）| 2,259 → 804 | 1,107 → 887 |
| 两组混合 365 | 6,556 → 1,086 | 2,832 → 1,049 |

首次 mksh 模型曾复现 8.80 / 11.78 秒的原路径；更改挂载检查后按相同输入重新配对，上表只用最终轮。两次平均不能外推机身时长。上机时使用同一目录、同一状态核对新旧片集合、排序、缩略图与实拍后首条，分开观察 `catalog_done`、`catalog_mixed ok`、实际相册首屏和完整列表；若仅有平铺且原快路径命中，不建议替换。
