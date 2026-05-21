# Antigravity CLI Auth Manager

![Python](https://img.shields.io/badge/python-3.8+-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-yellow.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Architecture](https://img.shields.io/badge/architecture-Monolithic-brightgreen.svg)

**Antigravity CLI Auth Manager** is a deeply customized, ultimate account manager for the Antigravity CLI environment. Not only does it support lightning-fast, seamless switching between multiple Google accounts, but it can also **fully automatically and invisibly rotate** to a backup account when your main account hits Gemini or Claude model API rate limits (429/403 errors), ensuring your AI workflow never gets interrupted!

> 📖 [中文版](./README-CN.md)

---

## ✨ Core Features Overview

- **Extreme Minimalist Monolithic Architecture**: Say goodbye to fragmented scripts! All API clients, Hook triggers, and interactive menus are integrated into a single powerful engine file `antigravity_cli_auth_manager.py`. Configuration and state data are also unified into a single hidden `.achange_data.json` file.
- **Lightning-Fast Switch & Auto-Backup**: Replaces credentials for multiple accounts in seconds. It automatically backs up old credentials to the account pool (`auth_profiles`) when switching, preventing any authorization loss.
- **Real-Time Quota Pre-check**: Automatically mounts to the CLI's `BeforeAgent` Hook, calling official APIs in real-time to fetch your quota *before* sending requests. If the quota is exhausted, it intercepts the request and switches accounts, keeping your workflow safe.
- **Error Interception Auto-Switch**: Mounts to the `AfterAgent` Hook to deeply parse error logs. The moment a quota exhaustion (Resource Exhausted / Quota Exceeded) is caught, it triggers a seamless hot-swap in the background.
- **Native OAuth 1-Click Login**: Use `achange pool login` to directly invoke the system default browser for official, secure Google authorization login, capturing new accounts directly into your pool.
- **Smart Rotation Strategies**:
  - `claude-and-gemini3.5` (Default): Balanced focus on Claude 3.5 Sonnet and Gemini 3.5 flagship models.
  - `gemini3-first`: Only triggers a switch when core models like `gemini-3.5-pro` are exhausted.
  - `conservative`: Switches immediately if *any* model in the pool drops below the threshold.
  - `custom`: Fully supports regular expressions (Regex Pattern) for custom monitoring targets.
- **Interactive Console TUI**: Run `achange menu` to enter a beautiful, fully-featured terminal GUI menu.
- **Native Agent Slash Skill**: Comes with `SKILL.md` perfectly integrated into the Antigravity CLI system. Just type `/change` to command your Agent!

---

## 🚀 Quick Installation

Run the following in your source directory:

```bash
python3 install.py
```

### Requirements
- Python 3.8+
- Antigravity CLI properly installed and running on your system
- `requests` library

### How the Installer Works
1. Deploys the monolithic engine to `~/.gemini/antigravity-cli/antigravity_cli_auth_manager.py`.
2. Automatically configures the AI skill system at `~/.gemini/antigravity-cli/skills/change/SKILL.md`.
3. Creates a global terminal symlink for Linux/macOS at `~/.local/bin/achange`.
4. **Automatically injects Hooks** into your `~/.gemini/config/hooks.json`, activating unattended features.

*(If you get `achange: command not found` after installation, make sure `~/.local/bin` is added to your terminal's `PATH`)*

---

## 🛠 Complete Usage Guide

### 1. Slash Commands (Inside Antigravity Chat)
Coupled with the native AI skill, you can control it via natural language or direct commands:

| Command | Description |
| :--- | :--- |
| `/change` | Ask the AI for your account status or ask it to switch for you |
| `/change <n>` | Tell the AI to switch to account number `n` |
| `/change next` | Tell the AI to switch to the next healthy account |

### 2. Global Terminal Commands (achange)
You can use these from any directory in your terminal:

| Terminal Command | Description |
| :--- | :--- |
| `achange` | Print the current account pool and show real-time quota remaining for each |
| `achange <n>` | Force switch instantly to account number `n` |
| `achange next` | Automatically poll and switch to the next healthy backup account |
| `achange menu` | **✨ Open the interactive management main menu (Most Used)** |
| `achange pool login` | Open browser for native OAuth to add a new Google account to the pool |
| `achange config` | Quickly view all current strategies and configuration statuses |

---

## ⚙️ Low-Level Configuration & State Persistence

Whether it's the OAuth Client ID you set, the current threshold (Default: switch below 10%), the rotation strategy, or the runtime request error lock (Retry Count), **ALL** data is safely encapsulated inside:
👉 `~/.gemini/antigravity-cli/.achange_data.json`

This file structure is highly unified under a `config` block. If you are an advanced power user, you can safely use `vim` to edit deep parameters like `max_retries` in this file, and the system will hot-reload automatically.

---

## 🗑️ 1-Click Clean Uninstall

If you wish to remove this manager and revert to the original experience, run from the source directory:

```bash
python3 install.py --uninstall
```

> **🛡️ Data Safety Guarantee**:
> The uninstaller will cleanly remove scripts, aliases, and injected Hooks, but it will **NEVER** touch your account credentials. Your hard-earned authorized accounts will safely remain in `auth_profiles/` so you won't lose any saved account states.
