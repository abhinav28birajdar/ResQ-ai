import * as Secure from "expo-secure-store";
import { File, Paths } from "expo-file-system";
import { getRandomBytes } from "expo-crypto";
import { gcm } from "@noble/ciphers/aes.js";
import {
  bytesToHex,
  hexToBytes,
  utf8ToBytes,
  bytesToUtf8,
} from "@noble/ciphers/utils.js";
export type User = { id: number; role: string; name: string; region: string };
export type Session = { token: string; user: User; expires: string };
export type Report = {
  id: number;
  location: string;
  description: string;
  status: string;
  priority: string;
  version: number;
  lat?: number;
  lng?: number;
  needs?: string[];
};
export type Job = {
  id: string;
  path: string;
  payload: Record<string, unknown>;
  photo?: string;
  voice?: string;
  receipt?: number;
  tries: number;
  next: number;
  error?: string;
};
export type Journal = { jobs: Job[]; reports: Report[] };
const secure = "resq-session";
export async function restore(): Promise<Session | null> {
  return JSON.parse((await Secure.getItemAsync(secure)) || "null");
}
export async function saveSession(session: Session | null) {
  if (!session) return Secure.deleteItemAsync(secure);
  await Secure.setItemAsync(secure, JSON.stringify(session), {
    keychainAccessible: Secure.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
  });
}
export async function vault(uid: number) {
  const name = "resq-" + uid;
  const file = new File(Paths.document, name + ".bin"),
    backup = new File(Paths.document, name + ".previous");
  let key = await Secure.getItemAsync(name);
  if (!key) {
    if (file.exists || backup.exists) throw Error("Device key unavailable");
    key = bytesToHex(getRandomBytes(32));
    await Secure.setItemAsync(name, key, {
      keychainAccessible: Secure.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
    });
  }
  const k = hexToBytes(key);
  const pending = () => new File(Paths.document, name + ".pending");
  let recovered = false;
  function read(): Journal {
    for (const f of [file, backup]) {
      if (!f.exists) continue;
      try {
        const bytes = f.bytesSync();
        const snapshot = JSON.parse(
          bytesToUtf8(gcm(k, bytes.slice(0, 12)).decrypt(bytes.slice(12))),
        );
        recovered = f === backup;
        return snapshot;
      } catch {
        continue;
      }
    }
    if (file.exists || backup.exists)
      throw Error("Unable to open encrypted queue");
    return { jobs: [], reports: [] };
  }
  function save(data: Journal) {
    const nonce = getRandomBytes(12);
    const encrypted = gcm(k, nonce).encrypt(utf8ToBytes(JSON.stringify(data)));
    const tmp = pending();
    tmp.create({ overwrite: true });
    const bytes = new Uint8Array(nonce.length + encrypted.length);
    bytes.set(nonce);
    bytes.set(encrypted, nonce.length);
    // The caller can acknowledge persistence only once replacement has finished.
    try {
      tmp.writeSync(bytes);
      if (file.exists && !recovered) file.copySync(backup, { overwrite: true });
      tmp.moveSync(file, { overwrite: true });
      recovered = false;
    } catch (error) {
      if (pending().exists) pending().delete();
      throw error;
    }
  }
  async function clear() {
    for (const f of [file, backup, pending()]) if (f.exists) f.delete();
    await Secure.deleteItemAsync(name);
    await Secure.deleteItemAsync(secure);
  }
  return { read, save, clear };
}
