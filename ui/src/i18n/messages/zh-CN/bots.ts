// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

/**
 * Bot 群聊与入站协议文案(zh-CN 译文)
 */
export const bots = {
  'bots.inbound.title': '{name} · 入站协议',
  'bots.inbound.description':
    '外部系统通过 A2A 协议调用该 Bot。入站通道由部署开关 A2A_INBOUND_MODE 控制，关闭时下列地址统一返回 404。',
  'bots.inbound.noManageable':
    '你没有可管理的 Bot。入站凭证只对 Bot 所有者或平台管理员开放；可用 Bot 仍可在「群聊」页签中参与协作。',
  'bots.inbound.refresh': '刷新凭证',
  'bots.inbound.loadFailed': '加载凭证失败',
  'bots.inbound.loading': '加载凭证中...',
  'bots.inbound.loadError': '凭证加载失败：{error}',
  'bots.inbound.copied': '已复制',
  'bots.inbound.copyFailed': '复制失败，请手动选择文本复制',
  'bots.inbound.copy': '复制',
  'bots.inbound.copyUrl': '复制地址',
  'bots.inbound.urlUnavailable': '地址不可用',
  'bots.inbound.urlCopied': '地址已复制',
  'bots.inbound.section.endpoints': '对外地址',
  'bots.inbound.endpoint.send': '提交任务',
  'bots.inbound.endpoint.poll': '轮询任务',
  'bots.inbound.section.credentials': '凭证状态',
  'bots.inbound.namePlaceholder': '凭证名称（可选）',
  'bots.inbound.issue': '下发凭证',
  'bots.inbound.issueFailed': '下发凭证失败',
  'bots.inbound.issuedOnce': '凭证已下发，只显示这一次',
  'bots.inbound.secretHint': '关闭提示后无法再次查看；丢失请吊销后重新下发。',
  'bots.inbound.empty': '尚未下发凭证。下发后把 key_id.secret 作为 Bearer 令牌使用。',
  'bots.inbound.status.active': '有效',
  'bots.inbound.status.revoked': '已吊销',
  'bots.inbound.unnamed': '未命名',
  'bots.inbound.lastUsed': '最近使用：{time}',
  'bots.inbound.createdAt': '创建：{time}',
  'bots.inbound.revoke': '吊销',
  'bots.inbound.revoked': '凭证已吊销',
  'bots.inbound.revokeFailed': '吊销凭证失败',
  'bots.inbound.tryAgainLater': '请稍后重试',
  'bots.inbound.section.examples': '调用示例',
  'bots.inbound.examplesHint':
    '示例按上方当前选择的凭证类型生成。Bearer：Authorization: Bearer {token}； API Key：X-API-Key: {token}； HMAC：X-A2A-Key-Id / X-A2A-Signature / X-A2A-Timestamp（签名串 timestamp.METHOD.path.sha256(body)，密钥为 sha256(secret)）。',
  'bots.inbound.pollLabel': '轮询任务：',
  'bots.inbound.exampleMessage': '你好',
  'bots.inbound.exampleTaskId': '<message/send 返回的 task.id>',
  'bots.page.tabAria': 'Bot 能力',
  'bots.page.tab.group': '群聊',
  'bots.page.tab.inbound': '入站协议',
  'bots.page.refreshing': '刷新中',
  'bots.page.refresh': '刷新',
  'bots.page.creating': '创建中...',
  'bots.page.createGroup': '创建群聊（{count}）',
  'bots.page.disabled': 'Bot 能力未启用。请联系管理员开启 Bot 注册表与运行时开关后重试。',
  'bots.page.loading': '加载中...',
  'bots.page.empty': '暂无可用 Bot。请先在 Bot 管理中创建并发布 Bot 版本。',
  'bots.page.tour.title': 'Bot 能力速览',
  'bots.page.tour.body':
    '任意页面按 Alt+B 可回到这里：勾选 2 个以上 Bot 创建群聊；「入站协议」页签查看 Bot 对外地址、凭证状态与调用示例；「例程」在左侧「自动化任务」页的「例程」标签下。',
  'bots.page.tour.dismiss': '不再显示',
  'bots.page.intro': '勾选 2 个及以上可用 Bot 创建群聊；首个勾选的 Bot 作为协调者，负责分派任务与汇总结果。',
  'bots.page.groupDisabled': 'Bot 群聊未启用。请联系管理员开启 Bot 运行时开关后重试。',
  'bots.page.availableCount': '可用 {usable} / {total}',
  'bots.page.noDescription': '暂无描述',
  'bots.page.badge.available': '可用',
  'bots.page.badge.unavailable': '不可用',
  'bots.page.badge.coordinator': '协调者',
  'bots.page.toast.loadFailed': '加载 Bot 目录失败',
  'bots.page.toast.createFailed': '创建群聊失败',
  'bots.page.toast.created': '群聊已创建',
  'bots.page.retryLater': '请稍后重试',
} as const
