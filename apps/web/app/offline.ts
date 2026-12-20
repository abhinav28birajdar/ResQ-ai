import { openDB } from "idb";
import { api, describe, Failure, type Scope } from "./core";
const connect = () =>
  openDB("resq-queue", 1, {
    upgrade(db) {
      db.createObjectStore("keys");
      db.createObjectStore("entries");
    },
  });
let dbPromise: ReturnType<typeof connect> | undefined;
async function open() {
  dbPromise ??= connect();
  try {
    return await dbPromise;
  } catch (e) {
    dbPromise = undefined;
    throw e;
  }
}
const prefix = (s: Scope) =>
  (s.uid ? s.uid + "/" : "") + s.region + "/" + s.user + "/";
async function vault(s: Scope) {
  const db = await open(),
    name = prefix(s);
  let key: CryptoKey = await db.get("keys", name);
  if (!key) {
    const candidate = await crypto.subtle.generateKey(
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt", "decrypt"],
    );
    const tx = db.transaction("keys", "readwrite");
    key = (await tx.store.get(name)) || candidate;
    await tx.store.put(key, name);
    await tx.done;
  }
  return { key, db, name };
}
export async function seal(s: Scope, id: string, value: unknown) {
  const { db, key, name } = await vault(s),
    iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt(
    {
      name: "AES-GCM",
      iv,
      additionalData: new TextEncoder().encode(name + id),
    },
    key,
    new TextEncoder().encode(JSON.stringify(value)),
  );
  await db.put("entries", { iv, data }, name + id);
}
export async function unseal<T>(s: Scope, id: string): Promise<T | undefined> {
  const { db, key, name } = await vault(s),
    v = await db.get("entries", name + id);
  if (!v) return;
  const raw = await crypto.subtle.decrypt(
    {
      name: "AES-GCM",
      iv: v.iv,
      additionalData: new TextEncoder().encode(name + id),
    },
    key,
    v.data,
  );
  return JSON.parse(new TextDecoder().decode(raw));
}
export async function clearDevice(s: Scope) {
  const db = await open(),
    name = prefix(s);
  const tx = db.transaction(["entries", "keys"], "readwrite");
  await tx
    .objectStore("entries")
    .delete(IDBKeyRange.bound(name, name + "\uffff"));
  await tx.objectStore("keys").delete(name);
  await tx.done;
  changed();
}
export type Pending = {
  id: string;
  path: string;
  created: number;
  body?: Record<string, unknown>;
  files: string[];
  report?: number;
  attempts: number;
  retryAt: number;
  error?: string;
  blocked?: boolean;
};
function changed() {
  window.dispatchEvent(new Event("resq-sync"));
}
export async function discard(s: Scope, id: string) {
  await (await open()).delete("entries", prefix(s) + id);
  changed();
}
export async function pending(s: Scope) {
  const db = await open(),
    name = prefix(s) + "job-";
  const ids = await db.getAllKeys(
    "entries",
    IDBKeyRange.bound(name, name + "\uffff"),
  );
  return (
    await Promise.all(
      ids.map((id) => unseal<Pending>(s, String(id).slice(prefix(s).length))),
    )
  )
    .filter((p): p is Pending => !!p)
    .sort((a, b) => a.created - b.created);
}
export async function fileURL(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = r.onabort = () => reject(new Error("Attachment unavailable"));
    r.readAsDataURL(file);
  });
}
async function deliver(s: Scope, p: Pending, durable: boolean) {
  let record: { id: number } | undefined;
  const persist = async () => {
    if (durable) await seal(s, p.id, p);
  };
  try {
    if (p.body) {
      const report = await api<{ id: number }>(p.path, s, p.body, "POST", p.id);
      record = report;
      p.report = report.id;
      delete p.body;
      if (p.files.length) await persist();
    }
    while (p.files.length) {
      const str = p.files[0],
        data = new FormData(),
        bytes = Uint8Array.from(atob(str.split(",")[1]), (c) =>
          c.charCodeAt(0),
        );
      data.set(
        "file",
        new Blob([bytes], { type: str.slice(5, str.indexOf(";")) }),
        "evidence",
      );
      await api(
        "/reports/" + p.report + "/media",
        s,
        data,
        "POST",
        p.id + "-" + p.files.length,
      );
      p.files.shift();
      if (p.files.length) await persist();
    }
    if (durable) await discard(s, p.id);
    return { received: true, report: p.report, record };
  } catch (e) {
    p.attempts++;
    p.error = describe(e);
    p.blocked = e instanceof Failure && e.status < 500 && e.status !== 429;
    p.retryAt =
      Date.now() + Math.min(300000, 2000 * 2 ** Math.min(p.attempts, 8));
    await persist();
    if (!durable && !p.report) throw e;
    return {
      received: !!p.report,
      report: p.report,
      record,
      error: p.error,
      blocked: p.blocked,
      lost: !durable,
    };
  } finally {
    changed();
  }
}
export async function enqueue(
  s: Scope,
  path: string,
  body: Record<string, unknown> | undefined,
  files: Blob[] = [],
  report?: number,
  nonce = crypto.randomUUID(),
) {
  const reads = await Promise.allSettled(files.map(fileURL));
  const accepted = reads.flatMap((r) =>
    r.status === "fulfilled" ? [r.value] : [],
  );
  let skipped = files.length - accepted.length;
  const p: Pending = {
    id: "job-" + nonce,
    path,
    body,
    report,
    created: Date.now(),
    files: accepted,
    attempts: 0,
    retryAt: Date.now() + 45000,
  };
  let durable = true;
  try {
    await seal(s, p.id, p);
  } catch {
    durable = false;
    if (!navigator.onLine && p.body && p.files.length) {
      // A storage quota can accommodate the text even if the media will not fit.
      skipped += p.files.length;
      p.files = [];
      await seal(s, p.id, p);
      durable = true;
    }
  }
  if (!navigator.onLine) {
    if (!durable)
      throw Error("Device storage is unavailable. Connect to send.");
    p.retryAt = 0;
    await seal(s, p.id, p);
    changed();
    return {
      received: false,
      skipped,
      report: undefined,
      blocked: false,
      error: undefined,
      record: undefined,
    };
  }
  return { ...(await deliver(s, p, durable)), skipped };
}
export async function retryPending(s: Scope, id?: string) {
  if (!navigator.onLine) return false;
  const run = async () => {
    let updated = false;
    for (const p of await pending(s)) {
      if (id ? p.id !== id : p.blocked || p.retryAt > Date.now()) continue;
      await deliver(s, p, true);
      updated = true;
    }
    return updated;
  };
  return navigator.locks ? navigator.locks.request("resq-queue", run) : run();
}
