#!/bin/bash
# @file: typecheck.sh
# @desc: check Swift against Apple SDKs
set -euo pipefail

usage() {
  echo "usage: typecheck.sh [--platform visionos|ios|macos|shared] [--target VERSION] <file.swift> [more.swift ...]" >&2
  echo "shared checks the same files for both iOS and visionOS. Defaults: visionos, 27.3." >&2
  exit 2
}

platform=visionos
version=27.3
while [[ $# -gt 0 && "$1" == --* ]]; do
  [[ $# -ge 2 ]] || usage
  case "$1" in
    --platform) platform=$2 ;;
    --target) version=$2 ;;
    *) usage ;;
  esac
  shift 2
done
[[ $# -gt 0 && "$version" =~ ^[0-9]+(\.[0-9]+)*$ ]] || usage
for file in "$@"; do
  if [[ "$file" != *.swift || "$file" == -* || ! -f "$file" ]]; then
    echo "Expected a Swift source file: $file" >&2
    exit 2
  fi
done

check() {
  local label=$1 sdk=$2 triple=$3
  shift 3
  echo "$label: SDK $(xcrun --sdk "$sdk" --show-sdk-version), deployment target $version"
  # SIL output also catches actor isolation errors that -typecheck misses.
  xcrun --sdk "$sdk" swiftc -sdk "$(xcrun --sdk "$sdk" --show-sdk-path)" -swift-version 6 \
    -parse-as-library -target "$triple" -module-name AppleMRCheck \
    -whole-module-optimization -emit-sil -o /dev/null "$@"
  echo "$label: typecheck passed"
}

case "$platform" in
  visionos) check visionOS xros "arm64-apple-xros$version" "$@" ;;
  ios) check iOS iphoneos "arm64-apple-ios$version" "$@" ;;
  macos) check macOS macosx "arm64-apple-macos$version" "$@" ;;
  shared)
    check visionOS xros "arm64-apple-xros$version" "$@"
    check iOS iphoneos "arm64-apple-ios$version" "$@"
    ;;
  *) usage ;;
esac
