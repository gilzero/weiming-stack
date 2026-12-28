// @file: check-channel-gaps.ts
// @desc: compare channel exceptions with approved revision

import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

class ChannelGapError extends Error {
  override name = "ChannelGapError";
}

export function readExceptions(swift: string, file: string): Set<string> {
  // Computed contact backlogs are outside the shrinking exception policy.
  const matches = [
    ...swift.matchAll(
      /^[ \t]*static let missingOfficialChannel:\s*Set<String>\s*=\s*\[([^\]]*)\][ \t]*$/gm,
    ),
  ];
  const body = matches[0]?.[1];
  const match = matches[0];
  // Only accept a complete literal before the next member or closing brace.
  const tail =
    match && match.index !== undefined
      ? swift
          .slice(match.index + match[0].length)
          .replace(/^\s*\/\/[^\n]*$/gm, "")
          .trimStart()
      : "";
  if (
    matches.length !== 1 ||
    body === undefined ||
    (tail &&
      !/^(?:\}|(?:(?:private|fileprivate|internal|public|nonisolated|static)\s+)*(?:let|var|func|init|enum|struct|typealias)\b)/.test(
        tail,
      ))
  ) {
    throw new ChannelGapError(
      file + " needs one literal missingOfficialChannel set",
    );
  }
  const ids = new Set<string>();
  if (!body.trim()) return ids;
  const contents = body.trim().replace(/,$/, "");
  for (const item of contents.split(",")) {
    const id = /^"([a-z0-9-]+)"$/.exec(item.trim())?.[1];
    if (!id || ids.has(id)) {
      throw new ChannelGapError(
        file + " has an invalid or duplicate exception",
      );
    }
    ids.add(id);
  }
  return ids;
}

export function checkExceptions(
  approved: Set<string>,
  proposed: Set<string>,
  file: string,
) {
  const added = [...proposed].filter((id) => !approved.has(id));
  if (added.length) {
    throw new ChannelGapError(
      file + " adds unapproved exceptions: " + added.join(", "),
    );
  }
}

if (import.meta.main) {
  const [ref, ...files] = Bun.argv.slice(2);
  if (!ref || !files.length) {
    throw new ChannelGapError(
      "Pass a reviewed Git revision and repo-relative Swift ledger paths",
    );
  }
  const commit = execFileSync(
    "git",
    ["rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
    { encoding: "utf8" },
  ).trim();
  for (const file of files) {
    const source = execFileSync("git", ["show", commit + ":" + file], {
      encoding: "utf8",
    });
    const approved = readExceptions(source, commit + ":" + file);
    const proposed = readExceptions(readFileSync(file, "utf8"), file);
    checkExceptions(approved, proposed, file);
    console.log(
      file,
      proposed.size,
      "remaining of",
      approved.size,
      "approved at",
      commit.slice(0, 12),
    );
  }
}
