30fps 冷初始化源码候选，唯一构建入口为 `candidate-receipt.json`。最终 DSO SHA-256：`bc5df942ffc0b3aeb637c46fdeffdef70776a3d16aad8977c89597aac0efe5c9`，199264B。`08ba6902…` 是完整 pin 前的初版，不是本次最终冻结物。

这是明确的 **owned callback interception**：在原有私有 descriptor ops 表的 +0x180 安装自有 stream-info 边界处理，不改原厂机器码、不生成跳板、不使用影子context。仅当已提交的 owned context、table/count28 均匹配，current=FF、query低8位=FF、property低8位=5、incoming LR精确等于librcam bias+0x2ce300，且HB实例/callback精确匹配时，复制真实HB readout cache中的bitdepth并生成原函数同样的12B结果。合法current0..27原参数/原返回值转交native；其他invalid或非init FF调用返回-3且不写out。不会读取FF行地址，不改context、capacity、logicalcount或发硬件命令。

回退数据不是伪造已选模式：bits来自真实cache，可能为0。该例外仅供PDAF init_filter的已核调用点；per-frame pre_filter不在许可范围，避免零stride进入每帧处理。未ready或被拒绝返回-3可能使vendor上层断言退出，这是故障安全边界，不是所有生命周期行为等价。正常Init/Deinit串行仍继承原生合同，没有新增并发保活保证。

运行时仅memcmp固定固件的完整getter792B、outer144B（含尾BR）、HB cache callback16B、init callsite24B，共976B，并保留原整个ops表及已有pin检查。AF独立核最终DSO：回调入口VA0x32fc0保存LR，0x32fdc进行xpaclri，在没有中间BL破坏的路径上0x332f4直接比较incoming x30与bias+0x2ce300。outer尾BR保留原调用方LR；init caller为0x2ce300，pre_filter为0x2cf1ac。

新增最多4条 `X2V_STREAM_INFO` 见证，锁外格式化/write、保errno，合法模式热路径不打印。设备测试必须在同一owned PID观察到 `action=init_property5_admitted current39=255 bits_read=1`，才能证明进入了本例外；仅成功启动不足以证明它被触发。`FF_rejected` 不表示成功初始化。

验证限于host与正常编译：297检查涵盖256种bitdepth精确12B/canary、28个合法current原样转交及拒绝边界，ASAN+UBSAN exit0；没有执行vendor代码/SDK/硬件。只重编30fps的fps_guard_session.c，复用冻结17i30其余33个对象（包括融合直方图resident及5个helper）；保持30/1比例。最终110个UND名称/绑定/版本、exports、DT_NEEDED均与17i30相同，无新增导入、无__errno_location/__isoc，直方图ON设置未改。尚无设备初始化、短录、AE/AF或清理验收结论。

从工作区根目录复现native构建：`.venv/bin/python native-video/experimental/30fps-init-fix-20261117l/build.py`。它读取已保存的host结果和17i冻结配方，仅编译该own TU并正常链接；精确argv与复用对象SHA在receipt。固定pin生成器为同目录`generate_pins.py`，只读取匹配固件，不执行它。host源为`test_stream_info.c`，编译需使用receipt中原30快照的source-adapter及rx30tools/adapter两个include目录，Clang参数为`-std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer`；结果保存到matching local-verification目录。没有永久安装或设备操作脚本；设备执行与回退由root/QA单独控制。
