# pgflow SW64 交叉编译详细方案

日期：2026-11-21。

状态：设计与源码核查完成，尚未使用真实申威 SDK 执行构建或真机验收。

关联方案：[QEMU + SW64 原生 Nix 平台移植](../2026-11-21-sw64-nix-support/spec.md)；[架构和工具链调研证据](../2026-11-21-sw64-nix-support/research.md)。本方案单独描述更短的直接交叉编译路线，不替换前一方案。

## 1. 结论与首版目标

**推荐以“厂商 x86_64→SW64 交叉 SDK + 匹配 sysroot + x86_64 Nix 开发环境 + 申威真机测试”作为优先出包路线。**

这条路线不要求先移植 SW64 Nix bootstrap/stdenv，不要求 SW64 GCC 在 QEMU 中运行，也不要求先有可用的 SW64 用户态模拟器。

Nix 的首期职责是固定构建机工具和 SDK 来源；编译目标由 SDK、sysroot 和交叉构建参数确定。不能把一个普通 x86_64 `mkShell` 叫作已经完成的 `pkgsCross.sw64` 平台支持。

首个交付边界：

- 一个明确的 SW64 CPU 基线和目标 Linux 发行版/ABI；
- 一个固定 PostgreSQL 源码版本和补丁集；
- 先完成最小功能构建及真机运行，再恢复 OpenSSL、zlib、readline 等正式交付功能；
- 固定安装前缀、依赖目标系统 glibc 的包优先；
- 服务器、客户端、libpq、开发头文件/PGXS，以及可重复生成的构建元数据；
- 不在首期承诺 LLVM/JIT、PL/Python/Perl/Tcl、全部扩展和多发行版通用安装包。

最小功能包只用于验证闭环；不能把没有 SSL、压缩、ICU 等功能的实验包不加说明地当成现有完整 PostgreSQL 包发布。

## 2. 两种交叉编译路线的取舍

| 路线 | 工作内容 | 建议 |
| --- | --- | --- |
| 厂商 SDK 直接交叉构建 | 固定宿主环境，接入 SDK/sysroot，交叉编译应用及必要依赖 | 首选，最快建立业务闭环 |
| nixpkgs 原生 crossSystem | 增加 SW64 平台、工具链后端、cross stdenv、包依赖规则 | 长期可选，不能当作首选路线的隐含前提 |

首选路线仍需解决依赖、配置探测、代码生成、打包和测试，但无需移植 SW64 的完整基础构建用户态。

若厂商只有运行于 SW64 的原生 GCC，而没有运行于 x86_64 的交叉 GCC，不能直接用于此方案。需要平台方提供交叉 SDK，或根据其源码与补丁另外制作；后者是额外的工具链项目，应在应用移植前单独估算。

## 3. 架构与平台术语

```text
x86_64 Linux 构建节点
├── x86_64 Nix shell / 固定 builder 镜像
│   ├── make、Perl、Bison、Flex、pkg-config、归档及 ELF 分析工具
│   ├── 必要的 x86_64 代码生成工具
│   └── x86_64-hosted SW64 GCC/binutils
├── SW64 SDK sysroot（原始快照，只读）
├── SW64 工作 sysroot（原始快照 + 本次依赖安装结果）
├── PostgreSQL 交叉编译目录
├── staging/最终前缀：待打包的 SW64 文件
└── runtime 包 / development 包 / 构建清单 / 验收包
                      ↓
申威真机：安装、数据库回归、并发、恢复、扩展测试
```

Autoconf 术语：

- `build`：构建过程运行的平台，x86_64 Linux。
- `host`：被构建的 PostgreSQL 将运行的平台，SW64 Linux。
- `target`：主要用于编译器等生成代码的工具；构建 PostgreSQL 时通常无需设置 `--target`。

SDK 自身的 host 是 x86_64、target 是 SW64；不能因为 PostgreSQL 的 host 是 SW64，就把 SDK 的可执行文件也误判为必须是 SW64。

规范名称暂用 `target_system = sw64-linux`。GNU triple 必须取 SDK 实际值并经 PostgreSQL 的 config.sub 验证，不凭空指定 `sw64-unknown-linux-gnu`。公开补丁中存在 `sw_64`、`sw_64sw6b` 等名称变体。

## 4. 平台方需要提供什么

### 4.1 必需交付物

| 材料 | 具体要求 | 首轮检查 |
| --- | --- | --- |
| 交叉 SDK | x86_64 ELF 的 GCC/G++、as、ld、ar、ranlib、nm、objcopy、strip、readelf | 运行版本命令；生成 SW64 C/C++ 程序 |
| sysroot | 匹配目标发行版的 headers、CRT、libc、loader、libgcc/libstdc++、开发 symlink、链接器脚本 | 动态/静态/共享链接、目录与 ABI 检查 |
| 目标环境信息 | CPU 型号/代际、指令集基线、发行版、内核、glibc、页大小 | 与 SDK 输出和真机样例对照 |
| 源码及补丁 | SDK 工具链版本、源码 revision、完整 SW64 patch series | 固定哈希，可复核和重建 |
| 目标软件源 | 与 sysroot 匹配的开发包及运行包，必要时源码包 | 获取 OpenSSL/zlib/readline/ICU 等依赖 |
| 真机条件 | 可部署测试包的申威机器，或平台方执行标准验收脚本 | 同一产物哈希关联测试报告 |

建议另索取平台方已通过的 PostgreSQL 版本、编译参数和回归结果；授权要求以 SDK/依赖实际许可为准，确定是否可缓存、分发及随包复制。

### 4.2 sysroot 不能只有运行库

仅从服务器复制 `/lib`、`/usr/lib` 通常不够，还需头文件、`crt*.o`、`.so` 开发链接、pkg-config 元数据、linker scripts，必要时静态库。

检查 `libc.so` 等文本 linker scripts 中的绝对路径是否被当前 linker 正确解释到 sysroot。检查绝对 symlink 在宿主解析时是否越出 sysroot。只在工作副本中作可审计的规范化修复，保留原快照和变更记录。

sysroot 是编译用根，不等于完整可启动 rootfs。没有 shell、init 或内核不会阻止纯交叉编译，但运行测试需真机或另备完整目标用户态。

### 4.3 ABI manifest

采用可机器读取的 manifest，至少包含：

- SDK 版本、来源和 SHA-256；sysroot 版本、来源和 SHA-256；
- build system、SDK target triple、target system、CPU baseline/flags；
- ELF class、endianness、e_machine、必要的 e_flags；
- target loader 路径、glibc 版本、最低内核、libstdc++/libgcc 版本；
- 发行版标识及验证过的系统范围；
- PostgreSQL revision、补丁、feature profile、最终安装前缀；
- configure cache 条目及其来源、目标依赖清单、构建环境版本；
- target runtime 测试结果索引。

旧 SW64 补丁里的 `0x9916` 只能作为识别线索，不硬编码成所有未来平台都相同。CPU 参数以 SDK 文档和测试为准，禁止 `-march=native`。

## 5. SDK 接入 x86_64 Nix 环境

### 5.1 分两步接入

第一步在 SDK 厂商支持的 x86 Linux 环境运行，确认 SDK 本身可用，避免同时调试 SDK 和 Nix 重定位。

第二步接入现有 builder：

- 新增 `devShells.x86_64-linux.sw64-cross`；
- 原生 shell 提供构建工具及主机代码生成器；
- SDK/sysroot 使用固定版本和哈希取得，或从显式传入且校验过的本地路径导入；
- 环境导出有前缀的工具链路径和 wrapper；
- 保持现有 x86_64/aarch64/LoongArch devShell 的行为。

不要在 x86 `buildInputs` 中混入目标 SW64 动态库，再希望 Nix 自动辨认。目标库由 sysroot 和 target dependency manifest 管理。

### 5.2 厂商二进制 SDK 的可运行性

厂商 SDK 可能使用传统 `/lib64/ld-linux-x86-64.so.2`、旧宿主依赖和绝对安装路径。可根据实际情况：

1. 首轮在固定 Debian/厂商支持的容器中按规定路径放置 SDK；Nix 固定其他工具。
2. 验证 SDK 可重定位后，用 Nix derivation 包装其宿主依赖及路径。
3. 如确需 FHS 环境，仅为 SDK 构建宿主准备，不把它误当成 SW64 rootfs。

不能对整个混合架构 SDK 目录盲目执行 autoPatchelf。只修复已确认属于 x86_64 宿主的执行文件和库；SW64 sysroot 的 loader/库保持目标 ABI。

首轮“容器中可重复执行”与后续“完全 sandbox 的 Nix derivation 构建”是不同验收级别。明确记录是否仍依赖容器 `/opt`、`/usr` 或外部目录。

### 5.3 工具 wrapper

明确设置 `CC`、`CXX`、`CPP`、`AR`、`RANLIB`、`NM`、`STRIP`、`OBJCOPY`、`READELF`。CC/CXX wrapper 注入正确 sysroot 和 CPU 基线，原样传递其他参数与退出码。

需要 linker driver 时仍通过 GCC；不要把需要 GCC 启动文件/运行时自动补齐的链接步骤强行改成裸 `ld`。

清理会污染目标构建的 `CPATH`、`C_INCLUDE_PATH`、`CPLUS_INCLUDE_PATH`、`LIBRARY_PATH`、`LD_LIBRARY_PATH`、宿主 pkg-config 路径和不适用的 Nix 编译/link flags。必要的宿主工具环境由其独立 wrapper 管理，不能全局删除后任其失败。

验证编译器实际 include/library 搜索路径和 link trace：宿主工具依赖可以位于 x86 Nix store，但目标链接不得捡到宿主 headers、CRT 或 `.so`。

## 6. 目标依赖与构建工具隔离

### 6.1 依赖来源顺序

1. SDK/sysroot 已有且版本适用的目标开发库。
2. 同一发行版的软件源开发包，提取到工作 sysroot，并保存包版本/校验和。
3. 使用同一 SDK 从源码交叉构建缺失或版本不合适的依赖。

不得混入任意第三方 SW64 库，仅凭“架构都是 sw64”就认为 ABI 兼容。不要用宿主库满足一次性 configure 探测。

工作 sysroot 采用单一、可冻结的合并目录或可版本化的 staging 镜像，避免多个 sysroot 叠加导致同名库选择不确定。不同 feature profile 用独立构建目录和依赖闭包。

### 6.2 pkg-config

使用运行于 x86 的 pkg-config 读取目标 `.pc` 文件：

- `PKG_CONFIG_SYSROOT_DIR` 指向工作 sysroot；
- `PKG_CONFIG_LIBDIR` 仅包含实际目标 lib/lib64/triple/share 的 pkgconfig 目录；
- 清理 `PKG_CONFIG_PATH`，不回退到宿主默认目录；
- 检查 `.pc` 内的绝对路径和 `--variable` 返回值，不能假设所有值都会自动加 sysroot；
- 配置失败应失败，不自动尝试宿主 pkg-config 搜索。

libxml 的 `xml2-config`、ICU 的配置脚本等也需要相同隔离；能使用准确的 target pkg-config 元数据时优先使用。

### 6.3 双份依赖

| 场景 | x86 构建端 | SW64 目标端 |
| --- | --- | --- |
| 词法/语法生成 | Flex、Bison、Perl/Python 脚本解释器 | 生成的 C 源码及其目标二进制 |
| 国际化 | msgfmt 等工具 | 目标库/消息文件 |
| ICU 等带数据生成器的库 | 同版本 build tools | 目标 ICU 库与匹配数据 |
| Protobuf 等代码生成 | 宿主 protoc/生成器 | 目标运行库 |
| PostgreSQL 扩展 | 可在 x86 执行的 pg_config 元数据代理 | SW64 PG 头文件、PGXS、libpq 和扩展 |

项目支持 `CC_FOR_BUILD`、`BUILD_CC` 或其他变量时按该项目的实际接口设置；不存在通用的“给所有包 export HOSTCC 就能完成交叉编译”的开关。

### 6.4 后续 CMake/Meson 包

依赖使用 CMake 时准备专用 toolchain file：定义系统、编译器、sysroot；program 搜索保留宿主，library/include/package 搜索限定目标根。涉及 try_run 的步骤提供有证据的目标结果，不能用关闭所有链接检查掩盖工具链错误。

依赖使用 Meson 时准备 cross file：区分 build_machine/host_machine，明确 binaries、sysroot 和是否需要 exe wrapper。没有模拟器时，无法执行的探测必须使用项目提供的 cross properties 或在真机获取；不把构建机架构谎报成目标架构。

首期 PostgreSQL 沿用仓库的 Autoconf/Make，不同时迁移构建系统。

## 7. PostgreSQL 构建流程

### 7.1 固定源码版本

首轮优先用已发布的固定版本源码包，并校验哈希；若业务使用私有分支，则固定 commit 和补丁集。使用 Git 源码时确保生成脚本所需的宿主工具版本正确。

本文源码核查以 PostgreSQL `REL_17_STABLE` 和 17 文档为例，不能据此声称其他主版本或私有分支使用完全相同选项。实施时选择业务实际版本，核对 `configure --help`、Makefile 及依赖最低版本。

### 7.2 功能 profile

| profile | 功能边界 | 用途 |
| --- | --- | --- |
| `bootstrap-minimal` | 关闭 ICU/readline/zlib；不启用 JIT、过程语言和额外认证库 | 最短编译、安装、运行闭环，不作为完整生产功能包 |
| `core` | zlib、OpenSSL、readline；按需求恢复 lz4/zstd、ICU | 首个正式候选包 |
| `extended` | XML、LDAP/GSS/PAM、systemd、过程语言等 | 逐项验证后发布 |

不直接复用 `pack_postgres.py` 目前所有 `--with-*` 默认参数。业务分支额外支持的 `libcurl/libnuma/liburing` 等参数单独核对，不能把现有参数列表套给任意上游 PostgreSQL 版本。

不要用禁用 spinlocks/atomics 作为默认移植办法；应先验证目标编译器的内建原子操作、所需 libatomic 和平台内存序。

### 7.3 configure 探测处理

显式同时设置 `--build` 和 `--host`，在 config.log 确认进入交叉模式。

对每个目标运行探测分类：

1. 可以只编译/链接确认：保留探测，使用交叉编译器。
2. 上游已提供合理 cross 分支：读取实现，验证其目标假设。
3. 必须知道运行结果：将 probe 编译为 SW64，在真机运行并回填经过版本化的 `config.site`/cache。
4. 可选功能且暂无可靠结果：在该 profile 明确不启用。

缓存 key、值、probe 源码/版本、真机结果和 ABI profile 关联保存。不能把 `ac_cv_*` 全设为 yes；不能跨 sysroot/CPU/源码版本复用旧 config.cache。

本次查看的 PostgreSQL 17 configure 有明确 cross 分支；并非每个 `AC_RUN_IFELSE` 都会阻塞。仍需展开其自定义 m4 宏检查具体运行探测。

### 7.4 时区处理

PostgreSQL 17 configure 在交叉编译且未使用系统 tzdata 时，会查找宿主可运行的 `zic`。

首版针对固定发行版，建议使用 `--with-system-tzdata=/usr/share/zoneinfo`，前提是目标机器确实安装兼容 tzdata。这里的路径是**目标运行时路径**，不能填写构建机 sysroot 路径。

若需要随包自带时区数据，提供经验证的 x86 zic，并固定对应数据版本，确认所选 PostgreSQL 的构建规则使用它，而不是执行刚编译出的 SW64 zic。

### 7.5 构建模板

以下仅是实施时使用的结构示例，不是已经验证的一键脚本。工具 wrapper、路径和 build triple 由前述 manifest 生成。

```sh
# 此处运行在 x86_64-linux 的 sw64-cross 环境。
# CC/CXX 等已经由受控 wrapper 指向 SDK，并固定 sysroot/CPU 参数。
export CONFIG_SITE="$PROFILE_DIR/config.site"

"$PG_SOURCE/configure" \
  --build="$BUILD_TRIPLE" \
  --host="$TARGET_TRIPLE" \
  --prefix="$TARGET_PREFIX" \
  --without-icu \
  --without-readline \
  --without-zlib \
  --with-system-tzdata=/usr/share/zoneinfo

make -j"$BUILD_JOBS"
make DESTDIR="$STAGING_DIR" install
```

首轮只构建默认 server/client 目标；需要 contrib 时再使用适用的 `world-bin`/`install-world-bin`，避免当前 `world` 把文档及全部可选模块带入首轮。

`TARGET_PREFIX` 是真机安装目录，例如约定的 `/opt/pgflow/postgresql-<major>`；`STAGING_DIR` 是构建机暂存路径。不得用构建工作目录作为最终 prefix，然后把绝对路径写入正式产物。

使用独立 out-of-tree build 目录。`make check` 不直接在 x86 上执行；测试另派发到目标环境。不要把未运行目标测试记作成功。

## 8. 运行包：首版依赖目标系统 glibc

### 8.1 推荐发布方式

首版限定一个发行版/CPU 基线，使用目标系统 loader 和 glibc，保留与该系统匹配的 PT_INTERP；固定安装前缀。

非系统库可选择声明目标软件包依赖，或放入包内私有 lib 目录；每个库在 manifest 中明确来源和版本。不做“只要名字像 libc 就忽略”的宽泛排除。

这与当前原生流水线复制 libc/loader、安装时重定位的模式不同。为交叉构建使用独立 packaging profile，不静默改变原有包的安装语义。

### 8.2 静态解析 ELF 依赖

交叉构建不能在 x86 上用普通 `ldd` 执行/查询 SW64 文件。新增离线解析路径：

1. 扫描所有目标 ELF，校验 class/endian/machine；零目标文件视为错误。
2. 读取 PT_INTERP、DT_NEEDED、DT_RPATH/DT_RUNPATH、SONAME、符号版本。
3. 在 staging、自有目标库、sysroot 中按明确规则定位依赖，递归构建闭包。
4. `$ORIGIN` 以当前 ELF 的目录解析；区分 RPATH 和 RUNPATH 的作用范围，不假装一个全局目录列表等价于 loader 的搜索语义。
5. sysroot 绝对路径/symlink 在目标根下解析；禁止回退到宿主 `/lib` `/usr/lib`。
6. 同 SONAME 存在多个不同文件时显式报冲突或按已锁定策略选择；保留 SONAME symlink。
7. 对允许外部依赖的系统库生成清单，核验目标机器确实提供兼容版本。

静态解析不覆盖 `dlopen`、NSS、OpenSSL provider、数据库扩展的全部运行依赖。对这类模块提供显式清单并进行真机功能测试。

### 8.3 RPATH 和 loader

宿主版 patchelf 可以修改目标 ELF，但必须先验证其 SW64 支持、段对齐和结果，不能因为工具运行于 x86 就认定支持所有 ELF。

采用私有库时可在构建后设置经过验证的 `$ORIGIN` 相对 RUNPATH；每个子目录中的 ELF 按实际位置生成。完整检查产物中不残留 `/nix/store`、SDK 或 staging 路径。不依赖只在构建时有效的 `-rpath-link` 解决运行时加载。

首版安装器只需目标系统的 shell 和文件操作工具，完成固定前缀安装及依赖检查，无需附带 x86 patchelf/file。

### 8.4 若必须支持当前“自带 libc + 任意安装目录”模式

这是独立增强项，成本明显更高，至少增加：

- 从**目标 ELF 的 PT_INTERP 和目标 sysroot**获取匹配 loader/libc，而非构建机 bash；
- 一致的 libc、loader、NSS、locale 和相关组件，检查许可证及最低内核；
- 安装阶段需要的工具必须在 SW64 上运行：交叉构建并验证目标 patchelf/file，或改用不需要这些工具的明确布局方案；
- 目标安装工具自身的启动依赖必须先能解析，不能依赖尚未修复的相对 interpreter，形成安装引导循环；
- 明确 PT_INTERP 没有 `$ORIGIN` 的动态展开语义；相对 interpreter 也不是天然相对可执行文件目录；
- 包内程序、扩展、过程语言运行时和 `dlopen` 组件的完整重定位测试。

不能把“把 SW64 libc.so 复制过来”当成跨发行版通用包已经完成。首版先用目标系统 ABI 更易验证。

## 9. 开发包和 PostgreSQL 扩展

### 9.1 三份产物分离

- runtime 包：目标服务器、客户端、动态库、share 文件。
- target development 包：同次构建的目标 headers（包括 pg_config.h）、PGXS/Makefile、开发库和目标配置信息。
- host build-tools 包：在 x86 上运行的元数据代理和必要的代码生成工具。

不得从 x86 PostgreSQL 安装取 `pg_config.h` 或 PGXS，搭配 SW64 libpq。也不运行目标 runtime 包的 `install.sh` 来准备宿主开发目录。

### 9.2 pg_config 处理

PGXS 会执行 `$(PG_CONFIG)` 查询路径、编译器和 flags；纯交叉模式不能直接执行 SW64 `pg_config`。

推荐提供 x86 可执行的 `pg_config` 元数据代理，数据来源于本次目标配置和 development 包：

- 支持所用扩展实际查询的 `--version`、`--includedir`、`--includedir-server`、`--libdir`、`--pkglibdir`、`--sharedir`、`--pgxs`、`--cc` 和 flags 等选项；未知选项失败。
- 头文件、库和 PGXS 路径指向构建机上的目标开发树；runtime 目录和安装目录策略另行保存。
- 不随意重用系统 x86 pg_config；`--configure` 等信息反映目标配置，而不是宿主构建。
- PGXS 中查询出的路径既可能用于查找文件，也可能用于安装；应检查当前版本 Makefile，在 install 时明确覆盖 bindir/pkglibdir/datadir 等到目标最终路径，再用 DESTDIR 暂存，防止把宿主 development 路径拼进安装包。
- 目标机器上运行原生 pg_config 后，与代理的语义信息对照；路径存在刻意映射的项目单独说明。

也可以构建专用 x86 pg_config 工具，但必须使用目标元数据，不能仅重编一个普通宿主版本就结束。

### 9.3 扩展构建

显式传入 target CC/CXX/AR 等和 host-side PG_CONFIG。逐个检查扩展是否：

- 运行 postgres/initdb/psql 或自建测试程序；
- 使用 `-march=native`、SIMD、汇编、平台特定原子实现；
- 通过配置脚本误引宿主库；
- 启用 LLVM bitcode/JIT 或语言运行时。

优先选择纯 C、依赖少的扩展建立通路；随后再做需要额外库的扩展。pgvector 等即使代码量小，也需核查 CPU 优化选项和浮点行为，不能默认所有扩展同等容易。

PostGIS 拆分 GEOS/PROJ/JSON-C 等核心和 GDAL/raster；各依赖的交叉构建和生成工具分别处理。数据库里的 `CREATE EXTENSION`、功能和回归全部在真机执行。

### 9.4 过程语言与其他生态

- PL/Python：宿主 Python 用于生成和构建脚本，目标 Python headers/libpython/sysconfig 用于目标链接，避免调用宿主解释器获取错误目标配置。
- PL/Perl：目标 Config/CORE/libperl 数据与宿主 Perl 构建工具区分，必要时补 cross-aware 配置逻辑。
- PL/Tcl：读取目标 tclConfig.sh，避免目标脚本引用宿主绝对路径。
- Go：需要实际支持 SW64 后端的工具链和 runtime，不能只设一个上游不认识的 GOARCH；CGo 额外使用目标 C 工具链。
- Java：普通字节码可在宿主生成，但 JNI 和目标 JDK 单独验证。
- Node.js/LLVM/JIT：独立移植和测试，不纳入首个 PostgreSQL 交叉包承诺。

## 10. pgflow 改造点

### 10.1 构建上下文建模

保留现有 `system` 作为产物平台字段，避免包名和旧调用语义漂移；新增明确区分：

- `build_system`：实际构建工具执行平台，首版 x86_64-linux；
- `build_mode`：native / cross，旧任务默认 native；
- `toolchain_profile`：SDK/sysroot/CPU/ABI manifest 标识；
- `feature_profile`：bootstrap-minimal / core / extended；
- `packaging_profile`：target-system / bundled-runtime；
- `target_prefix`：最终安装前缀。

工具路径、triple、loader、库目录来自经过验证的 profile，不继续增加大量容易组合出矛盾状态的自由字符串参数。`native` 模式保持现有 shell 选择；`cross` 模式选择 build_system 的 cross shell，产物名称仍使用目标 system。

### 10.2 文件级变更清单

| 位置 | 当前假设/行为 | cross 改造 |
| --- | --- | --- |
| `builders/flakes/flake.nix` | system 即原生包集架构 | x86_64 下新增 sw64-cross shell；不用添加假的 SW64 stdenv |
| `builders/flakes/derivations/` | 项目自定义包 | 拟新增固定 SDK 包装、必要宿主生成器，目标 sysroot 明确分离 |
| `builders/Dockerfile.builder-nix` | 预构建原生 shell | 增加 cross shell/SDK 准备；纯 cross 不增加 binfmt 前置 |
| `pipelines/common/pack.py` | 一个 system 决定环境和包名 | 区分 build/target；glibc 版本来自目标 manifest |
| `pack_c.copy_deps` | ldd、从 which bash 找 loader、复制宿主 locale | 新增 target ELF 解析策略；不从宿主取运行时 |
| `pack_c.copy_patchelf` | 打包 which patchelf/file 的程序 | target-system 模式不调用；bundled 模式用已验证 SW64 工具 |
| `pack_pgceco.nixenv/install_postgres` | PATH/LD_LIBRARY_PATH 加目标包，执行 install.sh | cross 下只解包 development 树，使用 host PG_CONFIG 代理 |
| `pipelines/pack_postgres.py` | 全功能 configure、make world、工作目录 prefix | build/host、profile、DESTDIR、独立 build 目录 |
| `pipelines/pack_pgext.py` | 原生 PGXS 运行和目标库环境 | 显式 toolchain/PG_CONFIG，构建与安装路径分离 |
| `scripts/copy_deps.sh`、`check_deps.sh` | uname/file/ldd | 保留 native 路径；cross 使用新目标 ELF 扫描器 |
| `scripts/set_interp.sh`、`set_rpath.sh` | 按 uname 选择架构 | 按 manifest 和实际 ELF；仅执行所选 packaging 策略 |
| `scripts/install.sh` | 带 patchelf 包重定位 | target-system 独立安装模式；bundled 后续增强 |
| `builders/README.md` | 多架构原生构建说明 | SDK 准备、功能矩阵、目标系统限制和验收方法 |

建议新增 `pipelines/common/cross.py` 和独立 ELF 审计工具作为实现落点，最终命名按实际代码结构确定。公共 native 脚本不因新增路线被一次性全量重写。

### 10.3 包名和版本

`getconf GNU_LIBC_VERSION` 反映宿主 glibc，不能用于目标包标签。使用 sysroot manifest 的目标 glibc，并同时记录最终 ELF 的 GLIBC/GLIBCXX 等版本需求。

包标识应区分 CPU/发行版 ABI profile；只写 `sw64-linux-glibc2.xx` 无法表达所有兼容要求。最终命名在接入时与现有消费者约定，完整身份始终保存在 manifest 中。

## 11. 验证体系

### 11.1 工具链门槛

交叉编译并在真机执行：C hello、C++ 异常、共享库/dlopen、pthread/TLS、32/64 位原子、浮点边界。确认 PT_INTERP、目标架构、CPU 基线和 libc 符号需求。

首轮在无 SW64 binfmt 的专用构建节点运行，及时暴露误执行目标程序。后续允许 QEMU 的任务单独标记；QEMU 只用于 probe/冒烟时不改变 build/host 语义。

### 11.2 宿主构建后的静态检查

- runtime 包所有 ELF 都属于目标 ABI，主机工具只存在于单独 host 工具制品。
- 没有 SDK/staging/Nix store 运行依赖；目标开发包中确需构建路径的内容单独处理和说明。
- 依赖闭包可解析，动态加载模块有清单，未发现静默忽略的目标文件。
- config.log 真实进入交叉模式，未把宿主探测结果误写入目标配置。
- 与 target profile 一致的功能列表、loader、CPU 标志和最小系统版本。

### 11.3 真机测试

部署到没有 SDK 和 Nix store 的干净目标环境，使用非 root 数据库账户：

1. 安装器、`postgres --version`、`initdb`、`pg_ctl`、`psql`。
2. schema/DML、事务、索引、排序、数值/浮点、prepared statements。
3. 所声明 profile 对应的 SSL、压缩、locale/ICU、扩展等。
4. PostgreSQL 回归、适用的 isolation 和 TAP 测试。
5. 并发写入/查询、共享内存和锁压力、受控崩溃恢复、备份还原。
6. 客户端 libpq 和一个简单扩展的加载执行。

回归工具和必要测试程序须为 SW64；构建机脚本可通过 SSH 调度真机，但不能把“x86 测试驱动连上 SW64 服务”误称为完整目标回归覆盖。为所选 PG 版本准备独立测试包（工具、SQL、expected、脚本和版本记录），不能只复制 runtime 后直接假设 `make check` 可运行。

按包 SHA-256 关联报告。仅交叉链接成功或 QEMU hello 成功，不满足发布门槛。

### 11.4 原有平台回归

新增 cross 参数的默认值不改变现有 native 行为；对修改过的共用 Python 逻辑及安装路径做针对性测试。只有修改公共 flake 依赖时才扩展相应架构构建，避免为独立 SDK shell 无必要地全矩阵重建。

## 12. 缓存、复现和持续集成

区分三类缓存：

- Nix 缓存：宿主 shell、SDK 包装和其他 Nix derivation 输出。
- 目标依赖缓存：sysroot 快照和源码交叉构建结果，按 SDK/sysroot/CPU/flags/patches 生成键。
- 应用制品：runtime/development/测试包和 manifest，按实际输入关联。

在 `nix develop` 里执行外部 make，并不会自动让 PostgreSQL 产物进入 Nix 构建缓存。首版使用现有流水线制品存储；后续若将应用包装为 derivation，需显式描述所有输入，并继续声明它是在 x86 上执行的交叉构建，而不是 SW64 原生 derivation。

所有下载在可控准备阶段完成，实际编译尽量断网。SDK 变化、sysroot 变化、探测 cache 变化或 feature profile 变化必须失效对应缓存。时间戳、归档顺序和 SOURCE_DATE_EPOCH 可逐步固定；通过两次独立构建比较后才报告字节级可重复性。

CI 顺序：材料校验 → 工具链验证 → 依赖准备 → PG 构建 → ELF 审计 → 打包 → 真机验收 → 发布。缓存命中仍须对最终候选包执行必要验收，发布状态明确区分“已构建”和“真机通过”。

## 13. 分阶段实施和工作量

| 阶段 | 交付物 | 通过条件 |
| --- | --- | --- |
| C0 基线确认 | SDK/sysroot/ABI manifest，源码与 feature 选择 | SDK 在 x86 可用，目标材料匹配，真机可验收 |
| C1 工具链闭环 | 固定 cross shell、wrapper、小程序测试包 | C/C++/动态库/线程/原子真机通过，无宿主库污染 |
| C2 PG 最小闭环 | bootstrap-minimal 包、静态审计和运行报告 | initdb、基本 SQL、最小回归通过 |
| C3 正式 core 包 | 必要依赖、core profile、安装器、target 开发包 | SSL/压缩等声明能力和完整候选验收通过 |
| C4 流水线集成 | build/target 上下文、cross 打包、制品和 CI | 干净节点可重复构建，旧 native 路径不回归 |
| C5 扩展通路 | pg_config 代理、PGXS 适配、简单扩展 | 同次目标开发包编译，真机创建扩展和测试通过 |
| C6 扩生态 | PostGIS、过程语言及其他按需模块 | 每项有独立能力、依赖和测试记录 |

在 SDK 完整且 PostgreSQL 版本已被平台方支持的前提下，C0–C2 可先安排约一周的验证窗口，C3–C4 按数周规划；这是用于安排验证的预算，不是工期承诺。SDK 无法使用、需要修 GCC 或重做 libc 时立即单列工具链工作，不在应用任务里无限消化。

C5/C6 按具体扩展另估；不以最小 PG 编译成功推断整个生态会同样顺利。

关键失败处理：

- 没有 x86-hosted SDK：先向厂商索取，或评估自建工具链成本。
- sysroot 缺开发依赖：补同版开发包，必要时交叉构建，不能借用宿主库。
- configure 运行探测阻塞：提取 probe 真机运行或按源码提供 cross 配置。
- 出现非法指令/并发错误：检查 CPU baseline、GCC 原子修复和 ABI，停止发布。
- 必须提供随包 libc/任意目录安装：升级为 bundled-runtime 独立工作包。

## 14. 实施完成的定义

首个可发布版本需同时满足：

- SDK、sysroot、PG 源码、补丁、profile 和工具链参数可追溯；
- 在 x86_64 Linux 完成编译和打包，无 SW64 模拟器作为必需构建依赖；
- 构建端和目标端工具/库无混用；
- 明确支持的目标系统范围和 feature 清单；
- 安装包及开发包均正确，真机回归/并发/恢复测试有记录；
- 旧有三个原生平台的受影响路径通过检查；
- 文档说明哪些功能未启用、哪些属于后续移植，不用空 shell 或跳过测试冒充支持。

## 15. 本轮核查证据

项目源码：

- `pipelines/common/pack.py:148–160` 使用宿主 getconf 构造 glibc 包名。
- 同文件 `copy_deps` 从 `which bash` 的 PT_INTERP 取 loader，并复制宿主 locale。
- 同文件 `copy_patchelf` 打包 `which patchelf`、`which file`。
- 同文件 `pack_pgceco.nixenv` 把 PostgreSQL 目录加入 PATH/LD_LIBRARY_PATH，`install_postgres` 在构建端执行下载包的 install.sh。
- `scripts/install.sh` 运行包内 patchelf/file，并按 uname 判断 ELF 架构。
- 其他 flake、PostgreSQL 和扩展流水线信息见关联研究文档。

上游依据：

- [PostgreSQL 17 构建文档](https://www.postgresql.org/docs/17/install-make.html)：build/install、DESTDIR 相关实现需与所选源码核对，world-bin、可选能力、时区路径和安装位置语义。
- [PostgreSQL 17 configure.ac](https://github.com/postgres/postgres/blob/REL_17_STABLE/configure.ac)：cross_compiling 分支、宿主 zic 查找、过程语言配置。
- [Makefile.global.in](https://github.com/postgres/postgres/blob/REL_17_STABLE/src/Makefile.global.in)：PGXS 执行 PG_CONFIG 取得目录。
- [pgxs.mk](https://github.com/postgres/postgres/blob/REL_17_STABLE/src/makefiles/pgxs.mk)：扩展构建接口。
- [pg_config.c](https://github.com/postgres/postgres/blob/REL_17_STABLE/src/bin/pg_config/pg_config.c)：元数据查询选项。
- [timezone/Makefile](https://github.com/postgres/postgres/blob/REL_17_STABLE/src/timezone/Makefile)：时区构建与安装路径。
- SW64 GCC/binutils/glibc 的公开补丁和固定 revision 见[前轮证据文档](../sw64-nix-support/research.md#7-证据索引)。

上游 stable 分支会变化；这些链接用于解释设计依据，实际实现必须锁定选定版本的不可变 commit 或源码 tarball 哈希。本次未持有平台 SDK，也未声称上述示例已运行通过。
