# pgflow SW64 构建支持详细方案

状态：调研方案，待取得目标平台资料后验证。

日期：2026-11-20。

配套资料：[研究结论与一手证据](./research.md)。

## 1. 决策摘要

目标是让 x86_64 Linux 上的 pgflow，通过 QEMU 用户态模拟，提供 SW64 原生编译环境，并逐步接入现有 Nix flake、构建和打包流程。

推荐沿用 LoongArch 已有的工程结构：

1. 确定一个具体申威 CPU、Linux 用户态 ABI 和发行版基线。
2. 验证或修复运行于 x86_64 的 SW64 QEMU linux-user。
3. 在独立 nixpkgs-sw64 输入中移植平台和匹配的基础工具链。
4. 优先从 x86_64 交叉构建 SW64 bootstrap seed。
5. 在 QEMU 下执行 seed，分阶段重建原生 stdenv。
6. 构建最小 PostgreSQL 环境，产物交付真机验证。
7. 发布 SW64 闭包缓存，再逐项增加现有语言环境和扩展。

完整方案技术上有条件可行；目前不能称为“已支持”，也不能保证现有所有 devShell 一次性可用。

### 1.1 三个不同的完成级别

| 级别 | 能力 | 能否称为完整 Nix 平台支持 |
| --- | --- | --- |
| A：模拟构建验证 | x86 QEMU + SW64 rootfs 可编译、运行 PostgreSQL | 否，只证明执行层和应用路径 |
| B：Nix 原生构建闭环 | SW64 seed → stdenv → base/postgres-minimal → 缓存 | 是，本项目明确限定包集内 |
| C：生态覆盖 | 当前 postgres 扩展、Python/Go/Java 等逐项支持 | 按通过验收的功能声明 |

本方案建议首个正式交付定位 B，A级是前置验证和必要时的临时交付路径。

### 1.2 首版范围

- 构建宿主：x86_64 Linux；当前 macOS 工作站不是最终执行宿主。
- 执行模式：QEMU linux-user + binfmt_misc，不需要启动申威内核。
- Nix：继续使用 x86_64 客户端和 daemon。
- 目标：一个经确认的 SW64 CPU/ABI 基线，暂用 `sw64-linux` 作为方案中的 Nix system 名。
- 首版工具：C/C++、shell、make、基础构建工具、必要的 PostgreSQL 依赖。
- 首版 PostgreSQL：先无 LLVM/JIT、无额外过程语言、无第三方扩展，完成回归和打包后再扩展。
- 不以移植完整 NixOS、桌面、内核或安装器作为依赖；也不以把 Nix 本体移植到 SW64 为前置条件。

`sw64-linux` 是建议的规范名称，不代表 GNU triple 必须写成 `sw64-unknown-linux-gnu`。实际 triple 必须由工具链和 config.sub 验证，例如下游存在 `sw_64sw6b-*` 等变体。

## 2. 为什么参考龙芯，但不直接照抄

研究附录 L4–L11 证明龙芯当前种子可以在 x86_64 上交叉制造，然后用于目标端原生重建。它降低了“没有原生 Nix 环境就无法制造 Nix 环境”的循环依赖。

SW64 的工作分为两个互相独立的底座：

- 执行底座：QEMU 能正确运行所选 ABI 的 SW64 二进制。
- 构建底座：nixpkgs 能生成匹配 ABI 的 SW64 编译器、libc、工具和种子。

即便拿到完美 QEMU，第二项仍需移植；即便交叉工具链能生成 ELF，也不能绕过第一项的目标执行测试。

LoongArch 的上游工具链和架构识别已较成熟，而 SW64 目前依赖多套下游补丁。优先锁定一套厂商已验证的基础组合，避免把“最新 nixpkgs + 任意 GCC 补丁 + 任意 glibc rootfs”拼接成未知系统。

## 3. 目标架构

```text
x86_64 Linux 宿主
├── binfmt_misc：SW64 ELF → 固定版本 x86_64 qemu-sw64-static
├── pgflow-builder-nix：仍为 x86_64 容器
│   ├── x86_64 Nix 客户端/daemon
│   ├── 当前 x86_64、aarch64、LoongArch 输入
│   └── nixpkgs-sw64（固定 revision + patch manifest）
│       ├── 平台/ABI/loader 配置
│       ├── GCC/binutils/glibc/headers
│       ├── SW64 bootstrap seed
│       ├── SW64 原生 stdenv（执行由 QEMU 提供）
│       └── base / postgres-minimal / 后续可选环境
├── 项目 Nix 缓存：SW64 构建闭包、签名与来源记录
└── 真实申威验收机：运行最终安装包及数据库测试
```

QEMU 是构建基础设施，不是最终 PostgreSQL 安装包依赖。rootfs 是 ABI 参考及前期验证材料；B级产物不得偷偷依赖宿主或 rootfs 的 `/usr/lib`。

## 4. 平台方材料清单

### 4.1 启动验证必须具备

| 材料 | 必需内容 | 验收方式 |
| --- | --- | --- |
| CPU/系统说明 | 型号、核代际、扩展指令、Linux 和发行版版本 | 真机信息与工具链参数交叉核对 |
| rootfs | 保留 symlink、权限和 loader；包含 bash、coreutils、make、原生 GCC/G++ | SHA-256，静态和动态程序测试 |
| 软件源/SDK | 匹配发行版的源码包、开发包、headers、库、依赖清单 | 可离线恢复所用构建环境 |
| 基础工具链 | GCC、binutils、glibc、kernel UAPI headers 的版本和补丁 | `-dumpmachine`、ELF 属性、编译运行测试 |
| 样例程序 | 静态/动态 C/C++、线程、信号、原子操作样例及真机预期结果 | 模拟与真机对比 |

不能只拿一个安装 ISO 或一份业务可执行文件就开始估算完整移植成本。

### 4.2 优先向平台方索取

- 能在 x86_64 Linux 执行 SW64 guest 的 QEMU 源码、完整补丁顺序、构建说明、已测 CPU/系统列表。
- 若有预编译模拟器，必须明确宿主架构、guest 架构、user/system 模式、是否依赖 KVM；提供对应源码与版本。
- x86_64-hosted SW64 交叉 SDK，包括 sysroot、libgcc、libstdc++、启动对象和 linker scripts。
- SW64 GCC/binutils/glibc 的维护联系人及已知问题，特别是原子操作、线程和浮点。
- PostgreSQL 已验证版本、编译选项、补丁、回归结果。
- 真机测试访问权限；若无法远程提供，约定可重复的测试包和结果回传格式。
- 源码/二进制授权和再分发条件，以确定能否纳入镜像和缓存。

### 4.3 ABI 档案

首轮记录并冻结：

- Nix system；`uname -m`；GCC `-dumpmachine`；canonical GNU triple；预定义架构宏。
- `e_machine`、ELF class/endianness/flags、PT_INTERP、loader 实际路径。
- glibc/libstdc++ 符号版本；链接器默认页对齐；系统实际页大小。
- CPU 基线、`-mcpu`/`-march`/ABI 参数；严禁发布构建默认使用 `-march=native`。
- 最低 Linux 内核/UAPI 要求；TLS、原子宽度、信号布局相关差异。
- QEMU revision、补丁集、CPU 模型和运行选项。

目前看到的旧 QEMU 和 deepin 补丁均有 `e_machine = 0x9916`，但实际客户系统仍以采集结果为准。旧新 ELF 编号如果不同，必须分别验证 loader/toolchain/QEMU 的兼容，不能仅增加 binfmt magic 就认定问题解决。

## 5. 执行层：QEMU 与 binfmt

### 5.1 源码选型

优先级：平台方维护且验证过的 x86_64→SW64 linux-user 分支；其次是 openEuler 下游公开实现。

对公开实现先恢复与补丁匹配的 QEMU 基线和完整 patch series。仅构建 `sw64-linux-user` 原型，避免把 KVM、固件、设备模型带入首轮范围。升级到新 QEMU 的移植另计，不应在尚未形成运行基线时同时做大版本重构。

原型的配置目标是 `--target-list=sw64-linux-user`。静态链接、依赖关闭选项以所选 QEMU 版本的 configure 帮助和实际构建结果为准，不提供未经验证的一键构建脚本。

确认生成的模拟器自身是 x86_64 ELF，而被执行程序是 SW64 ELF。不使用“qemu 文件名里有 sw64”作为证明。

### 5.2 先显式执行，后透明接管

第一轮显式调用模拟器，给定 target loader/sysroot，定位指令与 ABI 问题。接着注册 binfmt，验证 shell 派生进程、脚本 shebang、GCC 调用 cc1/as/ld、configure 运行探测程序等链路。

注意：显式启动 `qemu-sw64 bash` 并不自动保证 bash 随后 exec 的其他 SW64 程序都能执行。完整原生构建应验证 binfmt 接管，不能只测父进程。

生产登记要求：

- 按真实 ELF class、endianness 和 machine 编号匹配，兼顾 ET_EXEC 和 ET_DYN；验证 mask，不能误吞 x86/其他架构。
- 优先静态链接的宿主模拟器；容器/Nix sandbox 场景验证 `F` 标志及解释器可见性。
- 在真正执行构建的 Linux 内核注册：远程 Docker Engine 或 Docker Desktop VM 与本机 macOS 不同。
- 验证宿主重启后的注册恢复和模拟器更新后的重新注册；`F` 固定打开的解释器不会因为替换路径文件就必然切换版本。
- 固定模拟器版本和哈希。保留原有架构注册，测试不发生覆盖。
- 如使用 Nix sandbox，验证注册和解释器在实际 namespace/seccomp 条件下工作；不把永久关闭隔离作为默认修复。

### 5.3 必须覆盖的测试

| 分类 | 内容 |
| --- | --- |
| 执行链 | 静态 ELF、动态 ELF、PIE、shell、shebang、fork/exec/wait、GCC 子进程 |
| libc | loader、dlopen、NSS、locale、TLS、errno |
| 内存 | mmap/mprotect/munmap、共享映射、不同页对齐、原子读改写、futex |
| 并发 | pthread、信号屏蔽/恢复、同步原语、多进程共享内存 |
| 数值 | 整数边界、浮点/NaN、舍入、C++ 异常及 unwinding |
| 数据库 | initdb、连接、事务、并行查询、回归、并发写入、崩溃恢复样例 |

用 QEMU 日志、目标 syscall trace、必要的 GDB 信息定位失败，区分模拟器 bug、工具链 bug 和应用假设。任何未知指令、静默数据错误或并发错误均阻止进入正式发布。

真实硬件上也必须运行并发测试：x86 宿主加模拟器可能无法暴露目标弱内存序的全部问题。

## 6. nixpkgs-sw64 平台移植

### 6.1 仓库和版本策略

维护独立 fork，或固定且可审计的 patched nixpkgs source input，命名 `nixpkgs-sw64`。不用 pgflow 中一个普通包 overlay 承载整个架构移植。

选择基础 revision 时先比较：

1. 当前主输入的 25.05 固定 revision；
2. LoongArch 参考的 25.11 稳定基线；
3. 平台方已有工具链/包集更接近的稳定基线。

默认先评估独立 25.11 基线，复用其 bootstrap 结构；若大量核心依赖要求的编译器/库超出厂商版本能力，则选择兼容的基线或显式维护旧工具链 stdenv。选择结果写入 ADR/版本档案后锁定。不为 SW64 顺带升级当前三个平台。

### 6.2 需要检查和修改的区域

以下路径以所选 nixpkgs revision 实际布局为准：

| 区域 | 目标 |
| --- | --- |
| `lib/systems/parse.nix` | CPU 类型、位宽、字节序、架构族、必要的别名 |
| `lib/systems/inspect.nix`、`default.nix`、`platforms.nix`、`examples.nix` | SW64 判断、内核架构名、triple、CPU 基线、cross 示例 |
| `lib/meta.nix` / 包的 meta | 允许确实已验证的平台，不全局忽略所有 broken 标记 |
| GCC / binutils / glibc / linuxHeaders derivations | 固定匹配源码及 SW64 补丁、版本、安装输出 |
| `cc-wrapper` / `bintools-wrapper` | 可接受 CPU 参数、loader、libc/CRT 搜索路径、hardening 支持 |
| gnu-config、libtool、构建 hooks | 识别 SW64 及厂商 triple，在早期阶段同样有效 |
| Linux stdenv / bootstrap files | 种子选择、阶段包版本、闭包来源断言 |
| patchelf / file / ELF 工具 | machine 识别、重定位和段对齐、打包工具可用性 |

平台信息可能在普通 package overlay 生效之前就被解析，因此 `final.lib = …` 之类补丁不能视作必然有效的入口。应优先修改 nixpkgs 源码中的基础定义并写求值检查。

架构映射至少分别考虑 Nix system、GNU triple、kernel headers ARCH、QEMU target、ELF machine 和后续语言运行时名称，不强迫它们同名。

### 6.3 工具链版本一致性

- 区分运行于 x86_64 的 SW64 交叉编译器，与运行于 SW64 且生成 SW64 代码的原生编译器。
- 核对 GCC/binutils/glibc/UAPI headers 的组合，不从其他发行版直接混入不匹配的 libc。
- 让所有 bootstrap 阶段使用适配过的工具链选择；只 override 最终 `pkgs.gcc` 不足以覆盖早期阶段。
- 逐项核查 GCC hardening 选项与最低版本；不支持的选项在对应工具链处精确声明。
- 检查 libgcc、libatomic、libstdc++、TLS、PIC/PIE、shared library、异常展开。
- 不把发行版的绝对路径或 host `/usr/include` `/usr/lib` 泄漏进最终构建；临时 SDK sysroot 仅用于明确的引导阶段。

## 7. Bootstrap：优先交叉制造种子

### 7.1 推荐路径

```text
已有 x86_64 Nix stdenv
  → SW64 binutils / bootstrap GCC / UAPI headers / libc / 完整交叉 GCC
  → SW64 原生工具和编译器的交叉构建
  → static BusyBox + bootstrap-tools.tar.xz
  → QEMU 下解包、重定位和执行测试
  → SW64 分阶段原生重建 stdenv
  → 最小应用包集与二进制缓存
```

这是“交叉构建用于平台引导，原生构建用于日常开发”的组合。日常 `nix develop` 不要求用户手工维护 `--build/--host` 参数。

给 `make-bootstrap-tools-cross.nix` 增加 SW64 target，复用 `make-bootstrap-tools.nix` 的产物组织。跨编译必须把构建时工具放到 build platform：不能用目标 SW64 的生成器替代 x86 构建工具，也不能把 x86 gcc 错装成目标原生 gcc。

编译器自身有 build/host/target 三种平台，需要逐步验证 Canadian-cross 相关路径。若 nixpkgs 现有 stage 模型与厂商旧工具链不适配，必须记录具体失败点；不能认为“SDK 能编译 hello”就已经能生成目标原生编译器。

### 7.2 种子内容和发布

- 静态 SW64 BusyBox，支持引导所需 applet。
- SW64 原生 GCC/G++、binutils、libgcc/libstdc++、匹配 libc/headers/CRT。
- shell、make、patch、sed、grep、awk、find、coreutils、tar、压缩工具及其必需库。
- 可用于 seed 重定位的 patchelf。
- 固定源码与补丁 manifest、构建 derivation 信息、两个 seed 产物的 SHA-256。

无需为 bootstrap 强行要求 SW64 musl；采用已验证的 glibc 静态 BusyBox 是候选路径。

seed 发布地址、版本和哈希不可变。声明文件可仿照 LoongArch 的 bootstrap-files，但下载构建必须从已存在的 x86 Nix 能力启动，不能依赖尚未建立的 SW64 curl/stdenv。

### 7.3 单独执行种子测试

在真实目标 system derivation 中执行以下检查，不复用错误标注为 x86 的 unpack 作业来掩盖调度问题：

1. BusyBox 从独立 store 路径运行并解包。
2. 种子 loader 能运行 cp/mv/patchelf；重定位后独立运行全部必要工具。
3. GCC 编译并运行 C/C++，包含 shared library、TLS、异常、原子操作。
4. 构建 GNU hello 或等价完整 configure/make 工程。
5. 运行于干净环境，不依赖原 SDK 或 rootfs 的 `/usr` 路径。
6. 真机运行同一组 seed 测试。

### 7.4 分阶段重建验收

- 保留和验证各阶段工具来源；修复 early-stage gnu-config 和 loader 问题。
- 最终 stdenv 的运行闭包不得残留 seed/临时 SDK/rootfs 路径。构建时 derivation provenance 可以记录 seed，不能把 provenance 与运行依赖混为一谈。
- 检查最终 GCC、binutils、libc 和核心工具的 ELF machine；没有意外 x86 ELF。
- 使用最终 stdenv 构建新工具，验证 header/library 搜索和 linker 输出。
- 可增加“用完成的原生环境重新生成 seed”的独立重建任务，比较差异；字节级可重复性与功能自举分开记录，不凭一次构建宣称 reproducible bootstrap。

### 7.5 备选种子路线

如果交叉制造目标原生 GCC 暂时阻塞，但 SW64 原生 SDK 已可靠，可以在真机或经过验证的 QEMU rootfs 内制造兼容 seed。

要求保留全部构建脚本、来源和固定哈希，验证 relocation 与独立执行，再经过相同原生重建消除对发行版环境的运行依赖。

这是受控的 bootstrap 信任起点，不是把厂商 `/usr` 整体作为最终 stdenv，也不意味着已经实现可重现的全源码引导。优先级低于交叉种子路线，具体选择以原型失败点和供应材料决定。

## 8. pgflow 接入和能力边界

### 8.1 flake

拟新增：

- `nixpkgs-sw64` 固定源码输入；
- SW64 专用平台 import 和必要 overlay；
- `devShells.sw64-linux.base`；
- `devShells.sw64-linux.postgres-minimal`，验证后再提供能力明确的 `postgres`。

base 的 `mkShell` 即使 `buildInputs = []`，仍依赖 stdenv；不能拿空 shell 表达式作为平台已经移植的证明。

首版不暴露没有实际能力的 `go`/`java` 等环境。当前空 `python`/`java` shell 的可求值性同样不能作为该语言支持证据。

建议把“非 LoongArch”判断替换为对应功能的已验证架构列表或能力表，例如 Oracle Client、LLVM、MySQL、GDAL、Go、JDK 分别声明。SW64 不应自动继承 x86/aarch64 的全部选项，也不应自动继承 LoongArch 的全部禁用项。

### 8.2 builder 和缓存

- x86 Dockerfile 增加已验证的 `extra-platforms = … sw64-linux`。
- 在宿主安装/注册专用模拟器；Dockerfile 不把 binfmt 注册当作可持久化的普通镜像层。
- 只有实测支持时才声明需要的 CPU/system features；不能通过虚报 feature 解决指令缺失。
- 为 SW64 增加明确的预构建目标，不在原型阶段重建所有架构所有 shell。
- 使用当前项目缓存协议；发布必要的完整运行/构建环境闭包及签名，不把任意 store 全量上传作为长期发布机制。
- 缓存对应固定 nixpkgs/工具链/seed revision，并另附 QEMU/宿主/测试记录。通常 QEMU 版本不会自动进入目标 derivation 哈希，缓存命中不证明该模拟器版本下重新构建或测试过。
- 模拟器重大修复后，应明确强制重建/复测受影响产物，不能只看旧缓存成功。
- 验证空 store 客户端的 substitute；分别记录源码构建成功和纯缓存恢复成功。

现有主 nixpkgs registry revision 的同步约束继续遵守；增加独立 SW64 input 不要求改动其他平台默认 registry。

### 8.3 流水线与打包脚本

| 文件 | 必要改动 |
| --- | --- |
| `pipelines/common/pack.py` | 接受 SW64 system，确定包名和 arch 规范 |
| `pipelines/pack_postgres.py` | 不默认启用 LLVM；最小/扩展配置与 flake 能力对应 |
| `pipelines/pack_pgext.py` | 按扩展检查 GDAL/raster、Oracle、MySQL、Groonga 等能力 |
| `scripts/copy_deps.sh` | SW64 ELF 识别、loader/ldd 依赖枚举 |
| `scripts/check_deps.sh` | SW64 依赖检查，避免空扫描被当成功 |
| `scripts/set_interp.sh`、`set_rpath.sh` | 正确定位 SW64 ELF，验证重写后可执行 |
| `scripts/install.sh` | 真机架构识别、loader 路径与安装后的启动验证 |
| `builders/README.md` | 安装模拟器、binfmt 恢复、构建及能力说明 |

建议将 ELF machine 数值校验作为核心，`file` 文本只作可读展示；所选 SW64 binutils 可用于解读属性。不要仅添加一个猜测的 `grep "SW64"` 就认为打包支持完成。所有扫描必须断言发现预期的目标 ELF，零文件扫描应报错。

包内复制 glibc/loader 不会消除最低内核和 CPU 要求。安装包必须在没有 Nix store、没有厂商 SDK 的干净申威环境中验证，检查 RPATH/PT_INTERP、动态扩展和 locale。

### 8.4 包集扩展顺序

1. base：GCC/G++、binutils、libc、make、autotools、pkg-config、patchelf、ELF 工具。
2. postgres-minimal：readline、zlib、OpenSSL 等明确需要的最小依赖，先建立数据库正确性基线。
3. PostgreSQL 常用能力：lz4/zstd、ICU/locale、XML、LDAP/GSS/PAM 等逐项恢复。
4. PL/Python、PL/Perl、PL/Tcl：重点验证 libffi、动态模块及打包复制后的运行时。
5. PostGIS/GEOS/PROJ 和其他 C/C++ 扩展；文档、raster、可选库分别验收。
6. Go/Java/Node.js/LLVM JIT：独立工作项。下游移植版本、语言生态架构映射、JIT 及线程模型分别验证。
7. 商业二进制客户端：只有拿到匹配 ABI、版本和授权的真实材料才启用。

PostgreSQL 某些版本有通用 GCC 原子操作回退，故不预设必须重写整个锁实现；也不预设回退在目标 SW64 编译器上正确。

## 9. 分阶段实施与退出条件

| 阶段 | 前置 | 交付物 | 通过条件 | 阻塞后的处理 |
| --- | --- | --- | --- | --- |
| P0 基线冻结 | 平台材料 | ABI manifest、版本候选、真机样例 | CPU/loader/triple/rootfs/工具链可匹配 | 补材料，不进入完整移植 |
| P1 执行验证 | P0 | 固定 QEMU、binfmt、运行测试报告 | 核心 ABI、原生编译、精简 PG 在模拟和真机通过 | 修模拟器；评估厂商替代分支 |
| P2 平台与 cross 工具链 | P0 | nixpkgs-sw64 fork、求值测试、cross hello | 正确目标 ELF、库和 CPU 参数 | 调整版本或 SDK 引导 |
| P3 种子 | P1 + P2 | BusyBox、tarball、manifest | 独立解包和 C/C++/hello 测试通过 | 定位 cross/relocation，必要时采用原生制 seed |
| P4 原生 stdenv | P3 | base shell、完整阶段构建记录 | 干净运行闭包、最终编译器及新包通过 | 修早期阶段，禁止跳过来源约束 |
| P5 数据库和打包 | P4 | postgres-minimal、安装包、测试报告 | PG 回归、并发、安装重定位与真机运行通过 | 缩小可选能力或修具体问题 |
| P6 缓存和 CI | P5 | 冷启动 builder、签名闭包、复现文档 | 空 store 恢复及必要源码重建，旧平台检查通过 | 修闭包、签名或构建条件 |
| P7 生态扩展 | P6 | 分功能能力矩阵 | 各功能独立验收 | 不把未通过能力纳入支持范围 |

P1 和 P2 可以由实施团队并行推进，但 P3 必须同时具备可靠执行和构建能力。本次调研没有启动并行子代理或实际构建。

若 P1 无法获得可靠用户态模拟器：

- 有完整 TCG 系统模拟实现时，可另评估 full-system VM；这不再是当前 binfmt 接入方式，且会新增内核/固件和性能成本。
- 只有 SW64 KVM 时，无法在 x86_64 上满足当前目标；可以用真机 builder 交付，但需要明确改变执行路线。
- 真机可作为调试和验收入口；若要成为 Nix 原生远程 builder，还需另行安装/移植 SW64 Nix。本方案不把这项隐含在“有真机即可”中。

## 10. 验收清单

### 必须保存的记录

- 宿主内核、CPU、QEMU revision/flags、binfmt 配置、Nix 版本和构建参数。
- nixpkgs revision、全部补丁哈希、工具链/headers/rootfs 版本、目标 CPU/ABI。
- seed、最终闭包和 PostgreSQL 包的哈希；测试原始日志和失败归类。
- 构建耗时、峰值内存、磁盘空间、并行度；不先假设固定 QEMU 性能倍数。

### 发布门槛

- 真正构建并执行 target derivation，而不只是 flake 求值或打印 uname。
- 最小和完整所声明能力分别有证据。
- seed / stdenv / PostgreSQL 三层各自有执行测试。
- PostgreSQL 至少有基础回归、适用的 isolation/TAP 测试、并发事务和恢复样例；版本特有预期差异明确说明。
- QEMU 与真机各有结果，真机缺失则标记“实验性模拟构建”，不宣布完整兼容。
- 安装包在无 Nix store 环境启动，动态库/过程语言/locale 不引用构建机路径。
- x86_64、aarch64、LoongArch 求值不回归；修改公共脚本时验证三个已有平台的受影响打包路径。
- 无针对整个架构 blanket `doCheck = false`；必要的个别测试豁免有具体错误、限定条件和替代验证。

## 11. 投入与排期判断

当前最大不确定项是目标 ABI 与模拟器成熟度，而非 flake 编写。以下仅用于阶段预算，不能作为交付承诺：

- 材料完整、已有可用厂商模拟器时：P0/P1 可先设 1–2 周的验证窗口；若必须修复指令翻译或 syscall，单独重新估算。
- P2–P4：按数周到数月的平台移植投入准备；已有匹配 cross 工具链和可复用补丁会显著降低成本。尚无实测，不给虚假的精确日期。
- P5/P6：在 stdenv 稳定后按数周规划，取决于 PostgreSQL 版本、打包方式和目标系统数量。
- P7：按语言/扩展分别排期，不纳入首版整体固定承诺。

建议人员能力覆盖 Nix stdenv/交叉编译、Linux ABI/QEMU 和 PostgreSQL 验收。平台方应提供工具链及 CPU 问题的技术支持，而不仅是硬件借用。

性能评估先测五类负载：大量小进程的 configure、小型 C 包、GCC 构建、PostgreSQL 构建、PG 回归。后续若性能成为瓶颈，可让构建种子及部分构建时工具运行在 x86，日常目标包利用缓存；不要在正确性未建立时提前堆叠混合工具链优化。

## 12. 首次实施的具体工作包

1. 建立平台 ABI manifest 模板并向平台方收集材料。
2. 恢复选定 QEMU 下游源码和补丁序列，产出可重复构建的 x86_64 模拟器。
3. 在独立 x86 Linux 节点跑 rootfs、编译器和数据库原型；记录真机对照。
4. 建立 nixpkgs-sw64 fork，完成平台求值、loader 和 cross 工具链最小验证。
5. 增加 cross bootstrap target，生成、固定和独立测试两份种子产物。
6. 跑通阶段重建及 base，检查最终闭包。
7. 加入 postgres-minimal，并修正 Python 参数与五个打包/安装脚本的架构识别。
8. 验证数据库安装包，发布缓存并完成冷启动恢复。
9. 更新支持能力文档，随后逐个恢复扩展和语言环境。

实施时再按仓库约定将每项拆成 `.scratch/sw64-nix-support/issues/NN-*.md`，由实际验证结果驱动任务状态。本文没有把尚未进行的实现标记为已完成。

## 13. 最终建议

采用龙芯的“平台定义 + 交叉种子 + 原生重建 + 下游包集 + 缓存”结构，SW64 专用内容独立维护。先以一个确定的申威平台完成 base 和 PostgreSQL 闭环，再扩生态。

现在最值得投入的是 P0/P1/P2 的可行性原型，而不是直接修改生产 flake 添加 SW64。原型通过后，是否继续完整 Nix 移植可以依据明确的缺口、测试结果和性能数据决定。
