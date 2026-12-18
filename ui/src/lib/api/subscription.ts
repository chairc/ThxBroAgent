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

import { get, post } from "./fetch";
import type {
  CreditLedgerData,
  PlanCreditsSummary,
  RechargeResult,
  TurnUsageData,
  UpgradeResult,
  UserSubscriptionPlanListData,
} from "./types";

/**
 * 用户端套餐积分 API（`/api/user-subscription/*`，仅返回本人数据）
 */
export const subscriptionApi = {
  /** 我的套餐积分摘要 */
  getSummary: (): Promise<PlanCreditsSummary> =>
    get<PlanCreditsSummary>("/user-subscription/summary"),

  /** 我的积分流水 */
  getLedger: (page = 1, pageSize = 20): Promise<CreditLedgerData> => {
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    return get<CreditLedgerData>(`/user-subscription/ledger?${query.toString()}`);
  },

  /** 可升级的公开计划 */
  listPlans: (): Promise<UserSubscriptionPlanListData> =>
    get<UserSubscriptionPlanListData>("/user-subscription/plans"),

  /** 我的每轮 token 用量 */
  getUsage: (page = 1, pageSize = 20): Promise<TurnUsageData> => {
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    return get<TurnUsageData>(`/user-subscription/usage?${query.toString()}`);
  },

  /** 充值积分 */
  recharge: (amount: number, paymentChannel?: string): Promise<RechargeResult> =>
    post<RechargeResult>("/user-subscription/recharge", {
      amount,
      payment_channel: paymentChannel,
    }),

  /** 升级套餐 */
  upgrade: (planKey: string): Promise<UpgradeResult> =>
    post<UpgradeResult>("/user-subscription/upgrade", { plan_key: planKey }),
};
