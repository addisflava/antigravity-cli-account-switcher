#!/usr/bin/env python3
"""
Antigravity CLI Auth Manager v1.0
Fast account switching with auto-rotation support for Antigravity CLI (agy).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
import requests
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone, timedelta

# --- Configuration Paths ---
GEMINI_DIR = Path(os.path.expanduser("~/.gemini/antigravity-cli"))
PROFILES_DIR = GEMINI_DIR / "auth_profiles"
ACCOUNTS_JSON = Path.home() / ".gemini" / "google_accounts.json"
CREDS_FILE = Path.home() / ".gemini" / "oauth_creds.json"
DATA_FILE = GEMINI_DIR / ".achange_data.json"
QUOTA_TIMEOUT = 3

# --- Keyring Helpers ---
KEYRING_SERVICE = "gemini"
KEYRING_USER = "antigravity"
KEYRING_LABEL = "Password for 'antigravity' on 'gemini'"

RESTART_FLAG = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "agy_restart")

def _get_keyring_collection():
    import secretstorage
    conn = secretstorage.dbus_init()
    return conn, secretstorage.get_default_collection(conn)

def store_creds_in_keyring(creds_dict):
    """Store credentials dict in the system keyring (how agy reads them)."""
    try:
        conn, collection = _get_keyring_collection()
        try:
            existing = next(collection.search_items(
                {"service": KEYRING_SERVICE, "username": KEYRING_USER}
            ), None)
            if existing:
                existing.delete()
        except:
            pass
        collection.create_item(
            KEYRING_LABEL,
            {"service": KEYRING_SERVICE, "username": KEYRING_USER},
            json.dumps(creds_dict, indent=2).encode(),
            replace=True,
        )
        conn.close()
        return True
    except Exception as e:
        print(f"{UI.RED}[Error] Failed to write to keyring: {e}{UI.RESET}", file=sys.stderr)
        return False

def read_creds_from_keyring():
    """Read credentials dict from the system keyring."""
    try:
        conn, collection = _get_keyring_collection()
        items = list(collection.search_items(
            {"service": KEYRING_SERVICE, "username": KEYRING_USER}
        ))
        conn.close()
        if items:
            secret = items[0].get_secret()
            if secret:
                return json.loads(secret)
    except:
        pass
    return None

def _find_agy_parent():
    """Walk up the process tree to find an agy parent PID."""
    try:
        pid = os.getpid()
        for _ in range(10):
            try:
                with open(f"/proc/{pid}/comm", "r") as f:
                    comm = f.read().strip()
                if comm == "agy":
                    return pid
                with open(f"/proc/{pid}/status", "r") as f:
                    for line in f:
                        if line.startswith("PPid:"):
                            pid = int(line.split()[1])
                            break
                if pid <= 1:
                    break
            except:
                break
    except:
        pass
    return None


def _trigger_restart():
    """Write restart flag and fork a helper to kill agy after a delay."""
    try:
        Path(RESTART_FLAG).write_text("1")
    except Exception as e:
        print(f"[Restart] Failed to write flag: {e}", file=sys.stderr)
        return

    pid = _find_agy_parent()
    if not pid:
        print("[Restart] No agy parent found", file=sys.stderr)
        return

    child = os.fork()
    if child == 0:
        try:
            os.setsid()
            # Close all inherited fds so agy's pipe closes when parent exits
            for fd in range(3, 256):
                try:
                    os.close(fd)
                except:
                    pass
            time.sleep(0.2)
            try:
                with open(f"/proc/{pid}/comm") as f:
                    if f.read().strip() != "agy":
                        return
            except:
                return
            os.kill(pid, 15)
        except:
            pass
        os._exit(0)


# --- Default Configuration ---
DEFAULT_CONFIG = {
    "language": "en",
    "oauth_client": {
        "client_id": "".join(["1071006060591-", "tmhssin2h21lcre235vtolojh4g403ep", ".apps.googleusercontent.com"]),
        "client_secret": "".join(["GOCSPX-", "K58FWR486LdLJ1mLB8sXC4z6qDAf"])
    },
    "auto_switch": {
        "enabled": True,
        "strategy": "claude-and-gemini3.5",
        "model_pattern": "(gemini-3.5.*|claude.*)",
        "custom_model_pattern": "",
        "threshold": 10,
        "max_retries": 3,
        "notify_on_switch": True,
        "cache_minutes": 3
    }
}

def _init_oauth_credentials():
    """Load OAuth client credentials at startup."""
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f).get("config", {})
            oauth = cfg.get("oauth_client", {})
            cid = oauth.get("client_id", "")
            cs = oauth.get("client_secret", "")
            if cid and cs:
                return cid, cs
        except Exception:
            pass
    return DEFAULT_CONFIG["oauth_client"]["client_id"], DEFAULT_CONFIG["oauth_client"]["client_secret"]

GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET = _init_oauth_credentials()
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile"
]

# --- Language Dictionary ---
LANG = {
    "en": {
        "title": "ANTIGRAVITY-CLI-AUTH-MANAGER v1.0",
        "subtitle": "Fast Switcher + Auto Rotation for agy",
        "status": "STATUS",
        "active": "ACTIVE",
        "auto": "AUTO",
        "enabled": "Enabled",
        "disabled": "Disabled",
        "accounts": "ACCOUNTS",
        "usage": "USAGE",
        "current_status": "Current Status",
        "active_account": "Active Account",
        "auto_switch": "Auto-Switch",
        "strategy": "Strategy",
        "threshold": "Threshold",
        "menu": "Menu",
        "exit": "Exit",
        "goodbye": "Goodbye!",
        "enter_choice": "Enter choice",
        "switch_account": "Switch Account",
        "switch_next": "Switch to Next Account",
        "change_strategy": "Change Strategy",
        "select_strategy": "Select Strategy",
        "strategy_desc": {
            "conservative": "Monitor ALL models (Switch if ANY runs out)",
            "gemini3-first": "Monitor Gemini 3.0+ series (gemini-3.*)",
            "claude-and-gemini3.5": "Monitor Claude & Gemini 3.5 ((gemini-3.5.*|claude.*))",
            "custom": "Custom regex pattern"
        },
        "enter_custom_pattern": "Enter custom regex pattern (e.g. gemini-2.5.*): ",
        "invalid_regex": "Invalid regex pattern. Please try again.",
        "strategy_updated": "Strategy set to",
        "strategy_invalid": "Invalid strategy",
        "manage_pool": "Manage Account Pool",
        "toggle_auto": "Toggle Auto-Switch",
        "config_details": "View Detailed Config",
        "current_val": "Current value",
        "new_val": "Enter new value (empty to cancel)",
        "updated": "Updated",
        "invalid_val": "Invalid value",
        "error": "Error",
        "success": "Success",
        "account_pool": "Account Pool Management",
        "pool_list": "List Accounts",
        "pool_login": "Add Account (OAuth Login)",
        "pool_remove": "Remove Account",
        "pool_import": "Import Credentials",
        "pool_back": "Back to Main Menu",
        "enter_idx_email": "Enter account index or email",
        "confirm_remove": "Are you sure you want to remove account",
        "login_browser": "Opening browser for OAuth login...",
        "login_success": "Successfully added account",
        "login_failed": "Login failed",
        "file_not_found": "File not found",
        "import_success": "Imported credentials from",
        "restarting": "Restarting Antigravity CLI...",
        "pool_overview": "Account Pool Overview",
        "no_profiles": "No accounts found in pool",
        "total": "Total",
        "options": "Options",
        "pool_mgmt": "Account Pool Management",
        "remove_account": "Remove Account",
        "import_creds": "Import Credentials",
        "enter_remove_num": "Enter account index to remove",
        "enter_path": "Enter path to credentials file",
        "back": "Back",
        "active": "Active",
        "standby": "Standby",
        "uninstall_title": "UNINSTALL",
        "uninstall_files": "Files to remove",
        "uninstall_data": "Account data to remove",
        "uninstall_also": "Also cleaned",
        "uninstall_proceed": "Proceed with uninstall? (y/N): ",
        "uninstall_cancelled": "Cancelled",
        "uninstall_removing": "Removing files...",
        "uninstall_removed": "Removed {} file(s)",
        "uninstall_removed_profiles": "Removed account profiles",
        "uninstall_removed_tracking": "Removed account tracking",
        "uninstall_cleaned_hooks": "Cleaned hooks.json",
        "uninstall_no_hooks": "hooks.json does not exist or has no hooks to clean",
        "uninstall_removed_env": "Removed environment variables",
        "uninstall_complete": "Uninstall Complete!",
        "uninstall_restart": "Please restart your terminal for PATH changes to take effect",
        "starting_login": "Starting OAuth Login",
        "press_enter": "Press Enter to continue...",
        "goodbye": "Goodbye!"
    },
    "cn": {
        "title": "ANTIGRAVITY CLI 账号切换器 v1.0",
        "subtitle": "极速切换 + 自动轮换 | 适配 agy",
        "status": "状态",
        "active": "正在使用",
        "auto": "自动切换",
        "enabled": "已启用",
        "disabled": "已禁用",
        "accounts": "号池",
        "usage": "用法",
        "current_status": "当前状态",
        "active_account": "当前账号",
        "auto_switch": "配额自动切换",
        "strategy": "切换策略",
        "threshold": "切换阈值",
        "menu": "主菜单",
        "exit": "退出",
        "goodbye": "再见！",
        "enter_choice": "请输入选项",
        "switch_account": "切换账号",
        "switch_next": "切换到下一个账号",
        "change_strategy": "更改轮换策略",
        "select_strategy": "选择轮换策略",
        "strategy_desc": {
            "conservative": "保守模式：监控所有模型（任一耗尽即切）",
            "gemini3-first": "Gemini 3.0+ 优先 (匹配 gemini-3.*)",
            "claude-and-gemini3.5": "监控所有 Claude 和 Gemini 3.5 模型",
            "custom": "自定义正则表达式模式"
        },
        "enter_custom_pattern": "请输入自定义正则表达式 (例如 gemini-2.5.*): ",
        "invalid_regex": "无效的正则表达式，请重试。",
        "strategy_updated": "策略已设置为",
        "strategy_invalid": "无效的策略名称",
        "manage_pool": "管理账号池",
        "toggle_auto": "开启/关闭自动切换",
        "config_details": "查看详细配置",
        "current_val": "当前值",
        "new_val": "请输入新值 (留空取消)",
        "updated": "已更新",
        "invalid_val": "无效的值",
        "error": "错误",
        "success": "成功",
        "account_pool": "账号池管理",
        "pool_list": "查看账号列表",
        "pool_login": "添加账号 (OAuth 登录)",
        "pool_remove": "删除账号",
        "pool_import": "导入凭据文件",
        "pool_back": "返回主菜单",
        "enter_idx_email": "请输入账号序号或邮箱",
        "confirm_remove": "确定要删除账号吗",
        "login_browser": "正在打开浏览器进行登录...",
        "login_success": "成功添加账号",
        "login_failed": "登录失败",
        "file_not_found": "找不到文件",
        "import_success": "成功导入凭据",
        "restarting": "正在重启 Antigravity CLI...",
        "pool_overview": "账号池概览",
        "no_profiles": "号池中没有账号",
        "total": "总计",
        "options": "选项",
        "pool_mgmt": "号池管理",
        "remove_account": "删除账号",
        "import_creds": "导入凭据",
        "enter_remove_num": "请输入要删除的账号序号",
        "enter_path": "请输入凭据文件路径",
        "back": "返回",
        "active": "正在使用",
        "standby": "待命",
        "uninstall_title": "卸载",
        "uninstall_files": "待删除文件",
        "uninstall_data": "待删除账号数据",
        "uninstall_also": "同时清理",
        "uninstall_proceed": "确认执行卸载？(y/N): ",
        "uninstall_cancelled": "已取消",
        "uninstall_removing": "正在删除文件...",
        "uninstall_removed": "已删除 {} 个文件",
        "uninstall_removed_profiles": "已删除账号配置",
        "uninstall_removed_tracking": "已删除账号追踪",
        "uninstall_cleaned_hooks": "已清理 hooks.json",
        "uninstall_no_hooks": "hooks.json 不存在或无需清理的钩子",
        "uninstall_removed_env": "已移除环境变量",
        "uninstall_complete": "卸载完成！",
        "uninstall_restart": "请重启终端以使 PATH 变更生效",
        "starting_login": "开始 OAuth 登录",
        "press_enter": "按回车键继续...",
        "goodbye": "再见！"
    }
}

class UI:
    RESET = "\033[0m"
    BOLD  = "\033[1m"
    CYAN  = "\033[36m"
    GREEN = "\033[32m"
    YELLOW= "\033[33m"
    RED   = "\033[31m"
    DIM   = "\033[2m"

    @staticmethod
    def line(char="=", width=60):
        return char * width

    @staticmethod
    def header():
        os.system('cls' if os.name == 'nt' else 'clear')
        print(f"{UI.CYAN}{UI.line('=')}{UI.RESET}")
        print(f"{UI.BOLD}  {t('title')}{UI.RESET}")
        print(f"{UI.DIM}  {t('subtitle')}{UI.RESET}")
        print(f"{UI.CYAN}{UI.line('=')}{UI.RESET}")

# --- Configuration Management ---
def load_config():
    """Load configuration from file, return defaults if not exists."""
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f).get("config", {})
        except:
            pass
    return DEFAULT_CONFIG.copy()

def get_lang():
    """Get current language from config."""
    config = load_config()
    return config.get("language", "en")

def t(key):
    """Get translated text for key."""
    lang = get_lang()
    return LANG.get(lang, LANG["en"]).get(key, key)

def save_config(config):
    """Save configuration to file."""
    try:
        GEMINI_DIR.mkdir(parents=True, exist_ok=True)
        data = {}
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except:
                pass
        
        data["config"] = config
        
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"{UI.RED}[Error] Failed to save config: {e}{UI.RESET}")
        return False

def get_profiles():
    """Get sorted list of profile names."""
    if not PROFILES_DIR.exists():
        return []
    return sorted([d.name for d in PROFILES_DIR.iterdir() if d.is_dir()])

def get_active_account():
    """Get currently active account email."""
    if ACCOUNTS_JSON.exists():
        try:
            with open(ACCOUNTS_JSON, 'r', encoding='utf-8') as f:
                return json.load(f).get('active')
        except:
            pass
    return None

def get_account_data():
    """Get full account data."""
    if ACCOUNTS_JSON.exists():
        try:
            with open(ACCOUNTS_JSON, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {"active": None, "old": []}

# --- Core Functions ---
def fast_switch(target_arg, silent=False):
    """Switch to specified account by index or email."""
    profiles = get_profiles()
    if not profiles:
        if not silent:
            print(f"{UI.RED}[Error] No profiles found.{UI.RESET}")
        return None

    target_dir = PROFILES_DIR / target_arg
    target_email = target_arg

    # Handle numeric index
    if not target_dir.exists():
        if target_arg.isdigit():
            idx = int(target_arg) - 1
            if 0 <= idx < len(profiles):
                target_email = profiles[idx]
                target_dir = PROFILES_DIR / target_email
            else:
                if not silent:
                    print(f"{UI.RED}[Error] Index {target_arg} out of range (1-{len(profiles)}).{UI.RESET}")
                return None
        else:
            if not silent:
                print(f"{UI.RED}[Error] Account not found: {target_arg}{UI.RESET}")
            return None

    target_creds = target_dir / "antigravity-oauth-token"
    if not target_creds.exists():
        if not silent:
            print(f"{UI.RED}[Error] Missing credentials for: {target_email}{UI.RESET}")
        return None

    data = get_account_data()
    current_active = data.get('active')

    if current_active == target_email:
        if not silent:
            print(f"{UI.GREEN}[OK] Already using {target_email}{UI.RESET}")
        return target_email

    # Backup current credentials if file exists
    if current_active:
        curr_dir = PROFILES_DIR / current_active
        curr_dir.mkdir(parents=True, exist_ok=True)
        if CREDS_FILE.exists():
            with open(CREDS_FILE, 'r', encoding='utf-8') as f:
                agy_creds = json.load(f)
            wrapped = {
                "token": {
                    "access_token": agy_creds.get("access_token"),
                    "token_type": agy_creds.get("token_type", "Bearer"),
                    "refresh_token": agy_creds.get("refresh_token"),
                },
                "auth_method": "consumer",
            }
            if agy_creds.get("expiry_date"):
                wrapped["token"]["expiry"] = datetime.fromtimestamp(
                    agy_creds["expiry_date"] / 1000, tz=timezone.utc
                ).isoformat().replace("+00:00", "") + "Z"
            for field in ("id_token", "scope"):
                if field in agy_creds:
                    wrapped[field] = agy_creds[field]
            with open(curr_dir / "antigravity-oauth-token", 'w', encoding='utf-8') as f:
                json.dump(wrapped, f, indent=2)

    # Perform switch
    try:
        GEMINI_DIR.mkdir(parents=True, exist_ok=True)
        with open(target_creds, 'r', encoding='utf-8') as f:
            wrapped = json.load(f)
        token = wrapped.get("token", {})
        agy_creds = {
            "access_token": token.get("access_token"),
            "refresh_token": token.get("refresh_token"),
            "token_type": token.get("token_type", "Bearer"),
            "scope": wrapped.get("scope", "https://www.googleapis.com/auth/userinfo.email openid https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/userinfo.profile"),
        }
        if token.get("expiry"):
            try:
                exp_str = token["expiry"].replace("Z", "+00:00")
                exp_dt = datetime.fromisoformat(exp_str)
                agy_creds["expiry_date"] = int(exp_dt.timestamp() * 1000)
            except:
                pass
        if "id_token" in wrapped:
            agy_creds["id_token"] = wrapped["id_token"]
        with open(CREDS_FILE, 'w', encoding='utf-8') as f:
            json.dump(agy_creds, f, indent=2)
        # Also store in system keyring (actual agy auth source)
        if not silent:
            store_creds_in_keyring(wrapped)
    except OSError as e:
        if not silent:
            print(f"{UI.RED}[Error] Switch failed: {e}{UI.RESET}")
        return None

    # Update state
    if current_active and current_active != target_email:
        if 'old' not in data:
            data['old'] = []
        if current_active not in data['old']:
            data['old'].append(current_active)
    data['active'] = target_email
    if 'old' in data and target_email in data['old']:
        data['old'].remove(target_email)

    try:
        with open(ACCOUNTS_JSON, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except:
        pass

    if not silent:
        print(f"{UI.GREEN}[OK] Switched to {target_email}{UI.RESET}")
        _trigger_restart()
    return target_email

def switch_next(silent=False):
    """Switch to the next account in rotation."""
    profiles = get_profiles()
    if not profiles:
        if not silent:
            print(f"{UI.RED}[Error] No profiles found.{UI.RESET}")
        return None

    current = get_active_account()
    if current and current in profiles:
        current_idx = profiles.index(current)
        next_idx = (current_idx + 1) % len(profiles)
    else:
        next_idx = 0

    next_account = profiles[next_idx]
    
    # Check if we've cycled through all accounts
    if next_account == current:
        if not silent:
            print(f"{UI.YELLOW}[Warning] Only one account available.{UI.RESET}")
        return None

    return fast_switch(next_account, silent=silent)

def list_status():
    """Display current status and all accounts."""
    UI.header()
    
    active = get_active_account()
    config = load_config()
    auto_switch = config.get("auto_switch", {})

    # Status Section
    print(f"\n  {UI.BOLD}{t('status')}:{UI.RESET}")
    if active:
        print(f"  [ ACTIVE ] {UI.GREEN}{active}{UI.RESET}")
    else:
        print(f"  [ ACTIVE ] {UI.YELLOW}None{UI.RESET}")
    
    # Auto-switch status
    if auto_switch.get("enabled", False):
        strategy = auto_switch.get("strategy", "claude-and-gemini3.5")
        threshold = auto_switch.get("threshold", 10)
        print(f"  [ AUTO   ] {UI.CYAN}Enabled{UI.RESET} | Strategy: {strategy} | Threshold: {threshold}%")
    else:
        print(f"  [ AUTO   ] {UI.DIM}Disabled{UI.RESET}")
    
    # Accounts Section
    print(f"\n  {UI.BOLD}{t('accounts')}:{UI.RESET}")
    print(f"  {UI.line('-', 40)}")

    profiles = get_profiles()
    if profiles:
        for idx, p in enumerate(profiles):
            if p == active:
                marker = f"{UI.GREEN}[*]{UI.RESET}"
                label = f"{UI.GREEN}{p} (Active){UI.RESET}"
            else:
                marker = "[ ]"
                label = p
            print(f"  {idx + 1:02d}. {marker} {label}")
    else:
        print("  (No profiles found)")

    print(f"  {UI.line('-', 40)}")
    print(f"  Total: {len(profiles)} accounts")
    print(f"\n{UI.CYAN}{UI.line('=')}{UI.RESET}\n")

def handle_strategy(args):
    """Handle strategy command."""
    config = load_config()
    auto_switch = config.get("auto_switch", DEFAULT_CONFIG["auto_switch"])

    valid_strategies = ["conservative", "gemini3-first", "claude-and-gemini3.5", "custom"]

    if not args:
        # Show current strategy
        current = auto_switch.get("strategy", "claude-and-gemini3.5")
        print(f"\n{UI.BOLD}{t('strategy')}:{UI.RESET} {current}")
        if current == 'custom':
            print(f"  {UI.DIM}Custom Pattern: {auto_switch.get('custom_model_pattern', 'Not set')}{UI.RESET}")

        print(f"\n{UI.BOLD}{t('select_strategy')}:{UI.RESET}")
        for s in valid_strategies:
            desc = t("strategy_desc").get(s, "")
            print(f"  - {UI.CYAN}{s.ljust(22)}{UI.RESET} : {desc}")

        print(f"\n{UI.BOLD}{t('usage')}:{UI.RESET} achange strategy <{'|'.join(valid_strategies)}>")
        return

    strategy = args[0].lower()

    # Alias support
    if strategy == "series": strategy = "claude-and-gemini3.5"

    if strategy not in valid_strategies:
        print(f"{UI.RED}[{t('error')}] {t('strategy_invalid')}: {strategy}{UI.RESET}")
        print(f"Valid options: {', '.join(valid_strategies)}")
        return

    if strategy == "custom":
        if len(args) > 1:
            pattern = args[1]
        else:
            try:
                pattern = input(f"\n  {t('enter_custom_pattern')}").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return

        if pattern:
            try:
                re.compile(pattern)
                auto_switch["custom_model_pattern"] = pattern
            except re.error:
                print(f"{UI.RED}[{t('error')}] {t('invalid_regex')}{UI.RESET}")
                return
        else:
            print(f"{UI.YELLOW}[Warning] Custom pattern not set. Strategy change aborted.{UI.RESET}")
            return

    # Update model_pattern for presets
    if strategy == "claude-and-gemini3.5":
        auto_switch["model_pattern"] = "(gemini-3.5.*|claude.*)"
    elif strategy == "gemini3-first":
        auto_switch["model_pattern"] = "gemini-3.*"

    auto_switch["strategy"] = strategy
    config["auto_switch"] = auto_switch

    if save_config(config):
        print(f"{UI.GREEN}[OK] {t('strategy_updated')}: {UI.BOLD}{strategy}{UI.RESET}")
        if strategy == "custom":
            print(f"  Pattern: {auto_switch['custom_model_pattern']}")
    else:
        print(f"{UI.RED}[{t('error')}] Failed to save config.{UI.RESET}")

def handle_config(args):
    """Handle config command."""
    config = load_config()
    auto_switch = config.get("auto_switch", DEFAULT_CONFIG["auto_switch"])
    
    if not args:
        print(f"\n{UI.BOLD}Auto-Switch Configuration:{UI.RESET}")
        print(f"  enabled        : {UI.GREEN if auto_switch.get('enabled') else UI.RED}{auto_switch.get('enabled', True)}{UI.RESET}")
        print(f"  strategy       : {UI.CYAN}{auto_switch.get('strategy', 'gemini3-first')}{UI.RESET}")
        print(f"  model_pattern  : {auto_switch.get('model_pattern', 'gemini-3.*')}")
        print(f"  threshold      : {auto_switch.get('threshold', 10)}%")
        print(f"  cache_minutes  : {auto_switch.get('cache_minutes', 3)}")
        print(f"\n{UI.BOLD}Usage:{UI.RESET} achange config <key> <value>")
        return
    
    key = args[0].lower()
    valid_keys = ["enabled", "strategy", "model_pattern", "threshold", "max_retries", "notify_on_switch", "cache_minutes"]
    
    if key not in valid_keys:
        print(f"{UI.RED}[Error] Invalid config key: {key}{UI.RESET}")
        print(f"Valid keys: {', '.join(valid_keys)}")
        return
    
    if len(args) < 2:
        print(f"{key} = {auto_switch.get(key, 'not set')}")
        return
    
    value = args[1]
    
    # Type conversion
    if key in ["enabled", "notify_on_switch"]:
        value = value.lower() in ["true", "1", "yes", "on"]
    elif key in ["threshold", "max_retries", "cache_minutes"]:
        try:
            value = int(value)
        except ValueError:
            print(f"{UI.RED}[Error] {key} must be a number.{UI.RESET}")
            return
    
    auto_switch[key] = value
    config["auto_switch"] = auto_switch
    
    if save_config(config):
        print(f"{UI.GREEN}[OK] {key} = {value}{UI.RESET}")

def handle_pool(args):
    """Handle pool command - manage account pool."""
    profiles = get_profiles()
    active = get_active_account()
    
    if not args:
        print(f"\n{UI.BOLD}{t('pool_overview')}:{UI.RESET}")
        print(f"{UI.line('-', 50)}")
        
        if not profiles:
            print(f"  {UI.YELLOW}({t('no_profiles')}){UI.RESET}")
        else:
            for idx, p in enumerate(profiles):
                marker = f"{UI.GREEN}[*]{UI.RESET}" if p == active else "[ ]"
                print(f"  {idx + 1:02d}. {marker} {p}")
        
        print(f"{UI.line('-', 50)}")
        print(f"  Total: {len(profiles)} accounts")
        print(f"  {t('usage')}: achange pool login | remove <n> | import <path>")
        return
    
    subcmd = args[0].lower()
    subargs = args[1:]
    
    if subcmd == "login":
        login_account(subargs)
    elif subcmd in ["remove", "delete", "rm"]:
        remove_account(subargs)
    elif subcmd == "import":
        import_account(subargs)
    else:
        print(f"{UI.RED}[Error] Unknown pool command: {subcmd}{UI.RESET}")

def remove_account(args):
    """Remove an account from the pool."""
    profiles = get_profiles()
    active = get_active_account()
    
    if not args:
        print(f"{UI.RED}[Error] Please specify account number or email.{UI.RESET}")
        return
    
    target = args[0]
    target_email = None
    
    if target.isdigit():
        idx = int(target) - 1
        if 0 <= idx < len(profiles):
            target_email = profiles[idx]
        else:
            print(f"{UI.RED}[Error] Invalid index: {target}{UI.RESET}")
            return
    else:
        if target in profiles:
            target_email = target
        else:
            print(f"{UI.RED}[Error] Account not found: {target}{UI.RESET}")
            return
    
    if target_email == active:
        print(f"{UI.YELLOW}[Warning] Cannot remove active account.{UI.RESET}")
        return
    
    try:
        confirm = input(f"  Remove {target_email}? (y/N): ").strip().lower()
        if confirm not in ["y", "yes"]:
            print(f"{UI.DIM}Cancelled.{UI.RESET}")
            return
    except (EOFError, KeyboardInterrupt):
        print()
        return
    
    profile_dir = PROFILES_DIR / target_email
    try:
        shutil.rmtree(profile_dir)
        print(f"{UI.GREEN}[OK] Removed: {target_email}{UI.RESET}")
        
        data = get_account_data()
        if target_email in data.get("old", []):
            data["old"].remove(target_email)
            with open(ACCOUNTS_JSON, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
    except Exception as e:
        print(f"{UI.RED}[Error] Failed to remove: {e}{UI.RESET}")

def import_account(args):
    """Import account credentials from file."""
    if not args:
        print(f"{UI.RED}[Error] Please specify credentials file path.{UI.RESET}")
        return

    creds_path = Path(args[0])
    if not creds_path.exists():
        print(f"{UI.RED}[Error] File not found: {creds_path}{UI.RESET}")
        return

    try:
        with open(creds_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print(f"{UI.RED}[Error] Failed to read credentials: {e}{UI.RESET}")
        return

    creds_list = data if isinstance(data, list) else [data]
    imported = 0

    for creds in creds_list:
        email = creds.get("email")
        if not email and len(args) > 1 and len(creds_list) == 1:
            email = args[1]
            
        if not email or "@" not in email:
            print(f"{UI.RED}[Error] Invalid email format in credentials. Skipping.{UI.RESET}")
            continue

        profile_dir = GEMINI_DIR / "auth_profiles" / email
        profile_dir.mkdir(parents=True, exist_ok=True)

        try:
            access_token = creds.get("access_token") or creds.get("token", {}).get("access_token")
            refresh_token = creds.get("refresh_token") or creds.get("token", {}).get("refresh_token")
            expiry = creds.get("expiry") or creds.get("token", {}).get("expiry")

            if not access_token and refresh_token:
                print(f"  {UI.DIM}Exchanging refresh token for access token for {email}...{UI.RESET}")
                import requests
                from datetime import datetime, timedelta, timezone
                resp = requests.post("https://oauth2.googleapis.com/token", data={
                    "client_id": GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token"
                }, timeout=10)

                if resp.status_code == 200:
                    tokens = resp.json()
                    access_token = tokens.get("access_token")
                    expiry = (datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat().replace("+00:00", "") + "Z"
                else:
                    print(f"{UI.RED}[Error] Failed to exchange refresh token for {email}. Client ID mismatch or token expired.{UI.RESET}")
                    continue

            if not access_token:
                import shutil
                shutil.copy2(creds_path, profile_dir / "antigravity-oauth-token")
            else:
                standard_creds = {
                    "token": {
                        "access_token": access_token,
                        "token_type": "Bearer",
                        "refresh_token": refresh_token,
                        "expiry": expiry or ((datetime.now(timezone.utc) + timedelta(hours=1)).isoformat() + "Z")
                    },
                    "auth_method": creds.get("auth_method", "consumer"),
                    "email": email,
                    "id_token": creds.get("id_token"),
                    "scope": creds.get("scope", "https://www.googleapis.com/auth/userinfo.email openid https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/userinfo.profile")
                }
                with open(profile_dir / "antigravity-oauth-token", 'w', encoding='utf-8') as f:
                    json.dump(standard_creds, f, indent=2)

            print(f"{UI.GREEN}[OK] Imported: {email}{UI.RESET}")
            imported += 1
            if not get_active_account():
                fast_switch(email)
                
        except Exception as e:
            print(f"{UI.RED}[Error] Import failed for {email}: {e}{UI.RESET}")
            
    if imported > 0:
        print(f"\\n{UI.GREEN}[Success] Total {imported} accounts imported successfully.{UI.RESET}")

class OAuthCallbackHandler(BaseHTTPRequestHandler):
    """Handles Google OAuth callback on localhost."""
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        query = urlparse(self.path).query
        params = parse_qs(query)
        self.server.auth_code = params.get('code', [None])[0]
        
        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        
        success_msg = """
        <html>
        <body style='font-family: sans-serif; text-align: center; padding: 50px;'>
            <h1 style='color: #4CAF50;'>Authentication Successful!</h1>
            <p>You can close this window and return to the application.</p>
            <script>setTimeout(function() { window.close(); }, 2000);</script>
        </body>
        </html>
        """
        self.wfile.write(success_msg.encode('utf-8'))

def login_account(args):
    """Native Python OAuth flow to login and capture credentials to pool."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    
    redirect_uri = f"http://localhost:{port}/oauth2callback"
    
    from urllib.parse import urlencode
    auth_params = {
        "redirect_uri": redirect_uri,
        "access_type": "offline",
        "scope": " ".join(GOOGLE_SCOPES),
        "state": os.urandom(32).hex(),
        "response_type": "code",
        "client_id": GOOGLE_CLIENT_ID,
        "prompt": "select_account"
    }
    auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(auth_params)}"
    
    UI.header()
    print(f"\n{UI.CYAN}[OAuth] {t('starting_login')}{UI.RESET}")
    print(f"{UI.DIM}  Redirect URI: {redirect_uri}{UI.RESET}")
    print(f"\n  {UI.BOLD}Please open this URL if browser doesn't start:{UI.RESET}")
    print(f"  {UI.CYAN}{auth_url}{UI.RESET}\n")
    
    server = HTTPServer(('127.0.0.1', port), OAuthCallbackHandler)
    server.auth_code = None
    
    webbrowser.open(auth_url)
    
    print(f"  {UI.YELLOW}Waiting for authentication...{UI.RESET}")
    try:
        server.handle_request()
    except KeyboardInterrupt:
        print(f"\n  {UI.RED}Login cancelled.{UI.RESET}")
        return

    if not server.auth_code:
        print(f"\n  {UI.RED}[Error] Failed to capture authorization code.{UI.RESET}")
        return

    print(f"  {UI.GREEN}Code captured. Exchanging for tokens...{UI.RESET}")
    
    try:
        headers = {"User-Agent": "vscode/1.92.2"}
        token_data = {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "code": server.auth_code,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        
        resp = requests.post(GOOGLE_TOKEN_URL, data=token_data, headers=headers)
        resp.raise_for_status()
        tokens = resp.json()
        
        access_token = tokens.get("access_token")
        user_resp = requests.get(
            GOOGLE_USERINFO_URL, 
            headers={"Authorization": f"Bearer {access_token}", "User-Agent": "vscode/1.92.2"}
        )
        user_resp.raise_for_status()
        email = user_resp.json().get("email")
        
        if not email:
            print(f"\n  {UI.RED}[Error] Could not retrieve account email.{UI.RESET}")
            return

        expiry_iso = (datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat().replace("+00:00", "") + "Z"
        creds_obj = {
            "token": {
                "access_token": access_token,
                "token_type": "Bearer",
                "refresh_token": tokens.get("refresh_token"),
                "expiry": expiry_iso
            },
            "auth_method": "consumer",
            "id_token": tokens.get("id_token"),
            "scope": tokens.get("scope", "https://www.googleapis.com/auth/userinfo.email openid https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/userinfo.profile")
        }
        
        profile_dir = PROFILES_DIR / email
        profile_dir.mkdir(parents=True, exist_ok=True)
        
        with open(profile_dir / "antigravity-oauth-token", "w", encoding="utf-8") as f:
            json.dump(creds_obj, f, indent=2)
            
        print(f"\n{UI.GREEN}[OK] {t('login_success')} {UI.BOLD}{email}{UI.RESET}")
        
    except Exception as e:
        print(f"\n  {UI.RED}[Error] OAuth exchange failed: {e}{UI.RESET}")

    input(f"\n  {t('press_enter')}")

# --- Interactive Menu ---
def interactive_menu():
    """Interactive configuration menu."""
    while True:
        UI.header()
        
        config = load_config()
        auto_switch = config.get("auto_switch", DEFAULT_CONFIG["auto_switch"])
        active = get_active_account()
        profiles = get_profiles()

        print(f"\n  {UI.BOLD}{t('current_status')}:{UI.RESET}")
        print(f"  {t('active_account')} : {UI.GREEN}{active or 'None'}{UI.RESET}")
        is_enabled = auto_switch.get('enabled', True)
        enabled_text = t('enabled') if is_enabled else t('disabled')
        print(f"  {t('auto_switch')}    : {UI.GREEN if is_enabled else UI.RED}{enabled_text}{UI.RESET}")
        print(f"  {t('strategy')}       : {UI.CYAN}{auto_switch.get('strategy', 'claude-and-gemini3.5')}{UI.RESET}")
        print(f"  {t('threshold')}      : {UI.YELLOW}{auto_switch.get('threshold', 10)}%{UI.RESET}")
        
        print(f"\n  {UI.BOLD}{t('menu')}:{UI.RESET}")
        print(f"  {UI.line('-', 40)}")
        print(f"  {UI.CYAN}1{UI.RESET}. {t('switch_account')}")
        print(f"  {UI.CYAN}2{UI.RESET}. {t('switch_next')}")
        print(f"  {UI.CYAN}3{UI.RESET}. {t('change_strategy')}")
        print(f"  {UI.CYAN}4{UI.RESET}. {t('manage_pool')}")
        print(f"  {UI.CYAN}5{UI.RESET}. {t('toggle_auto')}")
        print(f"  {UI.CYAN}0{UI.RESET}. {t('exit')}")
        print(f"  {UI.line('-', 40)}")

        try:
            choice = input(f"\n  {t('enter_choice')} (0-5): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if choice == "0" or choice.lower() == "q":
            print(f"\n  {UI.GREEN}{t('goodbye')}{UI.RESET}\n")
            break

        elif choice == "1":
            print(f"\n  {UI.BOLD}{t('accounts')}:{UI.RESET}")
            for idx, p in enumerate(profiles):
                marker = f"{UI.GREEN}[*]{UI.RESET}" if p == active else "[ ]"
                print(f"  {idx + 1:02d}. {marker} {p}")
            try:
                acc_choice = input(f"\n  {t('enter_idx_email')}: ").strip()
                if acc_choice:
                    fast_switch(acc_choice)
                    time.sleep(1)
            except:
                pass

        elif choice == "2":
            switch_next()
            time.sleep(1)

        elif choice == "3":
            print(f"\n  {UI.BOLD}{t('select_strategy')}:{UI.RESET}")
            strategies = [
                ("1", "conservative"),
                ("2", "gemini3-first"),
                ("3", "claude-and-gemini3.5"),
                ("4", "custom")
            ]
            for idx, name in strategies:
                desc = t("strategy_desc").get(name, "")
                print(f"    {UI.CYAN}{idx}{UI.RESET}. {name.ljust(22)} - {desc}")
            
            try:
                s_choice = input(f"\n    {t('enter_choice')} [1-4]: ").strip()
                if s_choice == '1': handle_strategy(["conservative"])
                elif s_choice == '2': handle_strategy(["gemini3-first"])
                elif s_choice == '3': handle_strategy(["claude-and-gemini3.5"])
                elif s_choice == '4': handle_strategy(["custom"])
                time.sleep(1)
            except:
                pass

        elif choice == "4":
            handle_pool([])
            input(f"\n  {t('pool_back')} (Press Enter)...")

        elif choice == "5":
            handle_config(["enabled", "false" if is_enabled else "true"])
            time.sleep(1)

# --- Main CLI Router ---
def main():
    if os.name == 'nt':
        os.system('')
    
    if len(sys.argv) < 2:
        list_status()
        return
    
    if " " in sys.argv[1]:
        parts = sys.argv[1].split()
        command = parts[0].lower()
        args = parts[1:] + sys.argv[2:]
    else:
        command = sys.argv[1].lower()
        args = sys.argv[2:]
    
    if command == "next":
        switch_next()
    elif command == "menu":
        interactive_menu()
    elif command == "pool":
        handle_pool(args)
    elif command == "strategy":
        handle_strategy(args)
    elif command == "config":
        handle_config(args)
    elif command in ["list", "-l"]:
        list_status()
    elif command in ["help", "-h", "--help"]:
        list_status()
    elif command == "quota":
        run_quota_api_client()
    elif command == "usage":
        show_all_usage()
    elif command == "uninstall":
        # We delegate uninstall to install.py --uninstall
        installer_script = GEMINI_DIR / "install.py"
        if installer_script.exists():
            subprocess.run([sys.executable, str(installer_script), "--uninstall"])
        else:
            print("[Uninstall] Please run the installer script with --uninstall flag.")
    else:
        fast_switch(command)


def run_quota_pre_check():
    #!/usr/bin/env python3
    """
    BeforeAgent Hook: Quota Pre-Check
    Checks the active account's remaining quota before sending prompts, automatically switching if below the threshold.
    """
    import json
    import os
    import sys
    import subprocess
    import re
    import platform
    from pathlib import Path
    from datetime import datetime, timedelta, timezone

    # API Endpoints — fallback order: Sandbox → Daily → Prod (same as Antigravity-Manager)
    QUOTA_API_ENDPOINTS = [
        "https://daily-cloudcode-pa.sandbox.googleapis.com/v1internal:fetchAvailableModels",
        "https://daily-cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels",
        "https://cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels",
    ]
    # loadCodeAssist uses sandbox endpoint
    CODE_ASSIST_ENDPOINT = "https://daily-cloudcode-pa.sandbox.googleapis.com"
    CODE_ASSIST_API_VERSION = "v1internal"
    # User-Agent required for fetchAvailableModels access
    QUOTA_USER_AGENT = "antigravity-cli"

    GEMINI_DIR = Path(os.path.expanduser("~/.gemini/antigravity-cli"))
    OAUTH_CREDS_FILE = Path.home() / ".gemini" / "oauth_creds.json"
    AUTH_DATA_FILE = GEMINI_DIR / ".achange_data.json"
    DATA_FILE = GEMINI_DIR / ".achange_data.json"
    MANAGER_SCRIPT = GEMINI_DIR / "antigravity_cli_auth_manager.py"

    # Default configuration
    DEFAULT_THRESHOLD = 10 # 10% remaining triggers switch (integer percentage)
    DEFAULT_MODELS_TO_CHECK = ["gemini-3.5-pro-preview", "gemini-3.5-flash-preview", "claude-3-5-sonnet"]
    DEFAULT_CACHE_MINUTES = 3  # Cache quota check for 3 minutes
    DEFAULT_STRATEGY = "claude-and-gemini3.5"
    DEFAULT_PATTERN = "(gemini-3.5.*|claude.*)"


    def normalize_threshold(value):
        """Accept config thresholds as either percent integers or fractions."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = DEFAULT_THRESHOLD
        return value / 100 if value > 1 else value


    def log(message, level="INFO"):
        """Write log message to stderr (visible in Antigravity CLI debug)."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] [quota-pre-check] [{level}] {message}", file=sys.stderr)


    def code_assist_platform():
        """Return the platform metadata for the current OS/CPU."""
        machine = platform.machine().lower()
        if machine in ("x86_64", "amd64"):
            arch = "AMD64"
        elif machine in ("arm64", "aarch64"):
            arch = "ARM64"
        else:
            return "PLATFORM_UNSPECIFIED"

        if sys.platform == "win32":
            return "WINDOWS_AMD64" if arch == "AMD64" else "PLATFORM_UNSPECIFIED"
        if sys.platform == "darwin":
            return f"DARWIN_{arch}"
        if sys.platform.startswith("linux"):
            return f"LINUX_{arch}"
        return "PLATFORM_UNSPECIFIED"


    def load_config():
        """Load configuration from auth_config.json."""
        config = {
            "threshold": DEFAULT_THRESHOLD / 100,
            "models_to_check": DEFAULT_MODELS_TO_CHECK,
            "enabled": True,
            "cache_minutes": DEFAULT_CACHE_MINUTES,
            "strategy": DEFAULT_STRATEGY,
            "model_pattern": DEFAULT_PATTERN,
            "custom_model_pattern": "",
        }
        
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f).get("config", {})
                    auto_switch = data.get("auto_switch", {})
                    config["threshold"] = normalize_threshold(auto_switch.get("threshold", DEFAULT_THRESHOLD))
                    config["enabled"] = auto_switch.get("enabled", True)
                    config["models_to_check"] = auto_switch.get("models_to_check", DEFAULT_MODELS_TO_CHECK)
                    config["cache_minutes"] = auto_switch.get("cache_minutes", DEFAULT_CACHE_MINUTES)
                    config["strategy"] = auto_switch.get("strategy", DEFAULT_STRATEGY)
                    config["model_pattern"] = auto_switch.get("model_pattern", DEFAULT_PATTERN)
                    config["custom_model_pattern"] = auto_switch.get("custom_model_pattern", "")
            except:
                pass
        
        return config


    def load_cache():
        """Load cached quota information."""
        if not DATA_FILE.exists():
            return None
        
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                cache = json.load(f).get("quota_cache", {})
            if not cache: return None
            
            # Check if cache is expired
            cache_time = datetime.fromisoformat(cache.get("timestamp", "2000-01-01T00:00:00"))
            cache_minutes = cache.get("cache_minutes", DEFAULT_CACHE_MINUTES)
            
            if datetime.now() - cache_time > timedelta(minutes=cache_minutes):
                log(f"Cache expired (>{cache_minutes}min old)", "DEBUG")
                return None
            
            return cache
        except Exception as e:
            log(f"Failed to load cache: {e}", "DEBUG")
            return None


    def save_cache(buckets, session_id, cache_minutes):
        """Save quota information to cache."""
        try:
            state = {}
            if DATA_FILE.exists():
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    state = json.load(f)
            state["quota_cache"] = {
                "timestamp": datetime.now().isoformat(),
                "session_id": session_id,
                "buckets": buckets,
                "cache_minutes": cache_minutes,
            }
            with open(DATA_FILE, 'w', encoding='utf-8') as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            log(f"Failed to save cache: {e}", "DEBUG")


    def load_oauth_token():
        """Load OAuth access token from system keyring."""
        try:
            import secretstorage
            conn = secretstorage.dbus_init()
            collection = secretstorage.get_default_collection(conn)
            items = list(collection.search_items(
                {"service": "gemini", "username": "antigravity"}
            ))
            conn.close()
            if items:
                secret = items[0].get_secret()
                if secret:
                    creds = json.loads(secret)
                    return creds.get("token", {}).get("access_token")
        except:
            pass
        # Fallback: try file
        if OAUTH_CREDS_FILE.exists():
            try:
                with open(OAUTH_CREDS_FILE, 'r', encoding='utf-8') as f:
                    creds = json.load(f)
                return creds.get("token", {}).get("access_token") or creds.get("access_token")
            except:
                pass
        return None


    def call_api(endpoint, access_token, payload):
        """Make an API call using requests."""
        try:
            import requests
            
            url = f"{CODE_ASSIST_ENDPOINT}/{CODE_ASSIST_API_VERSION}:{endpoint}"
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
            
            response = requests.post(url, headers=headers, json=payload, timeout=10)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            log(f"API call failed: {e}", "ERROR")
            return None


    def get_project_id(access_token):
        """Get cloudaicompanionProject ID via loadCodeAssist API."""
        payload = {
            "metadata": {
                "ideType": "GEMINI_CLI",
                "platform": code_assist_platform(),
                "pluginType": "GEMINI",
            }
        }
        
        result = call_api("loadCodeAssist", access_token, payload)
        if result:
            return result.get("cloudaicompanionProject")
        return None


    def get_quota_info(access_token, project_id):
        """Get quota information via fetchAvailableModels API (includes Claude).
        Falls back through sandbox → daily → prod endpoints.
        """
        payload = {"project": project_id} if project_id else {}
        
        try:
            import requests
            for ep_url in QUOTA_API_ENDPOINTS:
                try:
                    headers = {
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                        "User-Agent": QUOTA_USER_AGENT,
                    }
                    response = requests.post(ep_url, headers=headers, json=payload, timeout=10)
                    
                    if response.status_code == 403 and payload:
                        response = requests.post(ep_url, headers=headers, json={}, timeout=10)
                    
                    if response.status_code in (429, 500, 502, 503, 504):
                        continue
                    
                    response.raise_for_status()
                    return response.json()
                except Exception:
                    continue
        except Exception as e:
            log(f"API call failed: {e}", "ERROR")
        return None


    def check_quota(config, session_id):
        """
        Check quota status based on strategy.
        Returns (buckets, should_switch, reason)
        """
        cache_minutes = config["cache_minutes"]
        
        # Try loading from cache first
        cache = load_cache()
        if cache:
            if cache.get("session_id") == session_id:
                log(f"Using cached quota (expires in {cache_minutes}min)", "DEBUG")
                buckets = cache.get("buckets", [])
            else:
                log("New session detected, refreshing quota", "INFO")
                cache = None
        
        if not cache:
            access_token = load_oauth_token()
            if not access_token:
                log("No OAuth token found", "WARN")
                return None, False, "No token"
            
            project_id = get_project_id(access_token)
            if not project_id:
                log("Could not get project ID", "WARN")
                return None, False, "No project ID"
            
            quota_result = get_quota_info(access_token, project_id)
            if not quota_result:
                log("Could not get quota info", "WARN")
                return None, False, "Api Failed"
            
            # Normalize fetchAvailableModels format to buckets list
            buckets = []
            if "models" in quota_result:
                for model_id, info in quota_result["models"].items():
                    quota_info = info.get("quotaInfo", {})
                    if quota_info and "remainingFraction" in quota_info:
                        buckets.append({
                            "modelId": model_id,
                            "remainingFraction": quota_info.get("remainingFraction"),
                            "resetTime": quota_info.get("resetTime", ""),
                        })
            elif "buckets" in quota_result:
                # Legacy format fallback
                buckets = quota_result["buckets"]
            
            if not buckets:
                log("Could not get quota info", "WARN")
                return None, False, "Api Failed"
            
            save_cache(buckets, session_id, cache_minutes)
        
        # --- Strategy Check ---
        threshold = config["threshold"]
        strategy = config["strategy"]
        
        target_buckets = []
        
        if strategy == "conservative":
            target_buckets = [b for b in buckets if b.get("remainingFraction") is not None]
            log("Strategy: conservative (checking ALL models)", "DEBUG")
        
        elif strategy in ["gemini3-first", "claude-and-gemini3.5"]:
            pattern = config["model_pattern"]
            try:
                regex = re.compile(pattern)
                target_buckets = [
                    b for b in buckets 
                    if b.get("modelId") and regex.match(b["modelId"]) and b.get("remainingFraction") is not None
                ]
                log(f"Strategy: {strategy} (pattern: {pattern})", "DEBUG")
            except:
                log(f"Invalid regex: {pattern}", "WARN")
                target_buckets = []
        
        elif strategy == "custom":
            pattern = config.get("custom_model_pattern") or config["model_pattern"]
            try:
                regex = re.compile(pattern)
                target_buckets = [
                    b for b in buckets 
                    if b.get("modelId") and regex.match(b["modelId"]) and b.get("remainingFraction") is not None
                ]
                log(f"Strategy: custom (pattern: {pattern})", "DEBUG")
            except:
                log(f"Invalid regex: {pattern}", "WARN")
                target_buckets = []
        
        # Fallback to models_to_check if no targets found (e.g. pattern mismatch)
        if not target_buckets and config["models_to_check"]:
            log("Strategy matched no models, fallback to models_to_check list", "DEBUG")
            target_buckets = [
                b for b in buckets
                if b.get("modelId") in config["models_to_check"] and b.get("remainingFraction") is not None
            ]
        
        if not target_buckets:
            log("No target models found to check", "WARN")
            return buckets, False, "No targets"
        
        # Check if ALL target buckets are below threshold
        all_low = True
        low_details = []
        
        for bucket in target_buckets:
            remaining = bucket.get("remainingFraction", 1.0)
            model_id = bucket.get("modelId", "unknown")
            
            if remaining > threshold:
                all_low = False
            else:
                low_details.append(f"{model_id}: {remaining * 100:.1f}%")
                
        if all_low:
            return buckets, True, ", ".join(low_details)
        else:
            return buckets, False, "Quota OK"


    def switch_account():
        """Call the installed manager directly to switch accounts."""
        if not MANAGER_SCRIPT.exists():
            log(f"Manager script not found: {MANAGER_SCRIPT}", "ERROR")
            return False

        try:
            result = subprocess.run(
                [sys.executable, str(MANAGER_SCRIPT), "next"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                log("Account switched successfully", "INFO")
                # Clear quota cache so next check fetches fresh data
                if DATA_FILE.exists():
                    try:
                        with open(DATA_FILE, 'r', encoding='utf-8') as f:
                            state = json.load(f)
                        state.pop("quota_cache", None)
                        with open(DATA_FILE, 'w', encoding='utf-8') as f:
                            json.dump(state, f, indent=2)
                    except Exception as e:
                        log(f"Failed to clear quota cache: {e}", "DEBUG")
                return True
            else:
                log(f"Account switch failed: {result.stderr}", "ERROR")
                return False
        except Exception as e:
            log(f"Failed to call auth manager: {e}", "ERROR")
            return False


    def main():
        """Main entry point for BeforeAgent hook."""
        try:
            # Read context from stdin
            raw_input = sys.stdin.read()
            context = json.loads(raw_input) if raw_input.strip() else {}
        except:
            context = {}
        
        session_id = context.get("session_id", "unknown")
        
        # Load configuration
        config = load_config()
        
        if not config["enabled"]:
            log("Quota pre-check disabled", "INFO")
            print("{}")
            sys.exit(0)
        
        # Check quota
        buckets, should_switch, reason = check_quota(config, session_id)
        
        # Prepare output
        output = {}
        
        if not buckets:
            log(f"Quota check skipped: {reason}", "WARN")
            print(json.dumps(output, ensure_ascii=False))
            sys.exit(0)
        
        if not should_switch:
            threshold_pct = config["threshold"] * 100
            log(f"Quota OK (threshold: {threshold_pct:.0f}%). Strategy: {config['strategy']}", "INFO")
            print(json.dumps(output, ensure_ascii=False))
            sys.exit(0)
        
        # Low quota detected - switch account
        log(f"Low quota detected ({reason}). Switching...", "WARN")
        
        if switch_account():
            output["systemMessage"] = (
                f"⚡ **账号已自动切换** | Account Auto-Switched\n"
                f"   检测到配额不足: {reason}\n"
                f"   Detected low quota, switched to next account.\n"
                f" 🔄 **正在重启** | Restarting..."
            )
        else:
            output["systemMessage"] = (
                f"⚠️ **配额不足警告** | Low Quota Warning\n"
                f"   原因: {reason}\n"
                f"   自动切换失败，请手动运行: achange next"
            )
        
        print(json.dumps(output, ensure_ascii=False))
        sys.exit(0)


    main()

def run_quota_auto_switch():
    #!/usr/bin/env python3
    """
    Antigravity CLI Quota Auto-Switch Hook
    AfterAgent hook script for automatic account switching when quota is exhausted.
    """
    import json
    import os
    import re
    import subprocess
    import sys
    from pathlib import Path

    # --- Configuration ---
    GEMINI_DIR = Path(os.path.expanduser("~/.gemini/antigravity-cli"))
    DATA_FILE = GEMINI_DIR / ".achange_data.json"
    DATA_FILE = GEMINI_DIR / ".achange_data.json"
    MANAGER_SCRIPT = GEMINI_DIR / "antigravity_cli_auth_manager.py"

    DEFAULT_CONFIG = {
        "auto_switch": {
            "enabled": True,
            "strategy": "claude-and-gemini3.5",
            "model_pattern": "(gemini-3.5.*|claude.*)",
            "threshold": 10,
            "max_retries": 3,
            "notify_on_switch": True
        }
    }

    # Quota error patterns (case-insensitive matching)
    QUOTA_ERROR_PATTERNS = [
        # HTTP status codes
        r"429",
        r"403.*quota",
        
        # API error messages
        r"Resource exhausted",
        r"Quota exceeded",
        r"rate limit",
        r"RESOURCE_EXHAUSTED",
        
        # Antigravity CLI UI / error messages
        r"Usage limit reached",
        r"limit reached for all.*models",
        r"Access resets at",
        r"Keep trying.*Stop",
        
        # Validation errors
        r"PERMISSION_DENIED.*VALIDATION_REQUIRED",
        r"Please verify your account",
    ]


    def log(message):
        """Log message to stderr (visible to user but not parsed by CLI)."""
        print(message, file=sys.stderr)


    def load_config():
        """Load configuration from file."""
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f).get("config", {})
            except:
                pass
        return DEFAULT_CONFIG.copy()


    def update_state(update_func):
        state = {}
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    state = json.load(f)
            except: pass
        update_func(state)
        try:
            with open(DATA_FILE, 'w', encoding='utf-8') as f:
                json.dump(state, f, indent=2)
        except: pass

    def get_retry_count():
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f).get("retry_count", 0)
            except: pass
        return 0

    def set_retry_count(count):
        def _update(s): s["retry_count"] = count
        update_state(_update)

    def reset_retry_count():
        def _update(s): s.pop("retry_count", None)
        update_state(_update)

    def set_error_state(retry_count):
        def _update(s): s["quota_error"] = {"error": True, "retry_count": retry_count}
        update_state(_update)

    def clear_error_state():
        def _update(s): s.pop("quota_error", None)
        update_state(_update)


    def is_quota_error(response):
        """Check if response contains quota-related error."""
        response_lower = response.lower()
        for pattern in QUOTA_ERROR_PATTERNS:
            if re.search(pattern, response_lower, re.IGNORECASE):
                return True
        return False


    def switch_to_next():
        """Call the installed manager directly to switch accounts."""
        if not MANAGER_SCRIPT.exists():
            log(f"[Auth Manager] Manager script not found: {MANAGER_SCRIPT}")
            return None

        try:
            result = subprocess.run(
                [sys.executable, str(MANAGER_SCRIPT), "next"],
                capture_output=True,
                text=True,
                timeout=10
            )
            # Extract new account from output
            output = result.stdout + result.stderr
            match = re.search(r'Switched to (\S+)', output)
            if match:
                return match.group(1)
            return "next account"
        except Exception as e:
            log(f"[Auth Manager] Switch failed: {e}")
            return None


    def main():
        """Main hook entry point."""
        try:
            # Read context from stdin
            try:
                context = json.load(sys.stdin)
            except:
                # No valid input, pass through
                print("{}")
                sys.exit(0)
            
            response = context.get("prompt_response", "")
            
            # Load config
            config = load_config()
            auto_switch = config.get("auto_switch", {})
            
            # Check if auto-switch is enabled
            if not auto_switch.get("enabled", True):
                print("{}")
                sys.exit(0)
            
            # Check for quota error
            if not is_quota_error(response):
                # No error, reset retry count and clear error state
                reset_retry_count()
                clear_error_state()  # Clear state for BeforeAgent
                print("{}")
                sys.exit(0)
            
            # Quota error detected - IMMEDIATELY write error state
            current_retry = get_retry_count()
            set_error_state(current_retry)
            
            max_retries = auto_switch.get("max_retries", 3)
            
            if current_retry >= max_retries:
                log(f"⚠️ [Auth Manager] Max retries ({max_retries}) reached. All accounts may be exhausted.")
                reset_retry_count()
                clear_error_state()  # Clear state since we've given up
                print("{}")
                sys.exit(0)
            
            # Switch account
            new_account = switch_to_next()
            
            if new_account:
                set_retry_count(current_retry + 1)
                
                # Build message based on language
                lang = config.get("language", "en")
                if lang == "cn":
                    msg = f"🔄 配额已耗尽，已自动切换到账号：{new_account}。正在重试请求... ({current_retry + 1}/{max_retries})"
                else:
                    msg = f"🔄 Quota exhausted. Switched to: {new_account}. Retrying... ({current_retry + 1}/{max_retries})"
                
                # Log to stderr (visible in debug console)
                log(f"⚠️ [Auth Manager] {msg}")
                
                # Output JSON with retry decision
                result = {
                    "decision": "retry",
                    "systemMessage": msg
                }
                print(json.dumps(result))
                

                sys.exit(0)
            else:
                log("⚠️ [Auth Manager] Failed to switch account.")
                print("{}")
                sys.exit(0)
        
        except Exception as e:
            log(f"⚠️ [Auth Manager] Error: {e}")
            print("{}")
            sys.exit(0)


    main()


# ── Per-account usage helpers ─────────────────────────────────────────

QUOTA_API_ENDPOINTS = [
    "https://daily-cloudcode-pa.sandbox.googleapis.com/v1internal:fetchAvailableModels",
    "https://daily-cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels",
    "https://cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels",
]
CODE_ASSIST_ENDPOINT = "https://daily-cloudcode-pa.sandbox.googleapis.com"
CODE_ASSIST_API_VERSION = "v1internal"
QUOTA_USER_AGENT = "antigravity-cli"


def _code_assist_platform():
    import platform
    machine = platform.machine().lower()
    arch = "AMD64" if machine in ("x86_64", "amd64") else "ARM64" if machine in ("arm64", "aarch64") else "PLATFORM_UNSPECIFIED"
    if arch == "PLATFORM_UNSPECIFIED":
        return arch
    if sys.platform == "win32":
        return "WINDOWS_AMD64" if arch == "AMD64" else "PLATFORM_UNSPECIFIED"
    if sys.platform == "darwin":
        return f"DARWIN_{arch}"
    if sys.platform.startswith("linux"):
        return f"LINUX_{arch}"
    return "PLATFORM_UNSPECIFIED"


def _refresh_access_token(refresh_token):
    """Exchange a refresh token for a fresh access token using the Google OAuth endpoint.
    Returns (access_token, None) on success or (None, error_msg) on failure."""
    try:
        r = requests.post(GOOGLE_TOKEN_URL, data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }, timeout=30)
        r.raise_for_status()
        data = r.json()
        return data.get("access_token"), None
    except requests.RequestException as e:
        detail = _fmt_req_exc(e)
        if isinstance(e, requests.HTTPError) and e.response is not None:
            try:
                body = e.response.json()
                desc = body.get("error_description", body.get("error", ""))
                if desc:
                    detail = f"{detail} ({desc})"
            except Exception:
                pass
        return None, detail
    arch = "AMD64" if machine in ("x86_64", "amd64") else "ARM64" if machine in ("arm64", "aarch64") else "PLATFORM_UNSPECIFIED"
    if arch == "PLATFORM_UNSPECIFIED":
        return arch
    if sys.platform == "win32":
        return "WINDOWS_AMD64" if arch == "AMD64" else "PLATFORM_UNSPECIFIED"
    if sys.platform == "darwin":
        return f"DARWIN_{arch}"
    if sys.platform.startswith("linux"):
        return f"LINUX_{arch}"
    return "PLATFORM_UNSPECIFIED"


def _fmt_req_exc(e):
    """Format a requests.RequestException into a short string."""
    if isinstance(e, requests.Timeout):
        return "timeout"
    if isinstance(e, requests.ConnectionError):
        return "connection error"
    if isinstance(e, requests.HTTPError):
        return f"HTTP {e.response.status_code}" if e.response is not None else "HTTP error"
    return str(e).split(":")[0].strip() or str(e)[:60]


def _fetch_account_quota(access_token, timeout=QUOTA_TIMEOUT):
    """Fetch project info + quota data for a single access token.
    Returns (project_id, tier_label, quota_response, None) on success,
    (None, None, None, error_msg) on failure."""
    try:
        r = requests.post(
            f"{CODE_ASSIST_ENDPOINT}/{CODE_ASSIST_API_VERSION}:loadCodeAssist",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            json={"metadata": {"ideType": "GEMINI_CLI", "platform": _code_assist_platform(), "pluginType": "GEMINI"}},
            timeout=timeout,
        )
        r.raise_for_status()
        load_result = r.json()
    except requests.RequestException as e:
        return (None, None, None, f"loadCodeAssist: {_fmt_req_exc(e)}")

    project_id = load_result.get("cloudaicompanionProject")
    if not project_id:
        return (None, None, None, "no project_id in response")

    tier = load_result.get("currentTier", {})
    tier_label = f"{tier.get('name', 'unknown')} ({tier.get('id', '?')})"

    payload = {"project": project_id}
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "User-Agent": QUOTA_USER_AGENT,
    }
    quota_response = None
    last_error = None
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _try_ep(ep):
        try:
            r = requests.post(ep, headers=headers, json=payload, timeout=timeout)
            if r.status_code == 403:
                r = requests.post(ep, headers=headers, json={}, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504):
                return None
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            return _fmt_req_exc(e)

    executor = ThreadPoolExecutor(max_workers=3)
    fs = {executor.submit(_try_ep, ep): ep for ep in QUOTA_API_ENDPOINTS}
    try:
        for f in as_completed(fs):
            result = f.result()
            if result is None:
                continue
            if isinstance(result, dict):
                quota_response = result
                break
            last_error = result
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    if quota_response is None:
        return (None, None, None, last_error or "all quota endpoints failed")
    return (project_id, tier_label, quota_response, None)


def _reauthenticate_account(email):
    """Run OAuth flow to re-authenticate a specific account."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]

    redirect_uri = f"http://localhost:{port}/oauth2callback"
    from urllib.parse import urlencode
    auth_params = {
        "redirect_uri": redirect_uri,
        "access_type": "offline",
        "scope": " ".join(GOOGLE_SCOPES),
        "state": os.urandom(32).hex(),
        "response_type": "code",
        "client_id": GOOGLE_CLIENT_ID,
        "prompt": "select_account"
    }
    auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(auth_params)}"

    print(f"     Opening browser for {UI.CYAN}{email}{UI.RESET}...")
    server = HTTPServer(('127.0.0.1', port), OAuthCallbackHandler)
    server.auth_code = None
    webbrowser.open(auth_url)

    print(f"     {UI.YELLOW}Waiting for authentication...{UI.RESET}")
    try:
        server.handle_request()
    except KeyboardInterrupt:
        print(f"     {UI.RED}Cancelled.{UI.RESET}")
        return

    if not server.auth_code:
        print(f"     {UI.RED}Failed to capture auth code.{UI.RESET}")
        return

    try:
        r = requests.post(GOOGLE_TOKEN_URL, data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "code": server.auth_code,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }, headers={"User-Agent": "vscode/1.92.2"})
        r.raise_for_status()
        tokens = r.json()

        access_token = tokens.get("access_token")
        user_resp = requests.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}", "User-Agent": "vscode/1.92.2"})
        user_resp.raise_for_status()
        new_email = user_resp.json().get("email")
        if not new_email:
            print(f"     {UI.RED}Could not retrieve email.{UI.RESET}")
            return

        expiry_iso = (datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat().replace("+00:00", "") + "Z"
        creds_obj = {
            "token": {
                "access_token": access_token,
                "token_type": "Bearer",
                "refresh_token": tokens.get("refresh_token"),
                "expiry": expiry_iso
            },
            "auth_method": "consumer",
            "id_token": tokens.get("id_token"),
            "scope": tokens.get("scope", "https://www.googleapis.com/auth/userinfo.email openid https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/userinfo.profile")
        }

        profile_dir = PROFILES_DIR / new_email
        profile_dir.mkdir(parents=True, exist_ok=True)
        with open(profile_dir / "antigravity-oauth-token", "w", encoding="utf-8") as f:
            json.dump(creds_obj, f, indent=2)

        print(f"     {UI.GREEN}Re-authenticated: {UI.BOLD}{new_email}{UI.RESET}")
    except Exception as e:
        print(f"     {UI.RED}OAuth failed: {e}{UI.RESET}")


def show_all_usage():
    """Show quota/usage for every configured account."""
    profiles = get_profiles()
    if not profiles:
        print(f"{UI.RED}[Error] No profiles found.{UI.RESET}")
        return

    lang = get_lang()
    nl = "\n"
    print()
    print("=" * 74)
    print("📊  Account Usage Overview" if lang == "en" else "📊  账号使用概览")
    print("=" * 74)

    for i, email in enumerate(profiles, 1):
        profile_dir = PROFILES_DIR / email
        creds_file = profile_dir / "antigravity-oauth-token"
        if not creds_file.exists():
            print(f"{nl}{i:02d}. {UI.YELLOW}{email}{UI.RESET}  — no credentials file")
            continue

        try:
            with open(creds_file, "r", encoding="utf-8") as f:
                wrapped = json.load(f)
            token_obj = wrapped.get("token", {})
            access_token = token_obj.get("access_token")
            if not access_token:
                print(f"{nl}{i:02d}. {UI.YELLOW}{email}{UI.RESET}  — no access token")
                continue
        except Exception as e:
            print(f"{nl}{i:02d}. {UI.RED}{email}{UI.RESET}  — error reading creds: {e}")
            continue

        active = get_active_account()
        active_tag = f"  {UI.GREEN}[active]{UI.RESET}" if email == active else ""
        print(f"{nl}{i:02d}. {UI.CYAN}{email}{UI.RESET}{active_tag}")

        def _status(msg):
            print(f"\r     ⟳ {msg:<50}\r", end="", flush=True)

        _status("fetching...")

        expiry_str = token_obj.get("expiry")
        needs_refresh = False
        if expiry_str:
            try:
                exp_dt = datetime.fromisoformat(expiry_str.replace("Z", "+00:00"))
                if datetime.now(timezone.utc) >= exp_dt - timedelta(seconds=60):
                    needs_refresh = True
            except Exception:
                needs_refresh = True
        else:
            needs_refresh = True

        if needs_refresh:
            refresh_token = token_obj.get("refresh_token")
            if refresh_token:
                new_token, _ = _refresh_access_token(refresh_token)
                if new_token:
                    access_token = new_token

        result = _fetch_account_quota(access_token)
        if result[0] is None and "401" in str(result[3]):
            _status("401 — refreshing token...")
            refresh_token = token_obj.get("refresh_token")
            if not refresh_token:
                print(f"\r     ❌ no refresh token — {result[3]}")
                continue
            new_token, refresh_err = _refresh_access_token(refresh_token)
            if new_token:
                _status("retrying fetch...")
                result = _fetch_account_quota(new_token)
            else:
                print(f"\r     ❌ {result[3]} — refresh: {refresh_err}")
                print(f"\r     ? Login again for {UI.CYAN}{email}{UI.RESET}? (y/N): ", end="", flush=True)
                try:
                    reply = input().strip().lower()
                    if reply == "y":
                        _reauthenticate_account(email)
                except (EOFError, KeyboardInterrupt):
                    pass
                continue

        if result[0] is None:
            print(f"\r     ❌ {result[3]}")
            continue

        _, tier_label, quota_response = result[:3]

        if not quota_response or "models" not in quota_response:
            print("     No quota data returned" if lang == "en" else "     无配额数据")
            continue

        models = quota_response.get("models", {})

        model_groups = {}
        na_models = []
        for mid, info in models.items():
            if mid.startswith(("chat_", "tab_")) or mid == "gpt-oss-120b-medium":
                continue
            qi = info.get("quotaInfo", {})
            frac = qi.get("remainingFraction")
            if frac is None:
                frac = 0.0
            pct = round(frac * 100, 1)
            entry = model_groups.setdefault(pct, {"mids": [], "reset_times": set()})
            entry["mids"].append(mid)
            reset = qi.get("resetTime")
            if reset:
                entry["reset_times"].add(reset)

        if not model_groups and not na_models:
            print("     " + ("All N/A" if lang == "en" else "全部 N/A"))
            continue

        sorted_groups = sorted(model_groups.items(), key=lambda x: -x[0])

        def _model_key(m):
            return (0 if m.startswith("claude") else 1 if m.startswith("gemini") else 2, m)

        def _reset_str(reset_times):
            if not reset_times:
                return ""
            rt = next(iter(reset_times))
            try:
                dt = datetime.fromisoformat(rt.replace("Z", "+00:00"))
                diff = dt - datetime.now(timezone.utc)
                days = diff.total_seconds() / 86400
                if lang == "en":
                    return f" (reset in {days:.1f}d)" if days >= 0 else " (resetting)"
                else:
                    return f" (重置于 {days:.1f}d 后)" if days >= 0 else " (重置中)"
            except Exception:
                return ""

        for pct, entry in sorted_groups:
            dot = "🔴" if pct < 10 else "🟡" if pct < 30 else "🟢"
            mids_sorted = sorted(entry["mids"], key=_model_key)
            preview = ", ".join(mids_sorted[:3])
            n = len(mids_sorted)
            suffix = ", ..." if n > 3 else ""
            print(f"     {dot} {pct:.1f}%  ({n} model{'s' if n != 1 else ''} - {preview}{suffix}){_reset_str(entry['reset_times'])}")

        if na_models:
            na_sorted = sorted(na_models, key=_model_key)
            preview = ", ".join(na_sorted[:3])
            n = len(na_sorted)
            suffix = ", ..." if n > 3 else ""
            print(f"     ⚪ N/A  ({n} model{'s' if n != 1 else ''} - {preview}{suffix})")

    print()
    print("=" * 74)


def run_quota_api_client():
    #!/usr/bin/env python3
    """
    Antigravity CLI Quota API Client
    Interfaces with the Google Code Assist API to retrieve real-time quota data.
    Uses fetchAvailableModels (returns all models including Claude) instead of
    retrieveUserQuota (Gemini-only).
    """
    import json
    import os
    import platform
    import sys
    from pathlib import Path
    from datetime import datetime, timezone
    import requests

    # API Endpoints — fallback order: Sandbox → Daily → Prod (same as Antigravity-Manager)
    QUOTA_API_ENDPOINTS = [
        "https://daily-cloudcode-pa.sandbox.googleapis.com/v1internal:fetchAvailableModels",
        "https://daily-cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels",
        "https://cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels",
    ]
    # loadCodeAssist still uses sandbox endpoint (same as Antigravity-Manager)
    CODE_ASSIST_ENDPOINT = "https://daily-cloudcode-pa.sandbox.googleapis.com"
    CODE_ASSIST_API_VERSION = "v1internal"
    # User-Agent required for fetchAvailableModels access
    QUOTA_USER_AGENT = "antigravity-cli"

    # Fix Windows console encoding
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    # API Endpoints for Antigravity CLI
    CODE_ASSIST_ENDPOINT = "https://cloudcode-pa.googleapis.com"
    CODE_ASSIST_API_VERSION = "v1internal"

    GEMINI_DIR = Path(os.path.expanduser("~/.gemini/antigravity-cli"))
    OAUTH_CREDS_FILE = Path.home() / ".gemini" / "oauth_creds.json"
    DATA_FILE = GEMINI_DIR / ".achange_data.json"


    def code_assist_platform():
        """Return the platform metadata for the current OS/CPU."""
        machine = platform.machine().lower()
        if machine in ("x86_64", "amd64"):
            arch = "AMD64"
        elif machine in ("arm64", "aarch64"):
            arch = "ARM64"
        else:
            return "PLATFORM_UNSPECIFIED"

        if sys.platform == "win32":
            return "WINDOWS_AMD64" if arch == "AMD64" else "PLATFORM_UNSPECIFIED"
        if sys.platform == "darwin":
            return f"DARWIN_{arch}"
        if sys.platform.startswith("linux"):
            return f"LINUX_{arch}"
        return "PLATFORM_UNSPECIFIED"


    def get_lang():
        """Get current language from config."""
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f).get("config", {}).get("language", "en")
            except:
                pass
        return "en"


    def load_oauth_token():
        """Load OAuth access token from system keyring."""
        try:
            import secretstorage
            conn = secretstorage.dbus_init()
            collection = secretstorage.get_default_collection(conn)
            items = list(collection.search_items(
                {"service": "gemini", "username": "antigravity"}
            ))
            conn.close()
            if items:
                secret = items[0].get_secret()
                if secret:
                    creds = json.loads(secret)
                    token = creds.get("token", {})
                    access_token = token.get("access_token")
                    expiry = token.get("expiry")
                    if expiry:
                        try:
                            exp_str = expiry.replace("Z", "+00:00")
                            exp_dt = datetime.fromisoformat(exp_str)
                            if datetime.now(timezone.utc) > exp_dt:
                                print("⚠️  Warning: OAuth token may be expired", file=sys.stderr)
                        except:
                            pass
                    return access_token
        except:
            pass
        # Fallback: try file
        if OAUTH_CREDS_FILE.exists():
            try:
                with open(OAUTH_CREDS_FILE, 'r', encoding='utf-8') as f:
                    creds = json.load(f)
                return creds.get("token", {}).get("access_token") or creds.get("access_token")
            except:
                pass
        raise FileNotFoundError(f"OAuth credentials not found in keyring or file")


    def call_load_code_assist(access_token):
        """
        Call loadCodeAssist API to get cloudaicompanionProject.
        """
        url = f"{CODE_ASSIST_ENDPOINT}/{CODE_ASSIST_API_VERSION}:loadCodeAssist"
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "metadata": {
                "ideType": "GEMINI_CLI",
                "platform": code_assist_platform(),
                "pluginType": "GEMINI",
            }
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                lang = get_lang()
                if lang == "cn":
                    print("⚠️ 凭据已过期 (401)，尝试通过 Antigravity CLI 强制刷新...")
                else:
                    print("⚠️ Token expired (401). Attempting to refresh via Antigravity CLI...")
                    
                try:
                    import subprocess
                    is_windows = sys.platform == 'win32'
                    
                    # Execute a quick print command to trigger auto-refresh
                    subprocess.run(
                        ["agy", "-p", "ping"], 
                        check=True, 
                        stdout=subprocess.DEVNULL, 
                        stderr=subprocess.DEVNULL,
                        shell=is_windows
                    )
                    
                    # Reload token
                    new_token = load_oauth_token()
                    if new_token != access_token:
                        if lang == "cn":
                            print("✅ 凭据刷新成功，重试中...")
                        else:
                            print("✅ Token refreshed. Retrying...")
                        headers["Authorization"] = f"Bearer {new_token}"
                        response = requests.post(url, headers=headers, json=payload, timeout=30)
                        response.raise_for_status()
                        return response.json()
                    else:
                        if lang == "cn":
                            print("❌ 凭据刷新失败。")
                        else:
                            print("❌ Token refresh failed.")
                except Exception as refresh_err:
                    print(f"❌ Failed to auto-refresh token: {refresh_err}", file=sys.stderr)

            print(f"❌ Error calling loadCodeAssist: {e}", file=sys.stderr)
            if hasattr(e, 'response') and e.response is not None:
                print(f"   Response: {e.response.text}", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            print(f"❌ Error calling loadCodeAssist: {e}", file=sys.stderr)
            return None


    def call_fetch_available_models(access_token, project_id):
        """
        Call fetchAvailableModels API to get quota for ALL models (Gemini + Claude + etc).
        Uses multi-endpoint fallback: sandbox → daily → prod.
        Requires specific User-Agent to access this endpoint.
        """
        payload = {"project": project_id} if project_id else {}
        
        for ep_url in QUOTA_API_ENDPOINTS:
            try:
                headers = {
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "User-Agent": QUOTA_USER_AGENT,
                }
                response = requests.post(ep_url, headers=headers, json=payload, timeout=30)
                
                if response.status_code == 403 and payload:
                    # Retry without project_id on 403 (same logic as Antigravity-Manager)
                    response = requests.post(ep_url, headers=headers, json={}, timeout=30)
                
                if response.status_code in (429, 500, 502, 503, 504):
                    # Fallback to next endpoint
                    continue
                
                response.raise_for_status()
                return response.json()
            except requests.exceptions.RequestException:
                continue  # Try next endpoint
        
        print("❌ All fetchAvailableModels endpoints failed.", file=sys.stderr)
        return None


    def call_retrieve_user_quota(access_token, project_id):
        """
        [Legacy] Call retrieveUserQuota API — Gemini-only, kept for compatibility.
        Prefer call_fetch_available_models() which returns Claude + all models.
        """
        url = f"{CODE_ASSIST_ENDPOINT}/{CODE_ASSIST_API_VERSION}:retrieveUserQuota"
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "project": project_id
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"❌ Error calling retrieveUserQuota: {e}", file=sys.stderr)
            if hasattr(e, 'response') and e.response is not None:
                print(f"   Response: {e.response.text}", file=sys.stderr)
            return None


    def format_reset_time(reset_time_str):
        """Format reset time as relative duration."""
        if not reset_time_str:
            return ""
        
        try:
            reset_time = datetime.fromisoformat(reset_time_str.replace("Z", "+00:00"))
            now = datetime.now(timezone.utc)
            diff = reset_time - now
            
            if diff.total_seconds() <= 0:
                lang = get_lang()
                return "(已重置)" if lang == "cn" else "(Reset)"
            
            hours = int(diff.total_seconds() // 3600)
            minutes = int((diff.total_seconds() % 3600) // 60)
            
            lang = get_lang()
            if lang == "cn":
                if hours > 0:
                    return f"(重置于 {hours}h {minutes}m 后)"
                return f"(重置于 {minutes}m 后)"
            else:
                if hours > 0:
                    return f"(Resets in {hours}h {minutes}m)"
                return f"(Resets in {minutes}m)"
        except:
            return ""


    def display_quota_info(quota_response):
        """Display quota information in a formatted table.
        
        Handles both fetchAvailableModels format:
          { "models": { "gemini-2.5-pro": { "quotaInfo": { "remainingFraction": 0.8, ... } } } }
        and legacy retrieveUserQuota format:
          { "buckets": [ { "modelId": "gemini-2.5-pro", "remainingFraction": 0.8 } ] }
        """
        lang = get_lang()
        
        # Normalize response to a unified list of {modelId, remainingFraction, resetTime}
        normalized = []
        
        if "models" in quota_response:
            # fetchAvailableModels format
            for model_id, info in quota_response["models"].items():
                quota_info = info.get("quotaInfo", {})
                if quota_info:
                    normalized.append({
                        "modelId": model_id,
                        "remainingFraction": quota_info.get("remainingFraction"),
                        "resetTime": quota_info.get("resetTime", ""),
                    })
        elif "buckets" in quota_response:
            # Legacy retrieveUserQuota format
            for b in quota_response["buckets"]:
                normalized.append({
                    "modelId": b.get("modelId", "unknown"),
                    "remainingFraction": b.get("remainingFraction"),
                    "resetTime": b.get("resetTime", ""),
                })
        
        if not normalized:
            if lang == "cn":
                print("❌ 无可用配额信息")
            else:
                print("❌ No quota information available")
            return []
        
        # Sort: claude first, then gemini, then others; within group sort by name
        def sort_key(item):
            mid = item["modelId"]
            if mid.startswith("claude"): return (0, mid)
            if mid.startswith("gemini"): return (1, mid)
            return (2, mid)
        normalized.sort(key=sort_key)
        
        print("\n" + "=" * 70)
        if lang == "cn":
            print("📊 Antigravity CLI 配额状态")
            print("=" * 70)
            print(f"{'模型':<32} {'剩余配额':<15} {'重置时间'}")
        else:
            print("📊 Antigravity CLI Quota Status")
            print("=" * 70)
            print(f"{'Model':<32} {'Quota Left':<15} {'Reset Time'}")
        print("-" * 70)
        
        for item in normalized:
            model_id = item["modelId"]
            remaining_fraction = item.get("remainingFraction")
            reset_time = item.get("resetTime", "")
            
            if remaining_fraction is not None:
                percentage = remaining_fraction * 100
                if percentage < 10:
                    status = "🔴"
                elif percentage < 30:
                    status = "🟡"
                else:
                    status = "🟢"
                remaining_str = f"{status} {percentage:.1f}%"
            else:
                remaining_str = "N/A"
            
            reset_str = format_reset_time(reset_time)
            print(f"{model_id:<32} {remaining_str:<15} {reset_str}")
        
        print("=" * 70)
        
        # Warn about low quota models
        low_quota_models = [
            item for item in normalized
            if item.get("remainingFraction") is not None and item["remainingFraction"] < 0.3
        ]
        
        if low_quota_models:
            if lang == "cn":
                print("\n⚠️ 以下模型配额较低，建议切换账号：")
            else:
                print("\n⚠️ The following models have low quota, switching is recommended:")
            for item in low_quota_models:
                print(f"   - {item['modelId']}: {item.get('remainingFraction', 0) * 100:.1f}%")
        
        return normalized


    def main():
        lang = get_lang()
        if lang == "cn":
            print("🔍 Antigravity CLI 配额查询工具\n")
            print("1. 加载 OAuth 凭证...")
        else:
            print("🔍 Antigravity CLI Quota Tool\n")
            print("1. Loading OAuth credentials...")
            
        try:
            access_token = load_oauth_token()
            if lang == "cn":
                print("   ✅ 凭证已加载")
            else:
                print("   ✅ Credentials loaded")
        except Exception as e:
            print(f"   ❌ Failed: {e}", file=sys.stderr)
            return None
        
        if lang == "cn":
            print("\n2. 获取项目 ID...")
        else:
            print("\n2. Fetching project ID...")
            
        load_result = call_load_code_assist(access_token)
        
        if not load_result:
            if lang == "cn":
                print("   ❌ 无法获取项目信息", file=sys.stderr)
            else:
                print("   ❌ Failed to get project info", file=sys.stderr)
            return None
        
        project_id = load_result.get("cloudaicompanionProject")
        current_tier = load_result.get("currentTier", {})
        tier_name = current_tier.get("name", "unknown")
        tier_id = current_tier.get("id", "unknown")
        
        if not project_id:
            if lang == "cn":
                print("   ❌ 未找到 companion project", file=sys.stderr)
            else:
                print("   ❌ cloudaicompanionProject not found in load result", file=sys.stderr)
            return None
        
        print(f"   ✅ Project ID: {project_id}")
        print(f"   ✅ Tier: {tier_name} ({tier_id})")
        
        print("\n3. Querying quota status (fetchAvailableModels)...")
            
        quota_result = call_fetch_available_models(access_token, project_id)
        
        if not quota_result:
            if lang == "cn":
                print("   ❌ 无法获取配额信息", file=sys.stderr)
            else:
                print("   ❌ Failed to fetch quota info", file=sys.stderr)
            return None
        
        items = display_quota_info(quota_result)
        return items


    main()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1].lower()
        if cmd == "_hook_pre_check":
            run_quota_pre_check()
            sys.exit(0)
        elif cmd == "_hook_auto_switch":
            run_quota_auto_switch()
            sys.exit(0)
    
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{UI.YELLOW}[Note] Cancelled.{UI.RESET}")
        sys.exit(0)
