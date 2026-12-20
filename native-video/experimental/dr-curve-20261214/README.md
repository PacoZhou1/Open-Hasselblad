# 13b 的回放高光和 MODE21 入码动态范围

这是离线验证目录。**回放候选可以临时 A/B；不要把研究用 SUB gamma 或取样器打进日用包。** 所有输出在 `local-verification/dr-curve-20261214`（下称 OUT），以下命令从仓库根目录执行，依赖本机已有的归档、.venv 和构建环境。此目录没有安装、联网、录制或改写现有分支的命令。

## 1. 先看同帧

[全图对照和合成彩灯](../../../local-verification/dr-curve-20261214/highlights.png) · [局部](../../../local-verification/dr-curve-20261214/playback.png) · [C 回放数据](../../../local-verification/dr-curve-20261214/playback.json) · [坏点重绘](../../../local-verification/dr-curve-20261214/repair.json)

```sh
.venv/bin/python -B native-video/experimental/dr-curve-20261214/candidate.py --player
.venv/bin/python -B native-video/experimental/dr-curve-20261214/verify_player.py
.venv/bin/python -B native-video/experimental/dr-curve-20261214/verify_repair.py
.venv/bin/python -B native-video/experimental/dr-curve-20261214/test_controls.py
.venv/bin/python -B native-video/experimental/dr-curve-20261214/evidence.py
```

- 只替换测试进程选择的回放二进制 `OUT/player/x2v_prr_play`，本次生成 SHA-256 `f5d85c6bea6078256c1ed9140807de9022c06912ef71eda0d174227d71b5bca1`。回退时重新选择 13b 的 `/system/bin/x2v_prr_play_20261212b`，SHA-256 `a9a068a00e3bd71024cc606e576a52e0c23aa35880c7c76ac43392893b0cabc9`。13b 的真实对应源是 `local-verification/quality-20261212/play-_ri10aka/player`，不是早先 `build-xqkdmteu/player`；后者的播放时钟、暂停逻辑有差异。不要沿用旧的 fcc57f77 试算版。
- [candidate.py](candidate.py) 核对 13b 清单、7 个 C 源和构建依赖，在独立目录仅调整 `prr_view.c` 与 `display_dpc.h` 重绘单元，二者共用 [display_shoulder.h](display_shoulder.h)。保留 `X2V_LOCAL_DPC`、`X2V_GALLERY_METADATA`，比较动态库依赖与导入导出；H.264、实时取景、录制、RAW、测光和红灯均不经过这个播放器。后续版本如果更改了坏点代码，应将相同曲线接在新版本单元重绘的 LUT 之前，不能拿整个旧头覆盖新头。
- 对已解码的 4×4 块应用原有白平衡、颜色矩阵和片内增益。取线性 RGB 最大值 x，x ≤ 0.625 分支不变；否则 d=x−0.625，T=0.625 + d/(1+d/0.375)。三个通道乘相同 T/x，避免各自硬剪。只有多个 CFA 相位接近上限、其余相位及显示通道仍亮时，才逐渐减轻失真颜色：四相位均值排序后，前三个分别经过 12288–31744、29696–49152、55296–64512 的平滑权重，另要求原显示最暗通道由 0.25→0.625，合计至多 31/32。只有最弱相位也在 64512–65408 时才走到完全去色。两条绿相位独立。参数是显示决策，不是测光或传感器饱和判据；没有跨帧记忆。极亮的浅色物体仍需实拍复核，不能将这种去色宣传成高光重建。
- 旧本机 MOV 经归档 FFmpeg 取首帧 Bayer，再过真实的两套 C 回放渲染，全部输入逐字节不变。下表“有余量却纯白”指整个 4×4 里所有源码低于 256 + 65279×98%，但原 RGB8 三通道都到 255。面积分母是整幅回放图，**不是原始入码或实机屏摄**。

| 样本 | 旧→新有余量却纯白 | 原先这片白色在新回放的亮度 P5–P95 |
|---|---:|---:|
| 12 月 13 日 07:47:36 实拍 | 7.07% → 0% | 222–244 |
| A 档 ISO400 +2 EV | 9.62% → 0% | 227–235 |
| M 档 ISO6400 | 0.86% → 0% | 226–240 |

M6400 另有 61.34% 的像素四相位都近顶，显示中位数由 255/214/255 变为白。部分相位到顶的 31.04% 区域，RGB 最大最小差 P50/P95：13b 为 12/37，仅保比例会恶化到 139/167，最终为 3/11。单色灯反例（合成、白平衡 1、增益 2）红 246/30/21、蓝 30/51/246、黄 246/246/24，单独一个绿相位低也不强制漂白。144 组排列/缩率/尾部/行段交叉测试，含 NEON 与标量结果对照。

`prr_play.c` 的本地修复仍受文件名 `X2V_PRR_` 和 24/25/30 fps 限制，不对 50 盲目复用。回放修复与“先修点再重绘全图”的 RGB 逐分量一致，包括 24/25/30 旧关闭坏点样本各 71/65/67 处和 1452 次模拟修复；这个数量不能代表现有机身还剩多少坏点。Mac 单线程渲染中位耗时增量约 0–0.9 ms，未含取盘、硬解、输出和排队。实机在同一条片、同一位置比较 `frame_ms[3]`、`playback_skipped`、`display_repairs`、`elapsed_ms` 与暂停继续，复核暗部、灯光、阳光渐变和全片帧率后再定版。

播放器现在还按命令长度接收 Qt 的本地请求。367 种命令拆分中，旧实现有 58 种缺字或空指令，新版没有。主机内存重放，不是机身丢失率。超过 100 ms 未收全则返回失败，避免阻塞播放循环。

## 2. 实时监看和 RAW 是另两条路

```sh
.venv/bin/python -B native-video/experimental/dr-curve-20261214/verify_live.py
```

[离线对照](../../../local-verification/dr-curve-20261214/live.json)。13b 真实预览用 `hb722_reference_20261110c.bin`（SHA 前缀 c3332f46），与拍照无关；`resident.c` 内 `colour_fix` 处理的 NV12 还会流到 `vrec_colour`，不能在这里无条件修已剪死的颜色。独立正 EV 的 `global.sub_gamma_normal` 试算仅改 17772 字节，0 EV 和中灰、低光表项不动。以播放器 RGB 模拟查表，不是 ISP 同帧实拍。24 组归档中 23 组模拟 EV=0（全部 10 组 M 档都这样），仅 A400 +2 EV 有改善；且合成 RGB 最大色相偏转 22.58°。**不部署** `sub-gamma-only`。应先拿到 ISP 映射前同帧线性 RGB 或能保持 RGB 比例的亮度控制点，再推进实时曲线。

另一组 25p A400 和 +2 的前后两个 RAW 采样窗（每个 44408 色点）都无超白点计数，前窗 G 最大 19760 与 19696，但 MOV 增益约 1.189 和 4.926。它们不是与片内逐帧对齐的数据，只能说明显示和编码前曝光不宜混同。不能用播放器去改变 RAW 或推算相机 DR。

## 3. MODE21 真正能从旧原始数据得到什么

```sh
.venv/bin/python -B native-video/experimental/dr-curve-20261214/archive.py
.venv/bin/python -B native-video/experimental/dr-curve-20261214/test_sweep.py
.venv/bin/python -B native-video/experimental/dr-curve-20261214/probe.py
```

[暗场结果和各帧 XMD1 读数](../../../local-verification/dr-curve-20261214/archive.json) · [临时取样器编译回执](../../../local-verification/dr-curve-20261214/record-probe/receipt.json)。旧 C17 / 24p 的 ISO100，从 `native-video/outputs/source-isolated-013949` 取两组暗场各第 15、31 帧，从 `011701` 取同设置亮场各第 31 帧。六份未经成片预处理的源 DNG，逐帧核对 SHA-256、native_id、XMD1 的录像快门 9843.134 或 4921.567 µs、录像 ISO 100、模拟和数字增益原码 2000、1000。原始域左移 4 位的 16 位字，以下以 U16 为单位：

- 输出窗口 `x=16:3904, y=32:2944`，按实际源 `y%6, x%2` 分 12 组。暗位均值 4056.47–4056.77；在 y=40:2940、x=2:14 与 3906:3918 取光学黑，按 13b 的中位码 ±32 个源步长重算为 4056.50–4056.63，全窗口暗均值与同帧光学黑差 ≤0.137。
- 两帧差分标准差除以 √2，时域噪声 11.915–11.967，约 0.745–0.748 源码步长，包含量化误差，**不是电子数**。亮场扣黑后，把快门减半的响应比 0.49882–0.49975。说明该窄区间近似线性，不能外推到头尾。
- 以播放器上游预处理的 **软件白点** 64681 作分子，`log2((64681−暗均值)/时域暗噪声)` 仅是名义比值 12.307–12.313 档。即便软件白点推到理论最高 65520，最多约 0.020 档码值余量。实拍亮场最大 24784，根本没碰到饱和；缺稳定低照度 SNR 边界及平台。不能把 12 位、12.31 档或画面恢复的颜色当成实测 DR。

## 4. 可选的临时录像采样

`probe.py` 只在 OUT/record-probe 生成 13b 的 24/25/30 临时副本和 ARM64 编译对象，不链接或装机；24/25 对应 `quality-20261212/build-k1ct4y_r`，30 对应 `slot-w3fkwg1s`，均核对 13b 清单中质量库 SHA。每个关闭开关的目标文件都与同源重编译原版逐字节相同。后续质量分支若引入不同的 OB 函数，应在该选择完成后插观察点，不能用这份快照覆盖新版质量代码。旧 `rx-prr-rawpair-20261017/rawpair_diag.h` 在回调里写两张大帧，不能照搬。标准测试短片 1–2 秒，参数先稳定，单段只取中央 192×192（源 x=1864, y=1392）8 帧，跳过最早 8 帧。不能用于负载/丢帧验收。先用已有 ISO100 归档做复现，第一次真机可先只跑一档暗场。

- `on_raw()` 收到的是借用的描述符，形状、像素格式、stride、平面检查通过后，`prepare_native()` 在 `fused_mu` 内映射并成功做 CPU 同步。钩子位于已有 `x2v_fused_black()` 计算之后、`preprocess()` 和 `oem_dpc_encode()` 之前；同一只读 `src`，只复制 73728 字节及 XMD 数字快照。读有效平面 7936×2946 字节，不读尾部填充。不持有原图或元数据指针、不修改 RAW、不在回调内开文件或等锁。
- 另一种待机采样入口是 `map_copy` 的 COPY_VIEW、未录制、mem_sync 成功后和 unmap 前，以 `dr_offer` 提交相同形状的原始帧。实时 ISP 待机每 12 帧才进一次；当前生成的补丁**只接了录像入口**，不能两个同时开。录制时不会依赖 COPY_VIEW。
- **临时专用构建的前提**：确认机身匹配读帧 ABI、回调借用期间 XMD 容器禁写且可读、原 `rx25_async_writer/build/target-token/receipt.json` 对应 `libdcam_base.so` 长度 2041584，SHA-256 `8486fa7ce0b400992358ad92c445ad026a3784703accf2bae8a490ed10b2ff52`。未核实则不启用。原有 `metadata_binding.c` 还会在控制线程核实入口。只在临时进程链接 `metadata_binding.o + metadata_sample.o` 与 `enabled.o`，按已有受控构建核验动态依赖；编译宏 `X2V_BENCH_DR=1` 与临时进程环境 `X2V_BENCH_DR=pinned-xmd1-readonly-v1` 两条件必须同时成立。无永久开关。
- 保留实测光学黑与 pre.white 64681。XMD：视频快门 0x3ea（秒）、ISO 0x3ee、模拟 0x41d、传感器数字 0x41f；旧 6 帧均有。DNG 黑 0x4c3、位深状态 0x50c 可选，6 帧都没有，模式与复位状态也为空；白点不在该 13 项读取表内。不能用 0x423 拍照 ISP 增益充当视频值。帧号、时间戳吻合不证明 EXPM 无历史回退，仍需稳定参数；`prr-metadata-20261116c/ae_cache_interpose.c` 的旧 AE 缓存仅 ISO 与快门，另有 ISP、gamma、模拟 EV，仅辅助交叉核对。
- 录制结束后，到 `S.recording=0`、回调退出、MOV 收尾，控制线程才将八组数据与 352 字节读数写到 `LIVE_DIR/dr-<pid>-<clip>.xdr`，总计 590432 字节，独占创建。帧号/时间间隔不符、元数据有活动写入、ISO/增益变化、丢帧、未满 16 帧、录制报错都不会作为有效样本。原片不依赖诊断结果。主机 ASan/UBSan 测了 10 种拒收和一个完整读回；并非真机验证。重复测试间及时取走并清理测试数据，避免挤满 tmpfs。

## 5. 单段验收和动态范围测量

```sh
.venv/bin/python -B native-video/experimental/dr-curve-20261214/inspect_recording.py <单段.xdr>
.venv/bin/python -B native-video/experimental/dr-curve-20261214/batch_manifest.py <试验目录/spec.json> c17-iso100
.venv/bin/python -B native-video/experimental/dr-curve-20261214/sweep.py local-verification/dr-curve-20261214/c17-iso100/sweep-input.json
```

单段结果 `OUT/xdr-<digest>.json`，正式扫描 `OUT/sweep.json`。一组只能取同一连续会话、同一机位和方向、镜头/光圈/增益固定。M 档，固定 ISO、WB、MF，均匀无闪烁的漫射中性光；避免屏幕、PWM 和纹理。先后各盖镜头取暗场 8 帧。中间用光圈不变的快门序列从暗到亮，快门跨度不够则配已标定中性减光或阶梯靶，不用未标定滤镜。记录实际光圈和温度，有温度读数时总漂移应 ≤2℃。每级保持稳定至少 8 帧，必要时补测。示意的 JSON 省略中间级：

```json
{
  "schema": "x2v-dr-batch-v1", "stage": "source_le16_lshift4",
  "mode": 17, "fps": 24, "stable_light_confirmed": true, "unprocessed": true,
  "levels": [
    {"kind":"dark","batch":"start.xdr","sha256":"...","f_number":4,"temperature_c":22},
    {"kind":"flat","batch":"low.xdr","sha256":"...","f_number":4,"temperature_c":22,"attenuation_ev":6,"calibrated_neutral":true},
    {"kind":"dark","batch":"end.xdr","sha256":"...","f_number":4,"temperature_c":22}
  ]
}
```

每级一段，理论最低约 11 段/88 个有效帧（2 暗＋3 暗端＋3 中段＋3 亮端，只有恰好跨到阈值时才够）。暗端扣暗均值后，平均信号／同点时域噪声要跨过 1 和 2，另计含固定空间差异的 SNR 2。中段至少 3 个有效级、覆盖 2 倍曝光，扣黑信号大于 1800 和 25 倍暗噪声且小于 26000，按真实有效曝光的响应率偏差 ≤3%。亮端至少 3 级，最后两级曝光相差至少 10% 但信号差 ≤1%，末级低于线性预期至少 6%，才算实测平台。取首个低于预期 5% 的曝光和前一线性曝光夹住上界；建议两端都用 1/3 EV 加密。触顶单色块允许全部 65520 的确定性平台，但不把零方差报作无限信噪比。失败或缺级时输出原因和空值，不外推。

按 12 个物理相位分别报告上下界，不以一组最佳值包装整机。ISO100、1600、6400 分别量；C17 的 24/25、D18 的 30 独立成组。G20/50 的格式在分析器里预留，**未给它构建钩子，也没有证明读出、CFA、时序或逐帧无损可用**。
