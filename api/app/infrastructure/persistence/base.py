#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""SQLAlchemy 声明基类。

提供统一的 Base 与通用列/命名约定，供各业务域 ORM 模型继承。
"""
from sqlalchemy.orm import declarative_base

# 定义基础ORM类，让所有模型都继承这个类
Base = declarative_base()
