# X2V 实机协调

先看[机身当前交接](TODO.md)和[维护文档](README.md)，再对照本次开机的实际版本。Git 中的 [BASELINE](BASELINE.json) 指向机主已验收的稳定归档，不能推断实机版本。

- 历史测试说明不代表当前有人操作。先检查本机 `local-verification/camera-testing.lock/owner.json` 的 owner、active_camera_test 和状态；有任务在运行时先协调，不并发操作同一台设备。
- 进入测试前核对实际启动版本、相机空闲和存储归属。通过同一串行锁协调 USB 操作与后台保活。保活不是测试权限，也不代表相机可用。
- 结束时记录设备实际状态、失败或回退情况，释放独占。日志、原片、运行锁不入 Git；只归档精简验收结果。
