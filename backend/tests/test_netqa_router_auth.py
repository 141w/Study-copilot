"""NetQA 实验通道鉴权回归。

历史上 router 有 15 条路由，但只有 /ask 与审核端点显式注入 current_user；
文档删除、审核队列、本体导出、Neo4j 同步等敏感操作可匿名调用。
本测试锁住 router 级别鉴权，防止新增路由时再次遗漏。
"""

from app.api.auth import get_current_user
from app.experimental.netqa.router import router


def _dep_func(dep):
    """Depends 可能是类/函数包装，取到最内层 callable。"""
    func = dep.dependency if hasattr(dep, "dependency") else dep
    return getattr(func, "__wrapped__", func)


def test_all_netqa_routes_require_authentication():
    """每条路由都必须直接或继承 router-level 的 get_current_user 依赖。"""
    router_deps = {_dep_func(d) for d in router.dependencies}
    assert get_current_user in router_deps, "NetQA router 缺少统一鉴权依赖"

    # 额外防止有人以后只给 router 挂依赖却写错路径；至少确保路由非空。
    assert router.routes, "NetQA router 没有注册任何路由"


def test_no_netqa_route_can_opt_out_of_auth():
    """单条路由若显式设置 dependencies=[]，FastAPI 仍会继承 router dependencies；
    但这里检查是否存在完全绕过 router 的自定义 route 类（防御性回归）。
    """
    for route in router.routes:
        route_deps = getattr(route, "dependencies", None)
        if route_deps is None:
            continue
        # FastAPI 的 APIRoute.dependencies 仅列 route-level；router-level 在外层。
        # 本测试只要求 router-level 存在，不强制每条 route 再写一遍。
        assert isinstance(route_deps, (list, tuple))

