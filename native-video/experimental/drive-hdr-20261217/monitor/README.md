# 24p 待机监看 · V3 / T8

T8 严格固定 24p 每二帧一次，独立试验，D2 与 A5 均未开启。只在兼容的屏幕余量与上一张确认过的色表仍有效时短暂跨表；换表期间 486×364 小图直接从内存文件读取，不排在异步色表加载队列后面。真实机身上需测界面耗时，不允许阻塞按键或擅自重开高亮。色表超时、余量变化和异常退出另验。

- [构建检查](../../../../local-verification/drive-hdr-20261217/monitor/audit-v3.json)、[传感器与 55 项异常条件](../../../../local-verification/drive-hdr-20261217/monitor/captures-v3/report.json)、[交接](../../../../local-verification/drive-hdr-20261217/monitor/interrupted-v3.json)。D1 单帧释放只归还已明确拒绝的迟到编号，保留上一帧和累积水位；截断、错会话、重复、未来编号均不得越权。续约在读文件时到达的情况再次核对时钟，原 1 秒有效期不变。
- [同步节奏](../../../../local-verification/drive-hdr-20261217/monitor/cadence-t8.json)和[离屏提交](../../../../local-verification/drive-hdr-20261217/20261217t8/present.json)：先解码同一份 104 帧，取 52 组后按 12 Hz 发送，52/52 提交，最长间隔 92.72 ms。此前边解码边等下一帧会挡住主机 Qt，出现过 50/52 甚至停流；分离计时后结果不代表设备负载。故意延迟约 680 ms，亮度余量变化禁止借表、超时后[只退出一次](../../../../local-verification/drive-hdr-20261217/20261217t8/retained.json)。
- 旧的 T5、T6、T7 都不是装机包。以下 V2 作为历史。

## 24p 待机监看 · V2 离线结果

**独立临测件，未上机。** 候选只在已有视频服务内运行，沿用原 ISP、VOT、校正和编码器。50p 无试验库。公共路径见 [源码变换](attach.py)、[取样与生命周期](device.inc)、[颜色取样](raster.inc)、[文件协议](wire.inc)。[构建和依赖审计](../../../../local-verification/drive-hdr-20261217/monitor/audit-v2.json)核了 C7 和 D2 原 tar：24/25/30p 同档接收库逐字节一致。用归档命令复编后 resident.o 逐字节一致；完整 ELF 仅有 LLD 记录的输出路径及该路径的 SysV 哈希不同，二者字段均按实值验证。没有修改二进制。四个试验件保留原导出和依赖库，新增 access / lrintf / powf 能在提取固件 libc / libm 中找到。

| V2 构建 | 24p | 25p | 30p |
|---|---|---|---|
| 共用既有 COPY_VIEW 映射，每 12 帧一次 | [2 Hz](../../../../local-verification/drive-hdr-20261217/monitor/v2/shared/24/build.json) | [2.08 Hz](../../../../local-verification/drive-hdr-20261217/monitor/v2/shared/25/build.json) | [2.5 Hz](../../../../local-verification/drive-hdr-20261217/monitor/v2/shared/30/build.json) |
| 隔帧取样，单独测试 | [上限 12 Hz](../../../../local-verification/drive-hdr-20261217/monitor/v2/fast/24/build.json) | 无 | 无 |

只组装 V2 子目录。V1 保留作为早退和撤权前对照。现阶段界面仅开放 24p 临测。低频不能当作连续取景。12 Hz 假定每次都能获准；每秒多做最多 10 次 HAL map、sync、unmap，不能复用尚未映射的缓冲区。新增映射不走缩略图或直方图。未获授权时不采样；开录命令先停供，离开时撤销，停止录制也必须换新租约。超 12.5 ms 停用当前租约，只在小块之间取消，不能抢占正在执行的 HAL 调用，不能保证机身时延上界。主机测试未证明新增负载对原厂取景、AF、温度和首次录像无影响。

## 信号与所有权

- 原始输入沿用 D2 的 disp_null MODE21 形状检查、帧号、源时间戳与只读映射，3968×2946 U16 中只对有效 3888×2912 取样。每张重算光学黑，使用各档原先链接的 prr_pre_rows 和已有坏点表，按 64 行分块、上下各留 4 行，使用绝对相位；监看单独不做录像的高感空间降噪。每个 8×8 区域完整采样四相，不拿旧缩略图、8 位彩色预览、边际直方图或不同帧生成增益。处理全部在缓冲区归还前完成，不留原厂指针，成功 unmap 后才能发布私有槽。
- 原生 WB 取 x2v_capture_camera_meta，矩阵取 D2 的 PRR 标定，增益取 x2v_preview_exposure_read 和现有预览缓存。两端读数不一致、预览采样超过 150 ms、原生缓存过期、非法矩阵均拒绝。原厂 AE 缓存本身允许约 300 ms，**只证明双图共用同一帧及同组原生状态，不证明物理曝光和原生参数逐帧同步**。实片测试直接读每个 PRRF 包内的 12 个浮点数；已归一的录像不再扣光学黑和修行。
- [复用 livewatch 的推导](derive.py)沿用双采样槽、最新有效帧、100 ms 时限和 CFA 守护，改用 [rolloff](../rolloff/x2v_rolloff.h) 生成线性 P3-D65 的 γ2.2 底图和独立 0–4 EV 增益。归一化增益为标量，三个 RGB 通道相同。HDR 显示还需独立验证图层、LUT、真实面板亮度和退出。
 
## 协议

接收器只在 /tmp/x2v-live/monitor/ 建文件，无常驻开关。由界面用新租约开启，作用域为当前源 PID；每次 lease 取当前毫秒并严格递增。请求和 ACK 都是单行十进制，保留换行。

- request：`L1 pid lease wallMs`，每 300 ms 更新，超过 1,000 ms 或写 0 失效。供图前后复查本次请求、服务归属和 /tmp/x2v-product/state.json。只接受视频待机、目标档位、原生服务就绪、温度 low/moderate、无切换/关机/按键丢失/USB 占用。禁止复用已撤销的租约。
- serial：`L1 pid lease serial slot nativeID sourceUs captureWallMs`，两个 P6 文件都提交后才原子换名。slot=0..2，各配 baseN.ppm 和 gainN.ppm，486×364。serial 在同一进程内递增，旧 PID、旧 lease、旧序号和超时不得展示。
- ack：`L1 pid lease retiredThrough` 表示所有不大于该序号的双图已释放。三槽均占用则跳过。新 lease 只能在 GUI 退尽旧资源后开始。stats 为可选的本机运行计数，不等于面板刷新。主机测得固定工作区约 4.64 MiB，三槽文件共约 3.04 MiB，另有临时文件和图形资源。

## 证据与复查

- [V2 实片和 49 项拒绝／恢复、18 项 HAL 模拟](../../../../local-verification/drive-hdr-20261217/monitor/captures-v2/report.json)：两个历史同帧 RAW 对照各 707,616 个四相值一致；第一组只修相位行奇列，第二组采用旧整行算法，不是 30p 实拍证据。归档 RAW 对照不含可核实的完整曝光增益，因此只用于处理前后数值核验。传感器缓冲区与控制状态均模拟，执行的 map_copy 从试验版 resident.c 提取；已映射的缓冲区恰好归还一次，归还失败不发布。取样后升温会拒绝原租约继续供图。
- 同一回执还逐帧验证 104 帧真实 24p 录像及已核每包哈希的 90 帧 30p 逆光片，194/194 生成双图。每段各首、中、末三帧逐像素对独立参考公式，最大误差 1 个 8 位码值。24p 录像是历史 classonly-24fps.mov，首帧增益为 1，未产生非零增益码；不把它当 HDR 实证。Mac 上从已解码 Bayer 到双图落盘及序号更新，24p 中位 3.06 ms、P95 3.39 ms；30p 中位 3.90 ms、P95 4.59 ms。另测含 5,091 个原厂坏点候选的未归一 RAW 采样中位 1.74/1.81 ms，不能直接和先前数字相加，也不包含 HAL/物理面板。
- [三档同帧高亮样例](../../../../local-verification/drive-hdr-20261217/monitor/wire-v2/result.json)：f24/25/30_ev2-first.mov 各一包与原始 .head 逐字节相等，在同一主机协议夹具回放。三份增益图非零像素数 58,635 / 53,124 / 52,819。Qt 连续两轮占满三槽，倒序释放后 ACK 3/6。未使用有缺尾的 prefix.mov 做连续验收。
- [T5 实包 QML 接入](../../../../local-verification/drive-hdr-20261217/monitor/cadence-t5.json)：读取 T5 包内 LivePairs.qml，核对 tar 和 24p V2 fast 库；主机运行同源 C 核并按 12 Hz 发送 104 帧实片的隔帧结果。模拟 PID / 时钟 / 源序号，实际文件、Qt 轮询、QImage 读取、反向回执。4.25 秒收 52/52，确认 52，跳过 0，迟到 0，停供一次 monitor-stalled、请求清零。交给 QML 的中位延迟 32.5 ms，P95 46.45 ms。没有运行机端 ARM 库；下一步需核对原机负载、HAL 可读性、对焦连续性、可见亮度与退出、真正开录抢占及热态长录。

在仓库根目录运行 `.venv/bin/python -B native-video/experimental/drive-hdr-20261217/monitor/audit.py` 可只读复查。相同目录下 `probe.py <新目录名>`、`qt_wire.py <新目录名>` 和 `cadence.py <新文件名.json> <T5包.tar>` 各自生成新回执。只在空构建目录依次运行 `build.py 0 24 25 30`、`build.py 12 24 25 30`、`build.py 2 24`，已有候选的 build.json 禁止覆盖。
