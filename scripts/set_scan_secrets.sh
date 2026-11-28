#!/bin/bash
# Copy the private release-scan config from .release-remote into this repo's
# GitHub Actions secrets (RELEASE_PRIVATE_NAMES, RELEASE_IDENTITIES), so CI
# scans with the same list as the local pre-push hook. Run it after changing
# .release-remote. Values go to `gh secret set` on stdin and are never printed;
# only their lengths are. Needs the GitHub CLI (`gh`) with admin access.
set -euo pipefail
root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
config="$root/.release-remote"
if [ ! -f "$config" ]; then
	echo "No $config. Create it first (see CONTRIBUTING.md)." >&2
	exit 1
fi
if git -C "$root" ls-files --error-unmatch .release-remote >/dev/null 2>&1; then
	echo ".release-remote is tracked by git; refusing (it must stay private)." >&2
	exit 1
fi
for v in RELEASE_PRIVATE_NAMES RELEASE_IDENTITIES; do
	value=$(sed -n "s/^$v=\"\(.*\)\"$/\1/p" "$config")
	if [ -z "$value" ]; then
		echo "$v not found in $config (expected $v=\"...\")." >&2
		exit 1
	fi
	printf '%s' "$value" | gh secret set "$v" -R "$(gh repo view --json nameWithOwner -q .nameWithOwner)"
	echo "$v set (${#value} chars)"
done
gh secret list
