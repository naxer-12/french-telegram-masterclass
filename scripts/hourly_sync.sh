#!/usr/bin/env bash
# Dual-engine synchronization runner
# Pulls latest cloud state, runs dispatch with idempotency guard, and pushes progress back.

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$BASE_DIR" || exit 1

# Pull any cloud updates first
git pull --quiet origin main >/dev/null 2>&1

# Run the masterclass dispatcher (logs to masterclass.log)
python3 scripts/daily_french_masterclass.py >> masterclass.log 2>&1

# If local state changed, commit and push back to GitHub
if ! git diff --quiet french_curriculum_tracker.json assimil_audio_catalog.json assimil_lessons_db.json assimil_advance_audio_catalog.json assimil_advance_lessons_db.json phrasal_cards_db.json; then
    git add french_curriculum_tracker.json assimil_audio_catalog.json assimil_lessons_db.json assimil_advance_audio_catalog.json assimil_advance_lessons_db.json phrasal_cards_db.json
    git commit -m "chore: sync curriculum progress from runner" >/dev/null 2>&1
    git push --quiet origin main >/dev/null 2>&1
fi
