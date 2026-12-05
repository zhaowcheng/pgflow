# SW64 Nix 支持调研：LoongArch 路线与可复用证据

调研日期：2026-11-20。

本文是源码和公开文档调研，不是运行验证报告。未编译 SW64 QEMU，未执行 SW64 Nix bootstrap，未在申威真机测试。方案见 [spec.md](./spec.md)。

## 1. 结论修订

1. pgflow 当前的 LoongArch 支持不是本仓库独立完成的平台移植，而是复用上游基础设施、Nix4Loong 下游包集和二进制缓存，最后叠加本地两个包的测试规避。
2. LoongArch bootstrap 有明确的 **x86_64 交叉构建种子 → 发布固定哈希种子 → 目标端分阶段重建 stdenv** 的源码证据。不能简单归纳为“先在龙芯上安装 Nix，再原生编译全部软件”。
3. 交叉构建种子成功不证明其可执行。上游 release-cross 特意排除需要执行目标 BusyBox 的 unpack 和 test 作业。
4. SW64 也应优先争取这条路线：交叉工具链用于制造种子，QEMU 用户态用于目标程序执行和后续原生构建；两者可以配合，不是互斥选项。
5. SW64 与 LoongArch 最大差异是上游成熟度：SW64 QEMU、GCC/binutils/glibc 依赖下游补丁，且没有查到可直接复用的完整 nixpkgs 平台及 bootstrap seed。
6. 有条件可实现；首要工程目标应是确定一个 CPU/ABI 基线并验证最小闭环，而不是承诺整个现有 postgres devShell 同时可用。

## 2. 核查范围和可信度

- 已核查：pgflow 实际配置、固定 LoongArch nixpkgs revision、相关上游文件和 bootstrap 提交、Nix4Loong 官网源码和 Hydra jobs、openEuler SW64 QEMU 补丁、deepin SW64 工具链补丁。
- 已证实的事实：文件存在、代码逻辑、固定种子来源、下游分支机制、已声明的架构基线。
- 工程推断：这些材料可作为 SW64 移植起点；是否匹配客户机器需要验证。
- 未证实：SW64 模拟器可完成当前工具链构建、完整 PostgreSQL 回归通过、性能可接受、可直接混合不同发行版工具链、任何完成工期。
- Nix4Loong 网站直接访问遇到反爬页面，改为读取其公开网站源码；没有绕过访问控制。
- 未检查或引用用户凭据、缓存私钥。

## 3. LoongArch 的五层支持

### 3.1 平台描述和 ABI 基线

固定 revision `7b133b90e007e17a02c8f96f366e6f15049259b4` 中：

- `lib/systems/examples.nix` 提供 `loongarch64-linux`，GNU triple 为 `loongarch64-unknown-linux-gnu`。
- `lib/systems/platforms.nix` 的 `loongarch64-multiplatform` 设置 `gcc.arch = "la64v1.0"`、`strict-align = false`、`cmodel = "medium"`。
- `lib/systems/default.nix` 把内核架构名映射为 `loongarch`，Go 架构名映射为 `loong64`。
- `pkgs/build-support/bintools-wrapper/default.nix` 明确匹配 `ld-linux-loongarch*.so.1`。
- 25.11 release notes 说明原生编译的初始支持完成，默认基线覆盖 3X5000 及更新的桌面/服务器处理器，不覆盖缺少 LSX 的 2K0300；另有 embedded cross 示例。

这表明“支持一个 system 字符串”背后还需要对齐编译目标、内核头文件目录、运行时名称、动态加载器、CPU 最低要求。SW64 不能只做一个 `sw64` 字符串替换。

Nix4Loong 官方安装说明还要求新世界 LoongArch。其 NixOS 安装额外需要兼容的 UEFI/内核；这些 NixOS 启动要求不能误搬成 pgflow 用户态 builder 的前置要求。

### 3.2 种子来自交叉构建

上游提交：

`0ef29681a124ede2135ad259726a3a9f28737b0d`，作者日期 2025-04-23，标题 `pkgs/stdenv/linux: add loongarch64-unknown-linux-gnu bootstrap-files`。

它增加种子声明，并接入 Linux stdenv 的平台种子表。当前项目固定的 LoongArch 分支仍使用该种子：

- 源 nixpkgs revision：`bdcacf48f3b064c93a9064d1d545f75c60ca6c77`。
- Hydra 作业：`nixpkgs/cross-trunk/bootstrapTools.loongarch64-unknown-linux-gnu.build`。
- 固定 build：`https://hydra.nixos.org/build/295459473`。
- 种子构建时间：2025-04-23 12:35:42 UTC。
- 产物：`bootstrap-tools.tar.xz` 和独立可执行的 `busybox`。
- tarball SHA-256：`631d1899b54496c6cdd152a03e229f9bbf9edde779257bb7bd9bf490a221111f`。
- BusyBox SHA-256：`1f467c19008c5e052156da4ca2209e97f552f8a161ce2b5dec8f7dfbaae362c2`。

`make-bootstrap-tools-cross.nix` 把 `loongarch64-unknown-linux-gnu` 映射到 `lib.systems.examples.loongarch64-linux`，经 `pkgsForCross` 调用 `make-bootstrap-tools.nix`。

`release-cross.nix` 的 `bootstrapTools` 明确用 `system = "x86_64-linux"` 生成 Linux 交叉构建作业。这是 SW64 方案最有价值的可复用结构。

注意证据范围：这里证明的是被本项目所使用的种子的来源和相关代码路径，不是宣称已经重建整个 LoongArch 社区早期移植史。

### 3.3 种子不是一个发行版 rootfs

`make-bootstrap-tools.nix` / `stdenv-bootstrap-tools.nix`：

- 精简 coreutils 和 tar，避免额外 ACL/attr 依赖。
- 构建带 ash、tar、unxz 等功能的静态 BusyBox。
- `useMusl` 取决于目标平台是否支持 musl，不是强制所有新平台移植 musl。
- 精简 bootGCC：关闭 LTO，去掉 isl；binutils 关闭不需要的链接器及共享构建。
- 收集编译器、libc、头文件、binutils、shell、make、文本处理工具、patchelf 等。
- 整理依赖和路径，生成可搬运种子；构建表达式要求产物不携带原 store references。

`bootstrap-tools/glibc.nix` 直接以种子 BusyBox 为 derivation builder。解包脚本先通过种子自带 loader 执行工具，再改写 ELF interpreter/RPATH，使它们适应新 store 路径。

SW64 若沿用这一格式，就必须验证 loader 的命名、单一选择、patchelf 对 SW64 ELF 和对齐的支持，以及 GCC specs/搜索路径。单纯把 `/usr/bin/gcc` 复制进 `/nix/store` 不满足这些要求。

### 3.4 分阶段原生重建与测试

`pkgs/stdenv/linux/default.nix` 用多个阶段逐步替换 seed 中的 libc、binutils、GCC 和基础工具。该文件有阶段间来源断言及闭包约束，不能只用最终 `pkgs.gcc` 的 overlay 认为引导阶段也已经替换。

其中还多次使用 `updateAutotoolsGnuConfigScriptsHook`，注释明确指出 gettext 的旧 config.sub/config.guess 不识别 LoongArch。SW64 应检查所选 gnu-config 自身是否包含 SW64，不能认为“更新到上游最新版”自动有效。

`test-bootstrap-tools.nix`：

- 指定目标 `stdenv.hostPlatform.system`；
- 执行种子工具；
- 用种子 GCC 编译并执行 C/C++ 程序；
- 构建 GNU hello。

`release-cross.nix` 明确过滤 `bootstrapTools` 和 `test` 属性，原因是它们需要执行目标 BusyBox，且 unpack derivation 的 system 标记存在容易误判之处。因此 SW64 必须单独安排 QEMU/真机执行验收，不能把 cross build 的绿色状态当作闭环完成。

### 3.5 社区包集、构建资源和缓存

Nix4Loong 的贡献指南说明：

- 维护 `loong-master`、`loong-release-25.11` 等下游分支；
- 保存尚未上游合并或暂时难以上游化的修复；
- 接受真实龙芯机器算力和镜像资源；
- 并非所有包都已经充分测试。

Hydra jobs 的 release flake 导入 `system = "loongarch64-linux"` 的包集，统一列出 stdenv、glibc、GCC、Nix、PostgreSQL 和多种用户软件。它没有把所有软件改造成 x86 架构的交叉包。

这支持“目标平台构建包集 + 持续构建 + 缓存”的运维模型。源码不能单独证明每个 Hydra 作业具体使用哪台物理机器，也不能据此声称它们全靠 QEMU 或全靠真机。

## 4. pgflow 当前实际复用了什么

| 层 | 当前实现 | SW64 对应工作 |
| --- | --- | --- |
| 执行 | 宿主 Linux binfmt + QEMU | 自定义 x86_64 `qemu-sw64`、注册及执行测试 |
| Nix 调度 | x86_64 daemon，extra-platforms 包括 LoongArch | 保留 x86_64 daemon，增添已验证的 SW64 system |
| 包集 | 固定的 loongson-community/nixpkgs 输入 | 专用 SW64 fork 或等价的已打补丁 source input |
| 基础工具链 | 上游/下游平台与种子支持 | 平台、工具链、seed、stdenv 全链路适配 |
| 本地 overlay | geos/proj 关闭检查 | 只放项目特有包修复，不代替平台移植 |
| 缓存 | Nix4Loong + 项目缓存 | 发布自有 SW64 闭包与固定构建来源 |
| 应用 | 部分架构能力条件 | 按包和功能验证，不复制负向排除条件 |

固定 LoongArch 分支中还有提交 `1c1006731315`：`postgresql: skip check on loongarch64 (not upstreamed)`，改动关闭 LoongArch 的 `doInstallCheck`。这是质量边界提示：缓存中存在包，不代表数据库回归完整通过。

本项目自身从源码编译 PostgreSQL，与 nixpkgs 的 PostgreSQL derivation 不完全相同，不能把此跳过测试的行为直接归因到 pgflow 的最终数据库构建。

额外发现：`scripts/copy_deps.sh`、`check_deps.sh`、`set_interp.sh`、`set_rpath.sh` 和 `install.sh` 都有仅接受当前三个架构的分支，并依赖 `file` 输出文本。上一轮只聚焦 flake 和 Python 参数，遗漏了这层；详细方案已经补入。

## 5. SW64 的实际材料与差距

### QEMU

官方 QEMU guest 列表没有 SW64；openEuler 22.03 LTS 的下游补丁则有：

- `sw_64-Add-sw64-architecture-support.patch`：guest 指令翻译器、cpu_loop、signal、目标 ABI、SW64 host 后端和系统模拟相关代码。
- `sw_64-Added-sw64-architecture-related-updates.patch`（补丁头提交 `91b0065ca578a6e494b39736f746fcddddfc2978`，2023-07-26）：新增 `sw64-linux-user.mak`、ELF loader 和 syscall table 等。
- `fix-compilation-errors-of-sw64-architecture-on-x86-p.patch`：x86 编译相关修复。

所以不能说“公开 SW64 QEMU 只有本机 KVM”。但也不能说“这几个补丁单独打上去就一定可编译”：还需核对完整 spec 补丁顺序、依赖和源码基线。

基础补丁中的 cpu_loop 处理 CALLSYS、fault 和 signal，含非法指令/未处理 trap 终止路径。必须按具体 rootfs 跑运行测试；不能通过删掉错误处理或吞掉未知系统调用伪造成功。

QEMU 中 `EM_SW64 = 0x9916`，`TARGET_PAGE_BITS = 13`。所查 deepin glibc/binutils SW64 补丁同样使用 `0x9916`，提供了可供配套评估的线索，不构成整个 ABI 一致性的证明。

### 工具链

deepin 的公开移植包括 GCC 12、binutils、glibc、Go 1.22、LLVM 17。调研时 glibc changelog 为 `2.38-6deepin33`，binutils 为 `2.41-6deepin18`。

GCC 的补丁包含对 `atomic_exchange` 模板的修复；这说明不能仅以“能编译”评估数据库所依赖的并发原语。

binutils 补丁涉及 `sw_64`、`sw_64sw6a`、`sw_64sw6b`、`sw_64sw8a`，意味着 target triple/CPU 选择不能凭平台名猜测。glibc 另有新旧 loader 和 SONAME 兼容处理。

binutils 某 ELF 后端定义 `ELF_MAXPAGESIZE = 0x10000`；该值是 ELF 链接布局参数，不能把它直接当作 Linux 运行页大小，更不能由此断言与 QEMU 的 8 KiB 页不兼容。应检查实际 ELF 段对齐、运行时页大小和 mmap 行为。

GCC 12/glibc 2.38/binutils 2.41 只是公开材料候选组合，未证实能作为当前 nixpkgs 25.05 或 25.11 的无修改替换品。优先采用平台方明确验证过的一套匹配版本。

## 6. 可复用和不能照搬的部分

可复用：平台映射的组织方式；交叉制造种子的工作流；种子双产物格式；阶段重建；原生执行测试；fork/upstream 分层；固定版本缓存；有限包集 CI。

不能照搬：LoongArch 的二进制种子、动态加载器、CPU 参数、ABI、编译器补丁、缓存产物、跳过测试的列表、NixOS 内核/固件需求。

尤其不能把 SW64 伪装成 Alpha、LoongArch，或只设置 `extra-platforms`/`allowUnsupportedSystem`：这几个开关都不提供指令翻译或工具链后端。

## 7. 证据索引

以下为调研实际读取的一手资料。固定 revision 的链接优先；master/main 内容仅代表本次读取时状态。

### LoongArch / Nix

- L1：[NixOS 官方 Wiki：LoongArch](https://wiki.nixos.org/wiki/NixOS_on_LoongArch)；本次页面修订日期 2026-11-14，注明 Tier 3 和社区支持。
- L2：[Nix4Loong 安装说明源码](https://github.com/loongson-community/nix4loong-website/blob/1ec88e1bbe94c3ec5909eefc1511679effd92d86/content/zh/installation.mdx)。
- L3：[Nix4Loong 贡献说明源码](https://github.com/loongson-community/nix4loong-website/blob/1ec88e1bbe94c3ec5909eefc1511679effd92d86/content/zh/contributing.mdx)。
- L4：[上游添加 LoongArch bootstrap 的提交](https://github.com/NixOS/nixpkgs/commit/0ef29681a124ede2135ad259726a3a9f28737b0d)。
- L5：[项目固定分支的种子声明](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/bootstrap-files/loongarch64-unknown-linux-gnu.nix)。
- L6：[交叉生成种子](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/make-bootstrap-tools-cross.nix)。
- L7：[种子构建](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/make-bootstrap-tools.nix)及[打包](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/stdenv-bootstrap-tools.nix)。
- L8：[交叉发布任务及目标执行排除](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/top-level/release-cross.nix)。
- L9：[种子执行测试](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/test-bootstrap-tools.nix)。
- L10：[解包重定位脚本](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/bootstrap-tools/glibc/unpack-bootstrap-tools.sh)。
- L11：[阶段重建](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/stdenv/linux/default.nix)。
- L12：[平台配置](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/lib/systems/platforms.nix)、[动态加载器映射](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/pkgs/build-support/bintools-wrapper/default.nix)、[25.11 release notes](https://github.com/loongson-community/nixpkgs/blob/7b133b90e007e17a02c8f96f366e6f15049259b4/doc/release-notes/rl-2511.section.md)。
- L13：[Nix4Loong Hydra release flake](https://github.com/Nix4Loong/hydra-jobs/blob/3d3765388e5ab8e1d81088fd4df35bc89a2be5fd/nixpkgs/release-25.11/flake.nix)及[包集](https://github.com/Nix4Loong/hydra-jobs/blob/3d3765388e5ab8e1d81088fd4df35bc89a2be5fd/nixpkgs/pkgs.nix)。
- L14：[下游 PostgreSQL 测试调整](https://github.com/loongson-community/nixpkgs/commit/1c1006731315)。

### SW64

- S1：[官方 QEMU guest 列表](https://qemu.org/docs/master/about/emulation.html)。
- S2：[openEuler QEMU spec](https://gitee.com/src-openeuler/qemu/blob/openEuler-22.03-LTS/qemu.spec)。
- S3：[基础 SW64 补丁](https://gitee.com/src-openeuler/qemu/raw/openEuler-22.03-LTS/sw_64-Add-sw64-architecture-support.patch)。
- S4：[更新 SW64 补丁](https://gitee.com/src-openeuler/qemu/raw/openEuler-22.03-LTS/sw_64-Added-sw64-architecture-related-updates.patch)。
- S5：[x86 编译修复](https://gitee.com/src-openeuler/qemu/raw/openEuler-22.03-LTS/fix-compilation-errors-of-sw64-architecture-on-x86-p.patch)。
- S6：[GCC 12 补丁目录](https://github.com/deepin-community/gcc-12/tree/bd54fa76f58f20e5fa18df16c22da38df58e925e/debian/patches/sw64)。
- S7：[glibc 补丁目录](https://github.com/deepin-community/glibc/tree/c618f0c4c53d658f12227308b56cae420ac7c2f8/debian/patches/sw64)。
- S8：[binutils 补丁](https://github.com/deepin-community/binutils/blob/8d1b2d9dd1596bce62c16ce06c00c6276c39e650/debian/patches/0001-deepin-sw_64-bintuils.diff)。
- S9：[Go 1.22 补丁目录](https://github.com/deepin-community/golang-1.22/tree/26bd71afaa701095d480b24525ee4ac0734dc526/debian/patches)。
- S10：[LLVM 17 补丁目录](https://github.com/deepin-community/llvm-toolchain-17/tree/e5f14a258b98fddfb2de052972d4b77dcfa162b7/debian/patches)。
- S11：[PostgreSQL 17 通用 GCC 自旋锁回退](https://github.com/postgres/postgres/blob/REL_17_STABLE/src/include/storage/s_lock.h)。有回退不等于已通过 SW64 原子和内存序测试。

后续实现必须保存所采用源码、补丁的实际 SHA-256 和版本清单。特别是 Gitee 的分支 URL 不是不可变制品，不能直接作为发布版本锁定依据。
