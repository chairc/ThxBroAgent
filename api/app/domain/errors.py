#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""领域通用异常

定义跨层共享的业务异常基类与通用失败类型，供领域、基础设施实现与应用层
共同引用；由接口层统一映射为 `{code, msg, data}` 响应体，`str(e)` 恒返回
用户可读原因。
"""


class DomainError(Exception):
    """领域业务异常基类

    Attributes:
        code: 业务错误码
        status_code: HTTP 状态码
        msg: 用户可读错误信息
    """

    def __init__(
            self,
            msg: str,
            code: int = 500,
            status_code: int = 500,
    ) -> None:
        """初始化领域异常

        Args:
            msg: 用户可读错误信息
            code: 业务错误码
            status_code: HTTP 状态码
        """
        self.code = code
        self.status_code = status_code
        self.msg = msg
        super().__init__(msg)


class NotFoundError(DomainError):
    """资源未找到错误"""

    def __init__(self, msg: str = "资源未找到，请核实后重试") -> None:
        super().__init__(msg=msg, code=404, status_code=404)


class ValidationError(DomainError):
    """数据校验错误"""

    def __init__(self, msg: str = "请求参数数据校验错误，请核实后重试") -> None:
        super().__init__(msg=msg, code=422, status_code=422)


class ConflictError(DomainError):
    """资源冲突错误（唯一约束或状态互斥）"""

    def __init__(self, msg: str = "资源冲突，请核实后重试") -> None:
        super().__init__(msg=msg, code=409, status_code=409)



class ServerRequestsError(DomainError):
    """服务器异常错误"""

    def __init__(self, msg: str = "服务器出现异常请稍后重试") -> None:
        super().__init__(msg=msg, code=500, status_code=500)
