# Antigravity CLI 账号管理器 (Auth Manager)

![Python](https://img.shields.io/badge/python-3.8+-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-yellow.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Architecture](https://img.shields.io/badge/architecture-Monolithic-brightgreen.svg)

**Antigravity CLI 账号管理器** 是一个专为 Antigravity CLI 环境深度定制的终极账号管家。它不仅支持多账号之间的极速无缝切换，更能在你的主账号触发 Gemini 或 Claude 模型 API 速率限制 (429/403 错误) 时，**全自动、无感地轮换**到备用账号，确保你的 AI 对话永不中断！

> 📖 [English Version](./README.md)

---

## ✨ 核心特性全览

- **极致极简单体架构**：告别碎片化！所有的 API 客户端、Hook 触发器、交互菜单全部整合在单一引擎文件 `antigravity_cli_auth_manager.py` 中。配置与状态数据也被统合到了唯一的 `.achange_data.json` 隐藏文件中。
- **极速切换与自动备份**：秒级完成多个账号的凭证替换，切换时自动将旧凭证备份到账号池（`auth_profiles`），防止任何授权丢失。
- **配额实时预检 (Pre-check)**：通过自动挂载到 CLI 的 `BeforeAgent` Hook，在发送请求前实时调用官方 API 获取配额。如果配额耗尽，会立刻拦截并切换，保护请求安全。
- **报错拦截轮换 (Auto-switch)**：通过挂载 `AfterAgent` Hook，深度解析报错日志。一旦捕获到配额枯竭（Resource Exhausted / Quota Exceeded），直接触发无感热更新。
- **原生 OAuth 一键登录**：支持通过 `achange pool login` 直接唤起系统默认浏览器，进行官方安全的 Google 授权登录，直接将新账号捕获进池。
- **智能轮换策略 (Strategies)**：
  - `claude-and-gemini3.5` (默认)：平衡且重点关注 Claude 3.5 Sonnet 与 Gemini 3.5 旗舰模型。
  - `gemini3-first`：仅当 `gemini-3.5-pro` 等核心模型枯竭时才触发切换。
  - `conservative` (保守派)：池内任意模型跌破阈值立刻切换。
  - `custom`：完全支持正则表达式自定义监控目标。
- **交互式控制台**：运行 `achange menu` 即可进入高颜值的全功能终端图形菜单。
- **原生 Agent Slash 技能**：内置 `SKILL.md`，完美整合进 Antigravity CLI 系统。直接对你的 Agent 输入 `/change` 即可调动能力！

---

## 🚀 极速安装

在当前源码目录下执行：

```bash
python3 install.py
```

### 依赖要求
- Python 3.8+
- 安装在你的系统中并可正常运行的 Antigravity CLI
- 支持 `requests` 库

### 安装器工作原理
1. 将核心单文件引擎部署至 `~/.gemini/antigravity-cli/antigravity_cli_auth_manager.py`。
2. 自动配置 AI 技能系统到 `~/.gemini/antigravity-cli/skills/change/SKILL.md`。
3. 创建 Linux/macOS 全局终端软链接 `~/.local/bin/achange`。
4. **自动注入 Hooks** 到你的 `~/.gemini/config/hooks.json` 中，激活无人值守功能。

*(如果在安装后提示 `achange: command not found`，请确保 `~/.local/bin` 已加入你的终端 `PATH` 环境变量中)*

---

## 🛠 完整使用手册

### 1. 斜杠命令 (在 Antigravity 聊天框内部使用)
配合原生 AI 技能，你可以通过自然语言控制，或者直接输入：

| 命令 | 说明 |
| :--- | :--- |
| `/change` | 呼叫 AI 询问当前账号状态或要求它帮你切换 |
| `/change <n>` | 让 AI 帮你切换到序号为 n 的账号 |
| `/change next` | 让 AI 帮你切换到下一个配额健康的账号 |

### 2. 全局终端命令 (achange)
无论你在任何目录，均可直接使用：

| 终端命令 | 说明 |
| :--- | :--- |
| `achange` | 打印当前账号池，并实时展示各个账号的剩余配额百分比 |
| `achange <n>` | 瞬间强制切换到序号为 n 的账号 |
| `achange next` | 自动轮询下一个健康的备用账号并切换 |
| `achange menu` | **✨进入交互式管理主菜单（最常用）** |
| `achange pool login` | 唤起浏览器，通过原生 OAuth 添加全新的 Google 账号到池中 |
| `achange config` | 快速查看当前所有的策略与配置状态 |

---

## ⚙️ 底层配置与状态持久化

无论是你设置的 OAuth Client ID、当前的阈值（默认：低于 10% 触发）、轮换策略，还是运行时的请求错误锁（Retry Count），**所有**数据统统被安全封装在：
👉 `~/.gemini/antigravity-cli/.achange_data.json`

此文件结构高度统一，包含 `config` 配置块。如果你是高级极客玩家，可以直接用 `vim` 编辑此文件修改 `max_retries` 等深层参数，系统会自动热重载。

---

## 🗑️ 一键无痕卸载

如果你想移除此管理器并回退到原版体验，在源码目录执行：

```bash
python3 install.py --uninstall
```

> **🛡️ 数据安全承诺**：
> 卸载程序只会干净地清空脚本、别名以及注入的 Hooks，**绝不会**触碰你的账号凭证。你幸苦授权的账号依然安全存放在 `auth_profiles/` 中。
