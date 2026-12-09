"""
公共脚本。
"""

from shlex import quote
from pathlib import PurePosixPath

from xflow.framework.scripts import Scripts as BaseScripts
from xflow.framework.ssh import CommandResult


def _join_colon(items: list[str] | tuple[str, ...]) -> str:
    """
    使用冒号连接参数，并转义条目内部的冒号。
    """
    return ':'.join(item.replace('\\', '\\\\').replace(':', '\\:')
                    for item in items)


class Scripts(BaseScripts):
    """
    打包流程使用的项目脚本。
    """
    DEPS = {
        'copy_deps.sh': ['common/elf.sh'],
        'check_deps.sh': ['common/elf.sh'],
        'set_rpath.sh': ['common/elf.sh'],
        'set_interp.sh': ['common/elf.sh'],
    }

    def copy_deps(
        self,
        elfdir: str | PurePosixPath,
        destdir: str | PurePosixPath,
        excludedirs: str | None = None
    ) -> CommandResult:
        """
        把 `elfdir` 目录中的所有 elf 文件的依赖库拷贝到 `destdir` 中。

        :param elfdir: elf 文件目录。
        :param destdir: 依赖库拷贝的目的目录。
        :param excludedirs: 拷贝前需要判断是否已存在 so 的目录列表。
        :return: 脚本输出。
        """
        argstr = f'{quote(str(elfdir))} {quote(str(destdir))}'
        if excludedirs:
            argstr += f' {quote(excludedirs)}'
        return self.__exec('copy_deps.sh', argstr=argstr)

    def check_deps(
        self,
        elfdir: str | PurePosixPath,
        ldpaths: str | None = None
    ) -> CommandResult:
        """
        检查 `elfdir` 目录中的所有 elf 文件的依赖库是否都能找到。

        :param elfdir: elf 文件目录。
        :param ldpaths: 添加到 LD_LIBRARY_PATH 环境变量的路径。
        :return: 脚本输出。
        """
        envs = {'LD_LIBRARY_PATH': ldpaths} if ldpaths is not None else None
        return self.__exec('check_deps.sh',
                           argstr=quote(str(elfdir)),
                           envs=envs)

    def set_rpath(
        self,
        elfdir: str | PurePosixPath,
        libdirs: str | PurePosixPath
    ) -> CommandResult:
        """
        把 `elfdir` 目录中的所有 elf 文件的 RPATH 设置为相对依赖库路径。

        :param elfdir: elf 文件目录。
        :param libdirs: 依赖库目录列表（以`:`分割）。
        :return: 脚本输出。
        """
        return self.__exec('set_rpath.sh',
                           argstr=f'{quote(str(elfdir))} {quote(str(libdirs))}')

    def set_interp(
        self,
        elfdir: str | PurePosixPath,
        interp: str | PurePosixPath
    ) -> CommandResult:
        """
        把 `elfdir` 目录中的所有 elf 可执行文件的动态链接解释器设置为 `interp`。

        :param elfdir: elf 文件目录。
        :param interp: 动态链接解释器路径。
        :return: 脚本输出。
        """
        return self.__exec('set_interp.sh',
                           argstr=f'{quote(str(elfdir))} {quote(str(interp))}')

    def wrap_envs(
        self,
        topdir: str | PurePosixPath,
        bindir: str | PurePosixPath,
        envs: list[str] | tuple[str, ...]
    ) -> CommandResult:
        """
        隐藏 topdir 下的 bin 目录，并为其中全部程序创建环境变量 wrapper。

        :param topdir: wrapper 中 TOPDIR 对应的目标根目录。
        :param bindir: 需要整体 wrap 的 bin 目录，相对 topdir。
        :param envs: 写入 wrapper 的内部可信 shell 模板，格式为 NAME=VALUE；
            VALUE 会在 wrapper 运行时展开 $TOPDIR、$PATH 等变量，调用方不得传入
            未校验的外部或用户输入。
        :return: 脚本输出。
        """
        argstr = ' '.join(quote(item) for item in
                          (str(topdir), str(bindir), _join_colon(envs)))
        return self.__exec('wrap_envs.sh', argstr=argstr)

    def copy_python(self, destdir: str | PurePosixPath) -> CommandResult:
        """
        把构建环境的 Python 标准库拷贝到 `destdir`。

        :param destdir: Python 标准库目标目录。
        :return: 脚本输出。
        """
        return self.__exec('copy_python.sh', argstr=quote(str(destdir)))

    def copy_perl(self, destdir: str | PurePosixPath) -> CommandResult:
        """
        把构建环境的 Perl 库目录拷贝到 `destdir`。

        :param destdir: Perl 库目标目录。
        :return: 脚本输出。
        """
        return self.__exec('copy_perl.sh', argstr=quote(str(destdir)))

    def copy_tcl(self, destdir: str | PurePosixPath) -> CommandResult:
        """
        把构建环境的 Tcl 库目录拷贝到 `destdir`。

        :param destdir: Tcl 库目标目录。
        :return: 脚本输出。
        """
        return self.__exec('copy_tcl.sh', argstr=quote(str(destdir)))
