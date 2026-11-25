#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""自动化子域共享常量"""
from app.domain.automation.models.automation import ScheduleType


_EVENT_SCHEDULE_TYPES = (ScheduleType.WEBHOOK, ScheduleType.MCP_EVENT)
