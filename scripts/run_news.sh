#!/bin/bash
# Headline collector (launchd com.agentictrading.news, every 30 minutes while the Mac is awake).
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
export BARSTORE_DATA_DIR="$(pwd)/data"
exec .venv/bin/python scripts/collect_news.py >> scripts/news.log 2>&1
