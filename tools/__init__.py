"""工具包: 导入即完成注册。新增工具模块后在此加一行 import。"""

from tools import coding, filesystem, memory, organizer, planner, scheduler, shell  # noqa: F401

try:
    from tools import computer  # noqa: F401  电脑控制 (可选依赖)
except ImportError:
    pass  # 未安装 requirements-computer.txt 时跳过, 不影响基础功能

try:
    from tools import quant  # noqa: F401  量化 (可选依赖 akshare/pandas)
except ImportError:
    pass  # 未安装 requirements-quant.txt 时跳过

from tools.base import REGISTRY

__all__ = ["REGISTRY"]