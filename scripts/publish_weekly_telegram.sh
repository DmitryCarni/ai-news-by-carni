#!/usr/bin/env bash
# Weekly-only sender: no Daily paths, no independent scheduler.
set -euo pipefail
[[ "${WEEK:-}" =~ ^20[0-9]{2}-W[0-9]{2}$ && "${WEEK}" > "2026-W44" ]] || exit 1
[[ "${VERIFIED_SHA:-}" =~ ^[0-9a-f]{40}$ && "${STAGING_BRANCH:-}" == "carni2/weekly-${WEEK}" ]] || exit 1
[[ -n "${BOT_TOKEN:-}" && -n "${RU_CHAT_ID:-}" && -n "${EN_CHAT_ID:-}" ]] || exit 1
git fetch --no-tags origin "${STAGING_BRANCH}:refs/remotes/origin/${STAGING_BRANCH}"
[[ "$(git rev-parse "origin/${STAGING_BRANCH}")" == "${VERIFIED_SHA}" ]] || exit 1
STATE_BRANCH=telegram-state
git fetch --quiet origin "+refs/heads/${STATE_BRANCH}:refs/remotes/origin/${STATE_BRANCH}"
STATE_WORKTREE="${RUNNER_TEMP}/weekly-telegram-state-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
git worktree add --detach "${STATE_WORKTREE}" "origin/${STATE_BRANCH}"
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
for FILE in "_telegram/weekly/${WEEK}.txt" "_telegram/en/weekly/${WEEK}.txt"; do
  [[ -f "$FILE" ]] || exit 1
  CURRENT="$(sha256sum "$FILE" | cut -d' ' -f1)"
  [[ "$CURRENT" == "$(git show "${VERIFIED_SHA}:$FILE" | sha256sum | cut -d' ' -f1)" ]] || { echo "Weekly source mismatch"; exit 1; }
  if [[ "$FILE" == _telegram/en/* ]]; then EDITION=EN; CHAT_ID="$EN_CHAT_ID"; else EDITION=RU; CHAT_ID="$RU_CHAT_ID"; fi
  STATE_FILE="_telegram/.state/${FILE#_telegram/}"
  STATE_FILE="${STATE_FILE%.txt}.json"
  INTENT_FILE="${STATE_FILE%.json}.intent.json"
  if [[ -f "$STATE_WORKTREE/$STATE_FILE" ]]; then
    jq -e --arg source "$FILE" --arg edition "$EDITION" --arg sha "$CURRENT" \
       '.source_file==$source and .edition==$edition and .content_sha256==$sha and (.message_id|type=="number") and .message_id>0 and (.message_id|floor)==.message_id' \
       "$STATE_WORKTREE/$STATE_FILE" >/dev/null || { echo "::error::Conflicting Weekly receipt: $FILE"; exit 1; }
    echo "Exact Weekly receipt already recorded: $FILE"
    continue
  fi
  if [[ -e "$STATE_WORKTREE/$INTENT_FILE" ]]; then
    echo "::error::Weekly send outcome unknown; reconcile manually before any new send: $FILE"
    exit 1
  fi
  mkdir -p "$STATE_WORKTREE/$(dirname "$INTENT_FILE")"
  jq -n --arg source "$FILE" --arg edition "$EDITION" --arg sha "$CURRENT" --arg run "$GITHUB_RUN_ID" \
      '{source_file:$source,edition:$edition,content_sha256:$sha,run_id:$run,status:"reserved"}' \
      > "$STATE_WORKTREE/$INTENT_FILE"
  git -C "$STATE_WORKTREE" add "$INTENT_FILE"
  git -C "$STATE_WORKTREE" commit -m "Reserve Weekly Telegram send for $FILE"
  git -C "${STATE_WORKTREE}" push origin "HEAD:${STATE_BRANCH}"
  # No automatic retry. A timeout, failed receipt write or non-success remains reserved.
  RESPONSE="$(curl --silent --show-error --fail-with-body --max-time 45 -X POST \
      "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
      --data-urlencode "chat_id=$CHAT_ID" --data-urlencode "text@$FILE" \
      --data-urlencode 'parse_mode=HTML' --data-urlencode 'disable_web_page_preview=false')"
  MESSAGE_ID="$(jq -er 'select(.ok==true).result.message_id' <<<"$RESPONSE")"
  [[ "$MESSAGE_ID" =~ ^[1-9][0-9]*$ ]] || exit 1
  jq -n --arg source_file "$FILE" --arg edition "$EDITION" --argjson message_id "$MESSAGE_ID" --arg content_sha256 "$CURRENT" \
      '{source_file:$source_file,edition:$edition,message_id:$message_id,content_sha256:$content_sha256}' \
      > "$STATE_WORKTREE/$STATE_FILE"
  git -C "$STATE_WORKTREE" add "$STATE_FILE"
  git -C "$STATE_WORKTREE" commit -m "Track Telegram content for $FILE"
  git -C "$STATE_WORKTREE" push origin "HEAD:$STATE_BRANCH"
  echo "Weekly receipt saved: $FILE message_id=$MESSAGE_ID"
done
