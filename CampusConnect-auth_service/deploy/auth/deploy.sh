#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${AUTH_NAMESPACE:?namespace required}" "${AUTH_IMAGE:?image digest required}"
[[ "$AUTH_IMAGE" =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[a-f0-9]{64}$ ]] || { echo 'Expected immutable GHCR digest'; exit 2; }
K=(kubectl -n "$AUTH_NAMESPACE")
kubectl get namespace "$AUTH_NAMESPACE" >/dev/null
"${K[@]}" get secret auth-runtime >/dev/null
"${K[@]}" get secret auth-registry >/dev/null
old=no; "${K[@]}" get deployment auth-service >/dev/null 2>&1 && old=yes
job="auth-migrate-$(date +%s)-$$"
sed -e "s|__AUTH_IMAGE__|$AUTH_IMAGE|g" -e "s|__JOB_NAME__|$job|g" migration.yaml | "${K[@]}" apply -f -
"${K[@]}" wait --for=condition=complete "job/$job" --timeout=190s
sed "s|__AUTH_IMAGE__|$AUTH_IMAGE|g" deployment.yaml | "${K[@]}" apply -f -
if ! "${K[@]}" rollout status deployment/auth-service --timeout=120s; then
  if [[ "$old" == yes ]]; then
    "${K[@]}" rollout undo deployment/auth-service
    "${K[@]}" rollout status deployment/auth-service --timeout=60s || true
  else
    echo 'Initial rollout failed; no previous revision to restore' >&2
  fi
  exit 1
fi
