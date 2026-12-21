#!/usr/bin/env python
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

"""工具 schema 英文描述目录

`@tool` 声明里的描述保持中文母版；本目录按工具名提供英文 function/参数描述，
由 ``BaseTool.get_tools(language)`` 在英文工作语言下覆盖。未登记的工具或参数
回退中文，保证新增工具不会因缺少翻译而不可用。

维护约定：新增/修改工具描述时必须同步本目录（门禁测试校验覆盖）。
"""
from typing import Any, Dict

TOOL_SCHEMA_EN: Dict[str, Dict[str, Any]] = {
    "list_drive_files": {
        "description": (
            "List folders and files in the current user's drive, optionally filtered by "
            "parent folder, favorites, or files shared with the user. Returns file id, name, "
            "type, and size."
        ),
        "parameters": {
            "parent_id": "Parent folder id; empty means the drive root",
            "filter": "Filter scope: all (default) / favorite / shared",
        },
    },
    "search_drive_files": {
        "description": (
            "Search file names and text content within the current user's visible drive. "
            "Use this before reading a file by id."
        ),
        "parameters": {
            "query": "Search query (keywords or a short phrase)",
            "limit": "Maximum number of results, default 20, max 100",
        },
    },
    "read_drive_file": {
        "description": (
            "Read the text content of a drive entry. PDF and Office files return extracted "
            "text; other binary files return metadata only. Long content is truncated."
        ),
        "parameters": {
            "file_id": "Drive entry id from list_drive_files or search_drive_files",
        },
    },
    "create_drive_file": {
        "description": (
            "Create a Markdown, HTML, or TXT file in the drive. If the name has no extension, "
            "one is appended based on the format. Returns the new file id."
        ),
        "parameters": {
            "name": "File name",
            "format": "File format: markdown (default) / html / text",
            "content": "Initial content, empty by default",
            "parent_id": "Parent folder id; empty means the drive root",
        },
    },
    "update_drive_file": {
        "description": (
            "Update the text content of a drive file. The user must first grant agent "
            "collaboration for this session and file in the drive UI, otherwise the update "
            "is rejected."
        ),
        "parameters": {
            "file_id": "Text file entry id",
            "content": "Complete new content",
        },
    },
    "call_remote_agent": {
        "description": "Call a remote agent with the given id and query to complete the requested task.",
        "parameters": {
            "id": "ID of the remote agent to call; see the structure returned by get_remote_agent_cards()",
            "query": "Task/request query to assign to the remote agent",
        },
    },
    "delegate_remote_agents": {
        "description": (
            "Delegate multiple independent subtasks to several remote agents in parallel "
            "(batch scheduling). Each task has its own timeout and error isolation, returning "
            "per-item results plus success/failure counts. Use only for independent subtasks; "
            "for dependent tasks call call_remote_agent serially one by one."
        ),
        "parameters": {
            "tasks": (
                "Delegation task list (max 10 items); each item is "
                "{agent_id: remote agent id, query: task query for that agent}"
            ),
        },
    },
    "get_remote_agent_cards": {
        "description": (
            "Get cards of agents that can be called remotely, including agent id, name, "
            "description, skills, and request endpoint."
        ),
        "parameters": {},
    },
    "browser_click": {
        "description": (
            "Click an element on the current page. Four locators are supported "
            "(priority: ref > text > index > coordinate): ref reference (accessibility-tree "
            "semantic reference, most stable and recommended), element text (semantic), index, "
            "or coordinates. Six-level fallback (normal click -> click after scroll -> force "
            "click -> coordinate click -> JS event dispatch -> visual fallback). If all five DOM "
            "strategies for ref/text fail, a multimodal LLM analyzes a screenshot to locate "
            "coordinates as the sixth fallback. Automatically detects interactivity "
            "(covered/hidden/disabled) and tries to remove blocking elements. Prefer ref "
            "(from browser_view's ref_map), then text for buttons/links/menus with visible text."
        ),
        "parameters": {
            "ref": (
                "(Optional, most recommended) Element reference from browser_view's ref_map "
                "(e.g. '@e1'). Accessibility-tree semantic reference is more stable than index "
                "and resists SPA re-render drift."
            ),
            "text": (
                "(Optional, recommended) Text of the element to click (e.g. button text "
                "'Submit', menu item 'Review products'). Locates by text semantics without "
                "relying on expiring indexes."
            ),
            "index": (
                "(Optional) Index of the element to click (from browser_view's "
                "interactive_elements). Use when the target has no clear text and no ref."
            ),
            "coordinate_x": "(Optional) X coordinate of the click position. Use only when ref, text, and index all fail.",
            "coordinate_y": "(Optional) Y coordinate of the click position. Must be provided together with coordinate_x.",
        },
    },
    "browser_console_exec": {
        "description": (
            "Run JavaScript in the browser console, only for debugging JS errors or JS "
            "operations browser_view cannot do. [Usage constraints] Avoid these cases "
            "(out-of-scope calls are budget-blocked): 1) extracting page text — browser_view's "
            "content field already contains the DOM text; exception: when browser_view returns "
            "content_truncated=true, console_exec may extract key truncated text (tables/dialogs); "
            "2) finding/locating elements — browser_view's interactive_elements already lists "
            "element indexes; 3) extracting dialog content — browser_view's page_state already "
            "contains pending_dialogs; 4) screenshots — browser_view's screenshot field already "
            "contains the page screenshot. Correct uses: debug JS runtime errors, perform DOM "
            "operations (e.g. style changes to trigger rendering), call page JS functions. "
            "Return values: use a return statement (e.g. 'return document.title' or "
            "'const links=document.querySelectorAll(\"a\"); return links.length'); the system "
            "wraps it in an arrow function. [Return value flow] The returned value is placed "
            "directly in this tool's result field; do not call browser_console_view to find it — "
            "console_view only shows console.log/warn/error output, not console_exec return "
            "values (LLMs often mistake this and call it repeatedly in vain). Per-session limit "
            "10 calls (adaptively raised to 20 on complex pages); beyond that use browser_view."
        ),
        "parameters": {
            "javascript": (
                "JavaScript code to run. Use a return statement to return a result "
                "(e.g. 'return document.title'); the system wraps it into a function automatically."
            ),
        },
    },
    "browser_console_view": {
        "description": (
            "View browser console output, only for debugging JS errors or reading console.log "
            "logs. [Usage constraints] Do not use it to get page content — use browser_view's "
            "content field for page text and interactive_elements for element info. Correct "
            "uses: inspect JS runtime errors, read console.log/console.error output, troubleshoot "
            "API call failures. [Scope] Only console.log/warn/error output is shown; "
            "browser_console_exec return values are not shown (they are in console_exec's result "
            "field, no need to view them here)."
        ),
        "parameters": {
            "max_lines": "(Optional) Maximum number of log lines to return.",
        },
    },
    "browser_input": {
        "description": (
            "Overwrite text in editable fields (input/textarea) on the current page. Three-level "
            "input strategy (fill -> keyboard typing -> JS assignment), compatible with common "
            "frontend framework interception. Locator priority: ref > text_locator > index > "
            "coordinate. Important: prefer browser_view's ref to locate the input (most precise); "
            "when using text_locator choose unique label text (e.g. 'Name'/'Email') and avoid "
            "generic placeholders (e.g. 'Please enter') that match multiple inputs and fill the "
            "wrong field."
        ),
        "parameters": {
            "text": "Full text to fill into the input",
            "press_enter": "Whether to press Enter after input",
            "ref": (
                "(Optional, most recommended) Element reference of the input from browser_view's "
                "ref_map (e.g. '@e3'). Accessibility-tree semantic reference, most stable."
            ),
            "text_locator": (
                "(Optional) Text label locating the input. Prefer unique label text "
                "(e.g. 'Name'/'Email'); avoid generic placeholders that match multiple inputs."
            ),
            "index": "(Optional) Index of the element to fill",
            "coordinate_x": "(Optional) X coordinate of the element to fill",
            "coordinate_y": "(Optional) Y coordinate of the element to fill",
        },
    },
    "browser_move_mouse": {
        "description": (
            "Move the mouse cursor to a specified position on the current browser page, "
            "simulating user mouse movement."
        ),
        "parameters": {
            "coordinate_x": "X coordinate of the target cursor position",
            "coordinate_y": "Y coordinate of the target cursor position",
        },
    },
    "browser_navigate": {
        "description": (
            "Navigate the browser to the given URL. Automatically waits for DOM stability, "
            "loading disappearance, and dismisses popups. Built-in 3 attempts; transient network "
            "jitter/timeouts are retried automatically, so no need to switch to browser_restart "
            "for occasional failures. Use when visiting a new page."
        ),
        "parameters": {
            "url": "Full URL to visit, including protocol prefix (e.g. https://)",
        },
    },
    "browser_network_requests": {
        "description": (
            "Get the captured XHR/fetch request list (SPA async communication signal). Use to "
            "judge whether async loading finished or to troubleshoot API errors. Only xhr/fetch "
            "requests are recorded (static resources like images/scripts are excluded). Optionally "
            "filter by URL substring; optionally clear logs after reading to avoid history noise."
        ),
        "parameters": {
            "max_entries": "(Optional) Maximum entries to return, default 20 (latest N in reverse chronological order).",
            "url_filter": "(Optional) URL substring filter; only requests containing it are returned. Useful for a specific API.",
            "clear": (
                "(Optional) Whether to clear logs after reading, default false. Pass true after "
                "troubleshooting to avoid old logs interfering with the next check."
            ),
        },
    },
    "browser_press_key": {
        "description": (
            "Simulate a key press on the current browser page, for specific keyboard operations. "
            "Supports key combos (e.g. Control+Enter)."
        ),
        "parameters": {
            "key": "Key name to simulate (e.g. Enter, Tab, ArrowUp); combos supported (e.g. Control+Enter)",
        },
    },
    "browser_respond_dialog": {
        "description": (
            "Respond to native JS dialogs (alert/confirm/prompt). When pending_dialogs from "
            "browser_view or browser_navigate is non-empty, use this tool to accept/cancel the "
            "specified dialog. alert only needs accept=True; confirm accept=True confirms, "
            "False cancels; prompt also needs prompt_text. Note: dialogs are auto-dismissed by "
            "default; use this tool only under must_respond policy or when actively overriding "
            "the response."
        ),
        "parameters": {
            "dialog_id": "ID of the dialog to respond to (from the id field in pending_dialogs, e.g. 'dialog_1')",
            "accept": (
                "Whether to accept the dialog. True = confirm (OK for confirm/prompt), "
                "False = cancel. For alert, pass True."
            ),
            "prompt_text": "(Optional) Input text for a prompt dialog. Required only when the dialog is a prompt and accept=True.",
        },
    },
    "browser_restart": {
        "description": (
            "Restart the browser instance and navigate to the given URL. Use only when the "
            "browser is stuck, the page object is unavailable, or browser_navigate still fails "
            "after 3 attempts. For normal navigation prefer browser_navigate (retries built in); "
            "frequent restarts reset session state and add overhead."
        ),
        "parameters": {
            "url": "Full URL to visit, including protocol prefix (e.g. https://)",
        },
    },
    "browser_scroll_down": {
        "description": "Scroll the current browser page down, to view content below or jump to the bottom.",
        "parameters": {
            "to_bottom": "(Optional) Scroll directly to the bottom instead of one screen down",
        },
    },
    "browser_scroll_to_text": {
        "description": (
            "Scroll to the element containing the given text. More precise than fixed-pixel "
            "scrolling: on long pages the target position is uncertain, and text-match scrolling "
            "lands in one try. Prefer this when the text label of the target area is known."
        ),
        "parameters": {
            "text": "Text of the target element to scroll to (partial match supported, e.g. 'Submit', 'Next', 'Contact us')",
        },
    },
    "browser_scroll_to_top": {
        "description": "Scroll directly to the top of the current browser page, to quickly return to the top.",
        "parameters": {},
    },
    "browser_scroll_up": {
        "description": "Scroll the browser page up, to view content above or return to the top.",
        "parameters": {
            "to_top": "(Optional) Scroll directly to the top instead of one screen up",
        },
    },
    "browser_select_option": {
        "description": (
            "Select an option from a dropdown element on the current browser page. Prefer the "
            "text parameter (more direct, fewer LLM reasoning steps); use the option index when "
            "text is absent."
        ),
        "parameters": {
            "index": "Index (serial number) of the dropdown element to operate",
            "text": "(Optional) Text of the option to select, e.g. 'Beijing' when the option shows 'Beijing'. Prefer this parameter.",
            "option": "(Optional) Index of the option to select, starting from 0 (the nth item in the dropdown). Use when text is absent.",
        },
    },
    "browser_view": {
        "description": (
            "View the DOM structure and interactive elements of the current browser page. Returns "
            "structured DOM content, an element index list (visibility first: all visible elements "
            "in the viewport, throttled offscreen elements), a ref map (@e1/@e2 semantic references, "
            "recommended for click/input, also visibility-ordered), page state (URL/title/scroll "
            "position/dialog detection/blocking element detection), an optional viewport screenshot "
            "(for multimodal LLM vision), the accessibility tree, pending native JS dialogs "
            "(pending_dialogs) and handled dialog history (dialog_history). Automatically removes "
            "blocking elements such as popups/cookie banners. When pending_dialogs is non-empty, "
            "call browser_respond_dialog to respond. Important: prefer elements visible in the "
            "viewport; for offscreen elements scroll them into view with scroll_down/scroll_up/"
            "scroll_to_text first, to avoid blind operations failing to locate them. Prefer this "
            "tool to understand page state. With include_diff=true, also returns the diff from the "
            "previous snapshot (added/removed/changed elements) to identify SPA re-render scope."
        ),
        "parameters": {
            "include_diff": (
                "(Optional) Whether to return the diff from the previous snapshot (SPA re-render "
                "detection). Pass true when re-viewing after actions to identify added/removed/"
                "changed elements; on first view or after navigation there is no previous snapshot, "
                "returning has_diff=false. Default false."
            ),
        },
    },
    "browser_wait": {
        "description": (
            "Wait for the given number of seconds, only for waiting after browser actions for DOM "
            "rendering/animations/network requests to finish. Do not use it to wait for non-browser "
            "tasks (e.g. MCP async tasks, file downloads, background processes); use "
            "shell_execute(sleep N) for those. After waiting it checks DOM stability and loading."
        ),
        "parameters": {
            "seconds": "(Optional) Seconds to wait, default 2",
        },
    },
    "browser_wait_for": {
        "description": (
            "Incremental wait: text appears / text disappears / selector visible. A precise signal "
            "for SPA async rendering, better than browser_wait's fixed delay. Returns as soon as "
            "any specified condition is met; returns failure on timeout. Typical cases: after a "
            "click wait for target text to confirm page switch, wait for a loading mask to "
            "disappear, wait for a specific element to be visible before acting."
        ),
        "parameters": {
            "text": "(Optional) Text to wait for. The condition is met once the text is visible.",
            "disappear_text": (
                "(Optional) Text to wait to disappear. Met once the element is hidden or removed; "
                "absence counts as disappeared. Often used for loading hints/masks."
            ),
            "selector": "(Optional) CSS selector to wait to be visible. Met once the element is visible.",
            "timeout": "(Optional) Timeout seconds, default 10. Returns failure on timeout.",
        },
    },
    "find_files": {
        "description": (
            "Find files by name pattern in the given directory. Use to locate files with a "
            "specific naming pattern. Do not scan system directories (/ /proc /sys /dev /etc "
            "/usr /var, etc.); search within workspace directories."
        ),
        "parameters": {
            "dir_path": "Absolute path of the directory to search (do not use system dirs such as / /proc /sys /dev /etc)",
            "glob_pattern": "File name pattern using glob wildcard syntax",
        },
    },
    "read_file": {
        "description": "Read file content. Use to inspect file contents, analyze logs, or read configuration files.",
        "parameters": {
            "filepath": "Absolute path of the file to read",
            "start_line": "(Optional) Start line, 0-based",
            "end_line": "(Optional) End line number, exclusive",
            "sudo": "(Optional) Whether to use sudo privileges",
            "max_length": "(Optional) Maximum content length to read, default 10000",
        },
    },
    "replace_in_file": {
        "description": (
            "Replace a specified string in a file. Use to update specific content or fix errors in code."
        ),
        "parameters": {
            "filepath": "Absolute path of the file to edit",
            "old_str": "The original string to be replaced",
            "new_str": "The new replacement string",
            "sudo": "(Optional) Whether to use sudo privileges",
        },
    },
    "search_in_file": {
        "description": "Search for matching text in file content. Use to find specific content or patterns in a file.",
        "parameters": {
            "filepath": "Absolute path of the file to search",
            "regex": "Regular expression pattern to match",
            "sudo": "(Optional) Whether to use sudo privileges",
        },
    },
    "view_image": {
        "description": (
            "View a local image file in the sandbox by injecting it into the vision context. Use "
            "to inspect generated/rendered image artifacts (document render pages/charts/"
            "screenshots/segmentation results) and correct based on the actual image, replacing "
            "the workaround of running a local HTTP server plus browser screenshots. Only raster "
            "images are accepted (png/jpg/jpeg/gif/bmp/webp); use read_file for text files."
        ),
        "parameters": {
            "filepath": "Absolute path of the image file in the sandbox",
        },
    },
    "write_file": {
        "description": (
            "Overwrite or append to a file. Use to create new files, append content, or modify existing files."
        ),
        "parameters": {
            "filepath": "Absolute path of the file to write",
            "content": "Text content to write",
            "append": "(Optional) Whether to use append mode",
            "leading_newline": "(Optional) Whether to add a leading newline at the start of the content",
            "trailing_newline": "(Optional) Whether to add a trailing newline at the end of the content",
            "sudo": "(Optional) Whether to use sudo privileges",
        },
    },
    "list_knowledge_bases": {
        "description": "Get the knowledge bases searchable by the current user, including id, name, and description.",
        "parameters": {},
    },
    "search_knowledge_base": {
        "description": (
            "Search the user's knowledge bases for content related to the query (keyword recall, "
            "Chinese/English supported); returns matching snippets and their knowledge base/document "
            "names. Search before answering questions about private documents."
        ),
        "parameters": {
            "query": "Search query text (keywords or a short phrase)",
            "top_k": "Maximum results to return, default 5, max 10",
        },
    },
    "local_file_search": {
        "description": (
            "Search files in the user's authorized local directories by file name (Chinese "
            "supported). Use when the user asks to find a file 'on my computer / in some folder'. "
            "If the first search returns nothing or stale results, rebuild the index with "
            "rebuild=true (slow first time, incremental afterwards); returns matched paths/sizes/"
            "modification times. Note: the index covers authorized directories only — when the "
            "user names a location outside them (e.g. Desktop/Downloads/WeChat folders), do not "
            "rely on this tool; use local_shell_execute to search there directly."
        ),
        "parameters": {
            "query": "Search term (file name keyword; enter Chinese directly)",
            "rebuild": "(Optional) Rebuild the index before searching (default false searches directly)",
        },
    },
    "local_list_dir": {
        "description": (
            "List files in a directory under the user's authorized local directories (name/size/"
            "modification time/is directory, max 200 entries). Use to inspect a local folder — "
            "more structured than shell dir/ls and requires no approval. The path must be inside "
            "authorized directories (see the [Execution environment update] hint)."
        ),
        "parameters": {
            "path": "Absolute directory path (must be inside authorized directories)",
        },
    },
    "local_open_app": {
        "description": (
            "Open an app installed on the user's machine (e.g. Feishu/WeChat/WeCom/DingTalk/QQ "
            "Music/browser). Use when the user asks to 'open XX app/software' — this is a "
            "whitelist-limited launcher that starts it in one call without searching install "
            "paths or requiring command approval. Supported aliases: feishu/lark/wechat/wxwork/"
            "dingtalk/qq/qqmusic/chrome/edge/explorer/notepad/calc; returns a friendly hint when "
            "not installed. Always prefer this tool to launch local apps; do not compose launch "
            "commands with local_shell_execute."
        ),
        "parameters": {
            "app": "App alias (lowercase, e.g. feishu/chrome/wechat)",
        },
    },
    "local_open_file": {
        "description": (
            "Open a local file with the system default program (PDF/images/Word pop up on the "
            "user's desktop). Use in desktop client sessions when the user asks to 'open/show me/"
            "deliver XX file' — this is local file delivery for desktop sessions (no OSS upload; "
            "the file is shown directly on the user's desktop). The path must be inside authorized "
            "directories (see the [Execution environment update] hint); opening goes through node "
            "approval (no prompt when the session chooses auto-execute)."
        ),
        "parameters": {
            "path": "Absolute file path (must be inside authorized directories)",
        },
    },
    "local_read_file": {
        "description": (
            "Read a text file under the user's authorized local directories (UTF-8, 32KB per file; "
            "binary/oversized files get a clear hint). Returns the first 4000 chars by default; "
            "longer files report total chars and a continuation offset — pass offset to read the "
            "next chunk instead of fetching everything at once. Use to inspect local config/code/"
            "documents with no approval."
        ),
        "parameters": {
            "path": "Absolute file path (must be inside authorized directories)",
            "offset": "(Optional) Start character position (0-based, default 0); pass the previous chunk's next_offset to continue",
            "max_chars": "(Optional) Maximum characters to return this time (default 4000, max 16000)",
        },
    },
    "local_shell_execute": {
        "description": (
            "Run Shell/command-line commands on the user's own machine. Use for operating local "
            "files, calling installed software, or accessing local hardware — capabilities the "
            "cloud sandbox lacks. Commands run on the user's desktop and may require local client "
            "confirmation; directories are limited to pre-authorized scopes (see the [Execution "
            "environment update] hint; the session may further restrict the workspace). Guardrails: "
            "1) no budget-free recursive full-disk traversal (dir /s, Get-ChildItem -Recurse on "
            "root drives, where /r on a drive) — full scans of network/large drives always time out "
            "and block later commands; 2) prefer local_file_search for file search, and shell "
            "search must target a specific directory; 3) scan commands must pass an explicit "
            "timeout (<=120s recommended) and run in directory slices; on timeout narrow the scope "
            "instead of retrying verbatim. Generic tasks (document generation/data processing/"
            "browser automation) should still use the cloud shell_execute; use this tool only for "
            "local-specific tasks."
        ),
        "parameters": {
            "command": "Command to run (inside the user's authorized directories; cmd/PowerShell syntax supported)",
            "exec_dir": "(Optional) Working directory (must be inside authorized directories); defaults to the user's default authorized directory",
            "timeout": "(Optional) Timeout seconds, default 300",
        },
    },
    "local_upload_file": {
        "description": (
            "Upload a local file as a session attachment (downloadable from the session file list). "
            "Use when the user asks to 'send me XX file / deliver / upload / post it to the "
            "session' — files in authorized directories become official session deliverables once "
            "uploaded. Limit 6MB (over-limit gets a clear hint); the path must be inside authorized "
            "directories (this session's workspace). The tool only reads the source; for large "
            "files or whole directories, explain to the user and use local operations instead."
        ),
        "parameters": {
            "path": "Absolute local file path (must be inside authorized directories)",
        },
    },
    "local_write_file": {
        "description": (
            "Write a file inside the user's authorized local directories (UTF-8 text, 512KB limit, "
            "overwrite, parent directory must exist). Use to create/update local text files "
            "(notes/scripts/config). Writes go through node approval (no prompt when the session "
            "chooses auto-execute)."
        ),
        "parameters": {
            "path": "Absolute target file path (parent directory must be authorized and exist)",
            "content": "Full file content (UTF-8 text)",
        },
    },
    "message_ask_user": {
        "description": (
            "Ask the user a question and wait for a reply. Use only when the task cannot continue "
            "without an answer (e.g. missing key parameters, high-risk operation confirmation, "
            "credentials). The question text must contain an explicit question (e.g. 'Which format "
            "would you like?'). Never use for: 1) progress or completion notifications (use "
            "message_notify_user); 2) declarative text (e.g. 'Done with xxx' will deadlock the "
            "session); 3) tasks you can complete yourself (introduction, factual answers, summaries) "
            "— return the result JSON directly instead."
        ),
        "parameters": {
            "text": "Question text shown to the user; must contain an explicit question",
            "options": (
                "(Optional) When the question has a limited set of reasonable answers, provide "
                "2-4 short candidates for one-click selection; users can still reply with a "
                "custom answer"
            ),
            "attachments": "(Optional) Files or references related to the question",
            "suggest_user_takeover": "(Optional) Operations suggested for the user to take over (e.g. completing something manually in the browser).",
        },
    },
    "message_notify_user": {
        "description": (
            "Send a notification to the user without requiring a reply. Use for: acknowledging "
            "receipt, progress updates, reporting completion (e.g. 'Data cleaning done'), or "
            "explaining a change of approach. Declarative notifications must use this tool instead "
            "of message_ask_user."
        ),
        "parameters": {
            "text": "Message text shown to the user",
        },
    },
    "recall_tool_result": {
        "description": (
            "Read back the full text of a previously archived oversized tool result (layered "
            "context: large results keep only a handle + summary; use this tool by handle when "
            "full content is needed). Use when a tool message contains a "
            "'[Full result archived ... handle=spill-xxxx]' reference and the current step depends "
            "on the full data (item-by-item verification/exact excerpts/continued parsing). If the "
            "handle is unknown, call without arguments to list available handles; pass "
            "include_chain=true to trace adjacent archived results along the Thread chain."
        ),
        "parameters": {
            "handle": "(Optional) Archive handle like spill-0003-shell_execute; omit to list all available handles",
            "start_line": "(Optional) Start line (1-based), default 1; for reading large files in chunks",
            "end_line": "(Optional) End line (inclusive), default start line + 200",
            "include_chain": "(Optional) Whether to return handle/summary metadata for adjacent archives in the same session along the Thread chain, default false",
        },
    },
    "search_web": {
        "description": (
            "Web search engine tool. Use for real-time information (e.g. breaking news, weather), "
            "content not covered by internal knowledge bases, or fact checking. Returns relevant "
            "page summaries and links. Pass fetch_content=true to also fetch page bodies server-side "
            "(no browser needed). Query supports search syntax: site: for a site, lang:zh for "
            "language, after:2026-01-01 for date, combinable."
        ),
        "parameters": {
            "query": (
                "Search engine query string. Rules: 1) use the same language as the user's message; "
                "2) extract only 2-4 core keywords separated by spaces, never more than 4; "
                "3) do not use full natural-language questions. Examples: 'what's the weather in "
                "Beijing today' -> 'Beijing weather'; 'best AI tools 2026' -> 'best AI tools 2026'."
            ),
            "date_range": (
                "(Optional) Time range filter. Required when the user asks about time-sensitive "
                "news/events (e.g. 'yesterday', 'last week'). Default 'all'."
            ),
            "fetch_content": (
                "(Optional, recommended for full text) Whether to also fetch page bodies for the "
                "top results. Pass true when quoting original content or checking details — one "
                "call returns summaries + bodies; keep false when only leads are needed. Default false."
            ),
        },
    },
    "search_sessions": {
        "description": (
            "Search message content in the current user's past sessions (full-text). Use when the "
            "user mentions history ('before/last time/we did...') and the current context lacks "
            "details, to recall approaches, conclusions, or deliverable descriptions. Only "
            "independent sessions are searched: the source session, sibling forks, and derived "
            "child sessions in the same fork branch are isolated and never returned. Returns "
            "relevance-ranked hits (session title/role/time/summary); when full context is needed, "
            "suggest the user open that session."
        ),
        "parameters": {
            "query": "Search keywords or question description (enter Chinese directly; the server tokenizes)",
            "top_k": "(Optional) Number of results, default 5, max 10",
            "include_current": (
                "(Optional) Whether to include the current session itself, default false "
                "(it is already in context); other sessions in the same branch stay isolated"
            ),
        },
    },
    "shell_execute": {
        "description": (
            "Run commands in the specified Shell session. Use for running code, installing "
            "dependencies, or file management. Default command timeout 300s (auto-terminated); "
            "customize with the timeout parameter (max 600s). Supports async_mode=true: returns a "
            "task_id immediately and wait later via task_wait, avoiding long blocking that hurts "
            "planning of later steps. session_id and exec_dir are optional; omit them to create a "
            "session automatically with the default working directory."
        ),
        "parameters": {
            "session_id": "(Optional) Unique identifier of the target Shell session; omit to create a new session",
            "exec_dir": "(Optional) Working directory for the command (absolute path); defaults to /home/ubuntu",
            "command": (
                "Shell command to run. Combine multiple commands with && or heredoc; for repetitive "
                "batch operations (e.g. writing multiple worksheets), merge into one call (loop in a "
                "Python script) to save tokens."
            ),
            "timeout": (
                "Command timeout in seconds; the process is terminated on timeout. Default 300, max "
                "600. Increase for known long-running commands (compilation, large downloads)."
            ),
            "async_mode": (
                "(Optional) Whether to run asynchronously, default false (blocking). When true, "
                "returns a task_id immediately and wait via task_wait. Suitable for long commands "
                "(>30s), letting the LLM plan later steps while waiting."
            ),
        },
    },
    "shell_kill_process": {
        "description": (
            "Terminate the running process in the specified Shell session. Use to stop long-running "
            "processes or handle stuck commands."
        ),
        "parameters": {
            "session_id": "Unique identifier of the target Shell session",
        },
    },
    "shell_read_output": {
        "description": (
            "View the content of the specified Shell session. Use to check command results or monitor output."
        ),
        "parameters": {
            "session_id": "Unique identifier of the target Shell session",
        },
    },
    "shell_wait_process": {
        "description": (
            "Wait for the running process in the specified Shell session to return. Use after "
            "running long commands."
        ),
        "parameters": {
            "session_id": "Unique identifier of the target Shell session",
            "seconds": "Optional parameter, wait duration in seconds",
        },
    },
    "shell_write_input": {
        "description": (
            "Write input to the running process in the specified Shell session. Use to respond to "
            "interactive command prompts."
        ),
        "parameters": {
            "session_id": "Unique identifier of the target Shell session",
            "input_text": "Input content to write to the process",
            "press_enter": "Whether to press Enter after input",
        },
    },
    "task_cancel": {
        "description": (
            "Cancel an async task (task_id returned by shell_execute async_mode=true or an MCP tool "
            "mcp_* async_mode=true). Use when a task seems stuck (multiple task_wait timeouts with "
            "no artifact progress) or its result is no longer needed. After cancelling, a waiting "
            "task_wait immediately receives a 'task cancelled' result. Note: for MCP async tasks "
            "only the local wait and callback registration are cancelled; remote execution is not "
            "terminated."
        ),
        "parameters": {
            "task_id": "Unique identifier of the async task (the original task_id returned at start, e.g. 'shell_xxx' or 'mcp_xxx')",
        },
    },
    "get_skill_guide": {
        "description": (
            "Get the detailed operation guide (SKILL.md body) of a skill. Call only when concrete "
            "steps are needed."
        ),
        "parameters": {
            "skill_name": "Skill name, e.g. pdf, docx, xlsx, pptx",
        },
    },
    "list_skills": {
        "description": (
            "List all available professional skills. Call only when you need to understand the "
            "system's full capabilities; do not call it at the start of every task."
        ),
        "parameters": {},
    },
    "match_skills": {
        "description": (
            "Match the most relevant skills to a task description, returning scores and reasons. "
            "Call when unsure which skill to use."
        ),
        "parameters": {
            "query": "Task description or query used to match skills",
            "top_n": "Maximum number of matches to return, default 3",
        },
    },
    "skill_save": {
        "description": (
            "Save a reusable task method as a skill that works across sessions. Use when the user "
            "explicitly asks to capture a method, or a recurring task type was completed and its "
            "approach is worth reusing (e.g. fixed-format report generation, steps for a specific "
            "system). content must be a complete operation guide (Markdown with steps/commands/"
            "notes) that later sessions can load by name."
        ),
        "parameters": {
            "name": "Skill name (lowercase letters/digits/hyphens, <=64 chars, e.g. monthly-report-gen)",
            "description": "One-line description (<=60 chars) of when to use the skill, used for routing",
            "content": "Skill body (Markdown guide: goal/prerequisites/steps/notes)",
        },
    },
    "task_wait": {
        "description": (
            "Wait for an async task to finish and return its result. Use for background commands "
            "started by shell_execute(async_mode=true), MCP async tasks started by MCP tools "
            "(mcp_* async_mode=true), etc. The call blocks until completion or timeout without "
            "consuming LLM tokens. Default timeout 240s, max 240s."
        ),
        "parameters": {
            "task_id": (
                "Unique identifier of the async task (returned by shell_execute async_mode=true or "
                "an MCP tool mcp_* async_mode=true, e.g. 'shell_xxx' or 'mcp_xxx')"
            ),
            "timeout": (
                "(Optional) Wait timeout in seconds, default 240, max 240. On timeout it returns an "
                "unfinished status; call task_wait again to keep waiting."
            ),
        },
    },
    "memory_save": {
        "description": (
            "Save the user's stable preferences, important facts, or long-term project background "
            "as long-term memory that works across sessions. Use when the user explicitly asks to "
            "remember something, or when stable personal preferences appear (e.g. 'I like concise "
            "replies', 'our company uses XX system'). Only save stable, reusable information; do "
            "not save temporary context from a single task."
        ),
        "parameters": {
            "content": "Memory content (one normalized statement, e.g. 'The user prefers concise replies in Chinese')",
            "category": "(Optional) Category: preference, fact, or project; default fact",
        },
    },
    "memory_search": {
        "description": (
            "Search the current user's long-term memory (preferences/facts/project background, "
            "full-text). Use when you need to confirm existing preferences or background not "
            "provided in the current context, before executing the task, to align with the user's "
            "habits."
        ),
        "parameters": {
            "query": "Search keywords or description (enter Chinese directly; the server tokenizes)",
            "top_k": "(Optional) Number of results, default 5, max 10",
        },
    },
    "delegate_workers": {
        "description": (
            "Delegate multiple independent subtasks to local Worker sessions in parallel (batch "
            "scheduling). Each Worker completes its subtask in an isolated session (separate "
            "sandbox/tool budget/event stream); results return per-item summaries and deliverable "
            "lists (auto-copied into the main session sandbox). Scope (important): only for "
            "parallelizable heavy subtasks taking about 1 minute or more each (deep research/large "
            "file generation/complex analysis) — E2E tests show Worker startup overhead exceeds the "
            "task itself for light tasks (simple file writes), so do those in the current session. "
            "Only for independent subtasks; split dependent tasks into serial steps. Each subtask "
            "instruction must be fully self-contained (Workers cannot see the main session context)."
        ),
        "parameters": {
            "tasks": (
                "Delegation task list (max 5 items); each item is "
                "{instruction: the full self-contained task for the Worker (goal/format/deliverable "
                "requirements), role: optional role (e.g. research/review); when a group Bot matches, "
                "the task is executed by that Bot}"
            ),
        },
    },
}
