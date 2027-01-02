interface ImportMeta {
  readonly dir: string;
  readonly path: string;
  readonly main: boolean;
}

interface Buffer extends Uint8Array {
  toString(encoding?: "utf8" | "utf-8" | "hex" | "base64" | "base64url"): string;
}

declare const Buffer: {
  from(input: string | ArrayBufferView, encoding?: string): Buffer;
};

declare const process: {
  readonly env: Record<string, string | undefined>;
  exitCode?: number;
};

declare namespace Bun {
  const argv: string[];
  function file(path: string): {
    readonly size: number;
    text(): Promise<string>;
    json(): Promise<unknown>;
    bytes(): Promise<Uint8Array>;
  };
  function sleep(ms: number): Promise<void>;
  function spawnSync(
    cmd: string[],
    options?: {
      cwd?: string;
      env?: Record<string, string | undefined>;
      stdout?: "pipe" | "inherit" | "ignore";
      stderr?: "pipe" | "inherit" | "ignore";
    },
  ): {
    readonly exitCode: number;
    readonly stdout: Buffer;
    readonly stderr: Buffer;
  };
}

declare module "node:crypto" {
  export function createHash(algorithm: string): {
    update(data: string | Uint8Array): { digest(encoding: "hex" | "base64" | "base64url"): string };
  };
  export function randomUUID(): string;
  export function sign(
    algorithm: string | null,
    data: Uint8Array,
    key: { key: string | Uint8Array; dsaEncoding?: "der" | "ieee-p1363" },
  ): Buffer;
}

declare module "node:fs" {
  export function chmodSync(path: string, mode: number): void;
  export function closeSync(fd: number): void;
  export function existsSync(path: string): boolean;
  export function lstatSync(path: string): {
    readonly mode: number;
    isDirectory(): boolean;
    isSymbolicLink(): boolean;
  };
  export function mkdirSync(
    path: string,
    options?: { recursive?: boolean; mode?: number },
  ): string | undefined;
  export function mkdtempSync(prefix: string): string;
  export function openSync(path: string, flags: string, mode?: number): number;
  export function readFileSync(path: string): Buffer;
  export function readFileSync(path: string, encoding: "utf8" | "utf-8"): string;
  export function renameSync(oldPath: string, newPath: string): void;
  export function rmSync(path: string, options?: { recursive?: boolean; force?: boolean }): void;
  export function symlinkSync(target: string, path: string): void;
  export function unlinkSync(path: string): void;
  export function writeFileSync(
    path: string,
    data: string | Uint8Array,
    options?: { mode?: number; flag?: string },
  ): void;
}

declare module "node:path" {
  export function basename(path: string, suffix?: string): string;
  export function dirname(path: string): string;
  export function extname(path: string): string;
  export function join(...paths: string[]): string;
  export function resolve(...paths: string[]): string;
}

declare module "node:os" {
  export function tmpdir(): string;
  export function userInfo(): { readonly uid: number };
}

declare module "node:child_process" {
  export function execFileSync(
    file: string,
    args: readonly string[],
    options: { cwd?: string; env?: Record<string, string | undefined>; encoding: "utf8" | "utf-8" },
  ): string;
}

declare module "bun:test" {
  interface AsymmetricMatchers {
    toBe(expected: unknown): void;
    toEqual(expected: unknown): void;
    toMatchObject(expected: unknown): void;
    toHaveLength(expected: number): void;
    toContain(expected: unknown): void;
    toMatch(expected: RegExp | string): void;
    toBeLessThan(expected: number): void;
    toBeLessThanOrEqual(expected: number): void;
    toBeGreaterThan(expected: number): void;
    toBeGreaterThanOrEqual(expected: number): void;
    toThrow(expected?: RegExp | string): void;
  }
  interface Matchers extends AsymmetricMatchers {
    readonly not: AsymmetricMatchers;
    readonly rejects: AsymmetricMatchers & {
      toThrow(expected?: RegExp | string): Promise<void>;
    };
  }
  export function expect(actual: unknown): Matchers;
  export function test(name: string, fn: () => void | Promise<void>, timeout?: number): void;
  export function beforeEach(fn: () => void | Promise<void>): void;
  export function afterEach(fn: () => void | Promise<void>): void;
  export function afterAll(fn: () => void | Promise<void>): void;
  export const mock: {
    module(specifier: string, factory: () => Record<string, unknown>): void;
  };
}
