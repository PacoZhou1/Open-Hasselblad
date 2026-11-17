30fps 空 input slot 条件等待候选，唯一入口 `candidate-receipt.json`。DSO SHA-256：`8cbb7a55b865ae8f194ffd504f3cdaa7130d401f5a02228c49cd522416f710ce`，199952B。基于最终l（bc5df942…）与17i30融合直方图，只重编resident，33个其他对象原样复用；没有改codec prep、pool大小、HAL错误码或busy释放规则。

第一次原扫描存在空槽时路径保持原样。仅无空input时，在仍持有fused_mu的RAW回调内，使用现有enc.cv和enc.mu等待；条件等待会原子释放enc.mu，让frame_empty释放busy，醒来后锁内重扫并预留。绝对CLOCK_REALTIME截止时刻只计算一次、加2ms；spurious wake不会重置它，ETIMEDOUT后也最后重扫；其他wait错误不循环。无槽则仍走原stage2/EAGAIN/drop。没有RAW指针外逃、提前释放busy、调用硬件或空跑harvest。

video.json新增4个按clip reset的字段：`slot_wait_count`（进入慢路径次数）、`slot_wait_recovered`（等待后成功预留）、`slot_wait_timeout`（等待后仍未获槽，包含clock/timedwait错误）、`slot_wait_max_us`（慢路径MONOTONIC墙钟最大值；任何取时失败不更新max）。结束排空后应有count=recovered+timeout。合法fastpath不增加这些计数，也不输出逐帧日志。PRR JSON保守格式长度1546B，加NUL为1547B，所以只把此缓冲由1536增至2048。

3类真实pthread host测试（ASAN+UBSAN）exit0：请求0.5ms释放后661us获得槽；不释放时2529us返回；6次spurious wait仍使用相同deadline，2184us返回。所有权/canary通过。该墙钟结果也说明调度及REALTIME调整可超2ms，不能承诺硬实时或stop硬上限。stop仍沿原先清recording后等待in_flight的排空路径；本候选不新增生命周期保证。

最终ABI与l相同：110个UND名称/绑定/版本、exports、DT_NEEDED均未变，没有重复全固件依赖闭包审计。测试不执行vendor代码、SDK或硬件；尚无相机性能验收。设备若count>0、recovered>0、drop0，才能证明本次实际使用并恢复了等待路径；count0的成功不证明新分支发挥作用。timeout>0仍应保留连续性失败，不因MOV保存成功而忽略。

复现：工作区根目录执行 `.venv/bin/python native-video/experimental/30fps-slot-wait-20261117m/build.py`，仅运行上述3类host测试并重编/链接30fps resident；精确命令和复用对象SHA在receipt。原g/h/i/l、永久包未改，本目录不含设备操作或安装脚本。
