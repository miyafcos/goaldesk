//! ログインのしかた。mycmux には、タブごとに別のアカウントを使う機能 (AccountHome) もあるが、GoalDesk は、この PC 全体のログインを替えるだけ

use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum LoginPurpose {
    #[default]
    GlobalStaging,
}

/// ログインの画面を起動するときに、環境から外す名前。残っていると、使用中のフォルダを見たり、API キーやほかのトークンで動いたりする
pub const LOGIN_UNSET: &[&str] = &[
    "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
    "CODEX_HOME", "CODEX_SQLITE_HOME", "CODEX_ACCESS_TOKEN", "OPENAI_API_KEY", "OPENAI_AUTH_TOKEN",
    "GROK_HOME", "GROK_AUTH_PATH", "GROK_LEADER_SOCKET", "XAI_API_KEY", "GROK_API_KEY", "GROK_ACCESS_TOKEN",
];
