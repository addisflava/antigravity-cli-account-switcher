---
name: change
description: Switch active account, manage accounts, or view account quotas in Antigravity CLI. Triggered by `/change` or when switching accounts is requested.
version: 1.0.0
---

# Account Switcher Skill (/change)

This skill allows the agent to quickly switch between authenticated Google accounts, manage the account pool, and check real-time API quotas using the `achange` command.

## Usage Guidelines

When the user types `/change` or requests to switch accounts, follow these instructions to invoke the terminal command:

1. **List Accounts**:
   Run `achange` without arguments to see the list of accounts.
   
2. **Switch Account**:
   Run `achange <index|email>` to switch to a specific account.
   * Example: `achange 2` or `achange user@gmail.com`.
   
3. **Switch to Next Account**:
   Run `achange next` to switch to the next account in rotation.
   
4. **Interactive Menu**:
   Run `achange menu` to open the interactive TUI switcher.
   
5. **Manage Account Pool**:
   Run `achange pool` to view, add, or remove accounts.
   * Add account: `achange pool login`
   * Remove account: `achange pool remove <index>`
   * Import credentials: `achange pool import <path>`
   
6. **Quota Check**:
   Run `achange _hook_pre_check` or run `achange` to check active credentials.

## Execution Example

If the user wants to switch accounts:
- Propose the shell command: `achange next` or `achange 2`.
- Inform the user that the account has been switched.
