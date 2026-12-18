#!/bin/sh

# Exit on any error
set -e

# Configuration
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SCRIPT_NAME="dns_updater.py"
PYTHON_BIN="$(command -v python3)"

chmod 600 "$SCRIPT_DIR/config.json"

# Run once to verify configuration
"$PYTHON_BIN" "$SCRIPT_DIR/$SCRIPT_NAME"

# Set up the cron job
CRON_JOB="*/5 * * * * \"$PYTHON_BIN\" \"$SCRIPT_DIR/$SCRIPT_NAME\" >/dev/null 2>&1"
(crontab -l 2>/dev/null | grep -v "$SCRIPT_NAME" || true; echo "$CRON_JOB") | crontab -

echo "Setup completed successfully."
echo "To edit the cron job, run 'crontab -e'"
