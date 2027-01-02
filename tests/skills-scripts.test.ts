import { execFileSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  lstatSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir, userInfo } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, expect, test } from "bun:test";
import {
  checkExceptions,
  readExceptions,
} from "../skills/weiming-specialty-coffee-atlas/scripts/check-channel-gaps.ts";

const root = dirname(import.meta.dir);
let scratch = "";

beforeEach(() => {
  scratch = mkdtempSync(join(tmpdir(), "skill-scripts-"));
});

afterEach(() => {
  if (scratch) rmSync(scratch, { recursive: true, force: true });
});

test("check-channel-gaps parses literal sets, rejects additions, and runs against git revisions", () => {
  const valid = `
enum CatalogAudit {
  static let missingOfficialChannel: Set<String> = ["barista-hk", "roast-tp",]
  static let nextField = 1
}
`;
  const parsed = readExceptions(valid, "Catalog.swift");
  expect([...parsed]).toEqual(["barista-hk", "roast-tp"]);

  checkExceptions(parsed, new Set(["barista-hk"]), "Catalog.swift");
  expect(() =>
    checkExceptions(parsed, new Set(["barista-hk", "new-unverified"]), "Catalog.swift"),
  ).toThrow("adds unapproved exceptions: new-unverified");
  expect(() =>
    readExceptions(
      'enum A {\n  static let missingOfficialChannel: Set<String> = ["dup", "dup"]\n}\n',
      "Catalog.swift",
    ),
  ).toThrow("invalid or duplicate");
  expect(() =>
    readExceptions(
      'enum A {\n  static let missingOfficialChannel: Set<String> = ["bad"]\n  .union(other)\n}\n',
      "Catalog.swift",
    ),
  ).toThrow("one literal missingOfficialChannel set");

  const repo = join(scratch, "coffee-repo");
  mkdirSync(repo, { recursive: true });
  const git = (...args: string[]) =>
    execFileSync(
      "git",
      [
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        ...args,
      ],
      { cwd: repo, encoding: "utf8" },
    );
  git("init", "-qb", "main");
  writeFileSync(join(repo, "Ledger.swift"), valid);
  git("add", "Ledger.swift");
  git("commit", "-qm", "approved");

  writeFileSync(
    join(repo, "Ledger.swift"),
    'enum CatalogAudit {\n  static let missingOfficialChannel: Set<String> = ["barista-hk"]\n}\n',
  );
  const script = join(root, "skills/weiming-specialty-coffee-atlas/scripts/check-channel-gaps.ts");
  const ok = Bun.spawnSync(["bun", script, "HEAD", "Ledger.swift"], {
    cwd: repo,
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(ok.exitCode).toBe(0);
  expect(ok.stdout.toString()).toContain("1 remaining of 2 approved");

  writeFileSync(
    join(repo, "Ledger.swift"),
    'enum CatalogAudit {\n  static let missingOfficialChannel: Set<String> = ["barista-hk", "extra-shop"]\n}\n',
  );
  const bad = Bun.spawnSync(["bun", script, "HEAD", "Ledger.swift"], {
    cwd: repo,
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(bad.exitCode).not.toBe(0);
  expect(bad.stderr.toString()).toContain("extra-shop");
});

test("wx-doc isolates per-user cache, resolves aliases offline, and blocks external URLs", () => {
  const script = join(root, "skills/weiming-wechat-minigame/scripts/wx-doc.sh");
  const uid = userInfo().uid;
  const cacheDir = join(scratch, `wx-doc-${uid}`);
  mkdirSync(cacheDir, { mode: 0o700 });
  const today = new Date();
  const stamp = [
    today.getFullYear(),
    String(today.getMonth() + 1).padStart(2, "0"),
    String(today.getDate()).padStart(2, "0"),
  ].join("");
  writeFileSync(
    join(cacheDir, `index-v2-${stamp}.txt`),
    "api/ui/menu/wx.getMenuButtonBoundingClientRect\t胶囊按钮位置\n",
  );
  const env = { ...process.env, TMPDIR: scratch };

  const found = Bun.spawnSync(["sh", script, "find", "胶囊"], {
    env,
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(found.exitCode).toBe(0);
  expect(found.stdout.toString()).toContain("wx.getMenuButtonBoundingClientRect");
  expect(lstatSync(cacheDir).mode & 0o777).toBe(0o700);

  const blocked = Bun.spawnSync(["sh", script, "read", "https://example.com/evil.html"], {
    env,
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(blocked.exitCode).toBe(1);
  expect(blocked.stderr.toString()).toContain("only official WeChat documentation URLs");

  const unsafeTmp = join(scratch, "unsafe-tmp");
  mkdirSync(unsafeTmp);
  const targetDir = join(scratch, "target");
  mkdirSync(targetDir);
  symlinkSync(targetDir, join(unsafeTmp, `wx-doc-${uid}`));
  const unsafe = Bun.spawnSync(["sh", script, "find", "胶囊"], {
    env: { ...process.env, TMPDIR: unsafeTmp },
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(unsafe.exitCode).toBe(1);
  expect(unsafe.stderr.toString()).toContain("unsafe cache directory");
});

test("capture_variants rejects booted and restores unknown simulator traits cleanly", () => {
  const script = join(root, "skills/weiming-apple-liquid-glass/scripts/capture_variants.sh");
  const rejected = Bun.spawnSync(["bash", script, "booted", scratch, "shot"], {
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(rejected.exitCode).toBe(2);
  expect(rejected.stderr.toString()).toContain("ambiguous");

  const bin = join(scratch, "bin");
  const log = join(scratch, "simctl.log");
  const out = join(scratch, "shots");
  mkdirSync(bin);
  const xcrunStub = join(bin, "xcrun");
  writeFileSync(
    xcrunStub,
    `#!/usr/bin/env bash
set -euo pipefail
echo "$*" >> "${log}"
if [[ $1 == simctl && $2 == ui && $# -eq 4 ]]; then
  echo "unknown"
  exit 0
fi
if [[ $1 == simctl && $2 == ui && $# -eq 5 ]]; then
  if [[ $5 == unknown || $5 == unsupported ]]; then
    echo "Unsupported value $5" >&2
    exit 1
  fi
  exit 0
fi
if [[ $1 == simctl && $2 == io && $4 == screenshot ]]; then
  printf 'PNG' > "$5"
  exit 0
fi
exit 1
`,
  );
  chmodSync(xcrunStub, 0o755);

  const run = Bun.spawnSync(["bash", script, "SIM-1234", out, "notes-after"], {
    env: { ...process.env, PATH: `${bin}:${process.env.PATH ?? ""}`, SETTLE_SECONDS: "0" },
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(run.exitCode).toBe(0);
  for (const variant of ["light", "dark", "contrast", "largest-text"]) {
    expect(existsSync(join(out, `notes-after-${variant}.png`))).toBe(true);
  }
  const tail = readFileSync(log, "utf8").trim().split("\n").slice(-3);
  expect(tail).toEqual([
    "simctl ui SIM-1234 appearance light",
    "simctl ui SIM-1234 content_size large",
    "simctl ui SIM-1234 increase_contrast disabled",
  ]);
});

test("liquid-glass audit_scan flags compatibility keys and legacy bar workarounds", () => {
  const app = join(scratch, "SampleApp");
  mkdirSync(app);
  writeFileSync(
    join(app, "Info.plist"),
    "<plist><dict><key>UIDesignRequiresCompatibility</key><true/></dict></plist>\n",
  );
  writeFileSync(
    join(app, "Screen.swift"),
    "struct Screen {\n  func body() { scrollEdgeEffectStyle(.soft, for: .top) }\n}\n",
  );
  const scanner = join(root, "skills/weiming-apple-liquid-glass/scripts/audit_scan.py");
  const scan = Bun.spawnSync(["uv", "run", "--no-project", "--python", "3.12", scanner, app], {
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(scan.exitCode).toBe(0);
  const output = scan.stdout.toString();
  expect(output).toContain("UIDesignRequiresCompatibility");
  expect(output).toContain("Screen.swift");
});
