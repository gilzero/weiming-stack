// @file: asc.ts
// @desc: authenticate and transfer Apple media
import { createHash, sign } from "node:crypto";
import { readFileSync } from "node:fs";

const ASC_API_ORIGIN = "https://api.appstoreconnect.apple.com";
export type AscLink = { type: string; id: string };
export type AscResource<A = Record<string, unknown>> = AscLink & {
  attributes: A;
  relationships?: Record<string, { data?: AscLink | AscLink[] | null }>;
};
type AscDocument<A> = {
  data: AscResource<A> | AscResource<A>[] | null;
  links?: { next?: string | null };
};
type UploadOperation = {
  url: string;
  method: string;
  requestHeaders: { name: string; value: string }[];
  offset: number;
  length: number;
};
export type LibraryMediaAttributes = {
  fileName: string;
  fileSize: number;
  category: string;
  state: string;
  specId?: string;
  uploadOperations?: UploadOperation[];
};

function createAscJwt(): string {
  const env = process.env;
  const keyId = env.APP_STORE_CONNECT_API_KEY_ID ?? env.APP_STORE_CONNECT_API_KEY;
  const issuerId = env.APP_STORE_CONNECT_API_ISSUER_ID ?? env.APP_STORE_CONNECT_API_ISSUER;
  const privateKeyPath = env.APP_STORE_CONNECT_API_KEY_PATH ?? env.APP_STORE_CONNECT_API_P8_PATH;
  if (!keyId || !issuerId || !privateKeyPath)
    throw new Error("Missing App Store Connect key ID, issuer ID or private key path");
  const encodeSegment = (payload: object) =>
    Buffer.from(JSON.stringify(payload)).toString("base64url");
  const issuedAt = Math.floor(Date.now() / 1000);
  const signingInput =
    encodeSegment({ alg: "ES256", kid: keyId, typ: "JWT" }) +
    "." +
    encodeSegment({ iss: issuerId, iat: issuedAt, exp: issuedAt + 600, aud: "appstoreconnect-v1" });
  const signature = sign("sha256", Buffer.from(signingInput), {
    key: readFileSync(privateKeyPath),
    dsaEncoding: "ieee-p1363",
  });
  return signingInput + "." + signature.toString("base64url");
}

export async function sendAscRequest<A = Record<string, unknown>>(
  method: "GET" | "POST" | "PATCH" | "DELETE",
  resourcePath: string,
  body?: unknown,
): Promise<AscDocument<A>> {
  const endpointUrl = new URL(resourcePath, ASC_API_ORIGIN);
  if (endpointUrl.origin !== ASC_API_ORIGIN || !endpointUrl.pathname.startsWith("/v1/"))
    throw new Error("Invalid ASC resource path");
  const response = await fetch(endpointUrl, {
    method,
    redirect: "error",
    signal: AbortSignal.timeout(45000),
    headers: { Authorization: "Bearer " + createAscJwt(), "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const rawBody = await response.text();
    let reason = "Inspect the current resource before retrying";
    if (rawBody.trim().startsWith("{")) {
      const parsed = JSON.parse(rawBody) as { errors?: { code: string; title: string }[] };
      const firstError = parsed.errors?.[0];
      if (firstError)
        reason =
          firstError.code + " " + firstError.title.replace(/https?:\/\/\S+/g, "[redacted]");
    }
    throw new Error([method, endpointUrl.pathname, response.status, reason].join(" "));
  }
  return response.status === 204 ? { data: null } : ((await response.json()) as AscDocument<A>);
}

export async function fetchResource<A = Record<string, unknown>>(resourcePath: string) {
  const { data } = await sendAscRequest<A>("GET", resourcePath);
  if (!data || Array.isArray(data)) throw new Error("Expected one ASC resource at " + resourcePath);
  return data;
}

export async function fetchAllResources<A = Record<string, unknown>>(resourcePath: string) {
  const collected: AscResource<A>[] = [];
  const visitedPages = new Set<string>();
  let nextUrl: string | null | undefined = resourcePath;
  while (nextUrl) {
    if (visitedPages.has(nextUrl) || visitedPages.size >= 100)
      throw new Error("Unexpected pagination at " + resourcePath);
    visitedPages.add(nextUrl);
    const page: AscDocument<A> = await sendAscRequest<A>("GET", nextUrl);
    if (!Array.isArray(page.data)) throw new Error("Expected a collection at " + resourcePath);
    collected.push(...page.data);
    nextUrl = page.links?.next;
  }
  return collected;
}

export const sha256Hex = (bytes: Uint8Array) => createHash("sha256").update(bytes).digest("hex");

export async function uploadLibraryAsset(
  library: AscLink,
  mediaKind: "Images" | "Videos",
  localFile: { path: string; hash: string; name: string; size: number; category: string },
) {
  const bytes = await Bun.file(localFile.path).bytes();
  if (sha256Hex(bytes) !== localFile.hash)
    throw new Error("File changed after check: " + localFile.name);
  const resourceType = "appAssetLibrary" + mediaKind;
  const endpoint = "/v1/" + resourceType;
  const attributes = {
    fileName: localFile.name,
    fileSize: localFile.size,
    category: localFile.category,
    referenceName: localFile.name.replace(/\.[^.]+$/, ""),
  };
  const { data: reservation } = await sendAscRequest<LibraryMediaAttributes>("POST", endpoint, {
    data: {
      type: resourceType,
      attributes,
      relationships: { assetLibrary: { data: { type: library.type, id: library.id } } },
    },
  });
  if (!reservation || Array.isArray(reservation) || !reservation.attributes.uploadOperations?.length)
    throw new Error("Missing Apple upload operations for " + localFile.name);
  console.error("Reserved", localFile.name, reservation.id);
  let byteOffset = 0;
  const sortedOperations = [...reservation.attributes.uploadOperations].sort(
    (left, right) => left.offset - right.offset,
  );
  for (const operation of sortedOperations) {
    if (
      operation.offset !== byteOffset ||
      !Number.isSafeInteger(operation.length) ||
      operation.length <= 0 ||
      byteOffset + operation.length > bytes.length ||
      new URL(operation.url).protocol !== "https:" ||
      operation.method !== "PUT"
    )
      throw new Error("Unexpected upload operation for " + reservation.id);
    const headers = Object.fromEntries(
      operation.requestHeaders.map((header) => [header.name, header.value]),
    );
    let statusCode: number;
    try {
      const uploadResponse = await fetch(operation.url, {
        method: operation.method,
        headers,
        body: bytes.slice(byteOffset, byteOffset + operation.length),
        redirect: "error",
        signal: AbortSignal.timeout(120000),
      });
      statusCode = uploadResponse.status;
      await uploadResponse.arrayBuffer();
    } catch {
      throw new Error("Upload interrupted. Reconcile reservation " + reservation.id);
    }
    if (statusCode < 200 || statusCode >= 300)
      throw new Error("Upload returned " + statusCode + " for " + reservation.id);
    byteOffset += operation.length;
  }
  if (byteOffset !== bytes.length) throw new Error("Incomplete byte ranges for " + reservation.id);
  await sendAscRequest("PATCH", endpoint + "/" + reservation.id, {
    data: { type: resourceType, id: reservation.id, attributes: { uploaded: true } },
  });
  return reservation.id;
}
