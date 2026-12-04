import { get, post, put } from "./fetch";
import type {
  LLMConfig,
  LLMConnectionTestResult,
  AgentConfig,
  AuthConfig,
  EmailConfig,
  DerivedLLMConfigs,
  DerivedLLMKind,
} from "./types";

/**
 * 配置模块 API
 *
 * 注: MCP/A2A 服务管理相关接口已迁移至 adminApi(管理后台模块),
 * 本模块只保留 LLM/Agent/登录方式等基础配置接口。
 */
export const configApi = {
  /**
   * 获取 LLM 配置
   */
  getLLMConfig: (): Promise<LLMConfig> => {
    return get<LLMConfig>("/app-config/llm");
  },

  /**
   * 更新 LLM 配置
   */
  updateLLMConfig: (config: LLMConfig): Promise<LLMConfig> => {
    return post<LLMConfig>("/app-config/llm", config);
  },

  /**
   * 测试 LLM 配置连通性(不写库, api_key为空时后端回退已保存密钥)
   */
  testLLMConnection: (config: LLMConfig): Promise<LLMConnectionTestResult> => {
    return post<LLMConnectionTestResult>("/app-config/llm/test", config);
  },

  /**
   * 获取派生LLM配置(规划/视觉兜底),null表示未配置
   */
  getDerivedLLMConfigs: (): Promise<DerivedLLMConfigs> => {
    return get<DerivedLLMConfigs>("/app-config/llm/derived");
  },

  /**
   * 更新派生LLM配置;config传null清除该配置回退主LLM
   */
  updateDerivedLLMConfig: (
    kind: DerivedLLMKind,
    config: LLMConfig | null
  ): Promise<LLMConfig | null> => {
    return post<LLMConfig | null>("/app-config/llm/derived", { kind, config });
  },

  /**
   * 获取 Agent 通用配置
   */
  getAgentConfig: (): Promise<AgentConfig> => {
    return get<AgentConfig>("/app-config/agent");
  },

  /**
   * 更新 Agent 通用配置
   */
  updateAgentConfig: (config: AgentConfig): Promise<AgentConfig> => {
    return post<AgentConfig>("/app-config/agent", config);
  },

  /**
   * 获取登录方式配置(管理员可查看)
   */
  getAuthConfig: (): Promise<AuthConfig> => {
    return get<AuthConfig>("/app-config/auth");
  },

  /**
   * 更新登录方式配置(仅超级管理员,至少需保留一种登录方式)
   */
  updateAuthConfig: (config: AuthConfig): Promise<AuthConfig> => {
    return post<AuthConfig>("/app-config/auth", config);
  },

  getEmailConfig: (): Promise<EmailConfig> => get<EmailConfig>("/admin/email-config"),

  updateEmailConfig: (config: {
    host: string; port: number; username: string; password: string; sender: string;
    use_ssl: boolean; use_starttls: boolean;
  }): Promise<EmailConfig> => put<EmailConfig>("/admin/email-config", config),

  sendTestEmail: (): Promise<{ sent: boolean }> => post<{ sent: boolean }>("/admin/email-config/test", {}),
};
