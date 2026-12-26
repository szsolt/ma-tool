#!/usr/bin/env bash
# Install the ma-tool skill for Claude Code.
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$HOME/.claude/commands"
cp "$repo/skills/ma-tool.md" "$HOME/.claude/commands/ma-tool.md"
echo "Installed the ma-tool skill."
