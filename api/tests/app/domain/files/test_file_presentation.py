# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""文件展示策略: 显式交付物豁免 workspace 路径前缀过滤"""
from app.domain.files.models.file import File
from app.domain.files.services.presentation import FilePresentationService
from app.domain.sessions.models.event import MessageEvent
from app.domain.sessions.models.session import Session


def _session_with_attachments(paths: list[str]) -> Session:
    attachments = [File(filename=p.rsplit("/", 1)[-1], filepath=p) for p in paths]
    return Session(
        events=[MessageEvent(message="done", is_final=True, attachments=attachments)]
    )


def test_extract_delivered_paths_keeps_workspace_markdown_but_drops_process_files() -> None:
    """显式交付的workspace md保留,日志/脚本仍按过程文件剔除"""
    service = FilePresentationService()
    session = _session_with_attachments(
        [
            "/home/ubuntu/workspace/vps_research_notes.md",
            "/tmp/run.log",
            "/tmp/analysis.py",
        ]
    )

    delivered = service.extract_delivered_file_paths(session)

    assert delivered == {"/home/ubuntu/workspace/vps_research_notes.md"}


def test_extract_delivered_paths_unions_all_rounds() -> None:
    """任务级文件清单跨轮取并集,前几轮交付物不因后续轮次覆盖而丢失"""
    service = FilePresentationService()
    round1 = MessageEvent(
        message="round 1",
        is_final=True,
        attachments=[
            File(
                filename="vps_research_notes.md",
                filepath="/home/ubuntu/workspace/vps_research_notes.md",
            )
        ],
    )
    round2 = MessageEvent(
        message="round 2",
        is_final=True,
        attachments=[File(filename="guide.html", filepath="/home/ubuntu/guide.html")],
    )

    delivered = service.extract_delivered_file_paths(Session(events=[round1, round2]))

    assert delivered == {
        "/home/ubuntu/workspace/vps_research_notes.md",
        "/home/ubuntu/guide.html",
    }


def test_present_files_shows_declared_workspace_markdown() -> None:
    """最终答案声明的workspace md进入交付列表,与根目录交付物一同展示"""
    service = FilePresentationService()
    notes = File(
        filename="vps_research_notes.md",
        filepath="/home/ubuntu/workspace/vps_research_notes.md",
        size=1024,
    )
    report = File(
        filename="report.html",
        filepath="/home/ubuntu/report.html",
        size=2048,
    )
    session = Session(
        events=[MessageEvent(message="done", is_final=True, attachments=[notes])],
        files=[notes, report],
    )

    presented = service.present_files(session, session.files)

    assert {f.filename for f in presented} == {"vps_research_notes.md", "report.html"}
    assert presented[0].filename == "vps_research_notes.md"
