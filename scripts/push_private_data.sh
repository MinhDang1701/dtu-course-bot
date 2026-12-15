#!/usr/bin/env bash
# Supply authentication only to this Git invocation; never store it in .git/config.
set -euo pipefail
args=()
if [[ $# -eq 1 && $1 == --dry-run ]]; then
    args+=(--dry-run)
elif [[ $# -ne 0 ]]; then
    echo 'Expected no arguments or --dry-run.' >&2
    exit 2
fi
: "${GH_TOKEN:?Missing private data token}"
auth=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 | tr -d '\n')
echo "::add-mask::$auth"
unset GH_TOKEN
GIT_CONFIG_COUNT=1 \
GIT_CONFIG_KEY_0=http.https://github.com/.extraheader \
GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $auth" \
git push "${args[@]}" origin HEAD:refs/heads/main
