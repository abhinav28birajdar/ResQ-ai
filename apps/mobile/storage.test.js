// Use the real journal and authenticated encryption with only OS storage simulated.
import * as Secure from "expo-secure-store";
import { files } from "expo-file-system";
import { restore, saveSession, vault } from "./storage";

jest.mock("expo-crypto", () => {
  const crypto = require("node:crypto");
  return {
    getRandomBytes: (size) => new Uint8Array(crypto.randomBytes(size)),
    CryptoDigestAlgorithm: { SHA256: "sha256" },
    digestStringAsync: async (algorithm, text) =>
      crypto.createHash(algorithm).update(text).digest("hex"),
  };
});
jest.mock("expo-secure-store", () => {
  const items = new Map();
  return {
    items,
    getItemAsync: async (key) => items.get(key),
    setItemAsync: async (key, value) => items.set(key, value),
    deleteItemAsync: async (key) => items.delete(key),
  };
});
jest.mock("expo-file-system", () => {
  const files = new Map();
  return {
    files,
    Paths: { document: "documents" },
    File: class {
      constructor(dir, name) {
        this.name = name;
      }
      get exists() {
        return files.has(this.name);
      }
      create() {
        files.set(this.name, new Uint8Array());
      }
      writeSync(data) {
        files.set(this.name, data.slice());
      }
      bytesSync() {
        return files.get(this.name).slice();
      }
      copySync(dest) {
        dest.writeSync(this.bytesSync());
      }
      moveSync(dest) {
        this.copySync(dest);
        this.delete();
      }
      delete() {
        files.delete(this.name);
      }
    },
  };
});

const first = "https://first.example.org/api/v1";
const second = "https://second.example.org/api/v1";
const account = {
  user: { id: 5 },
  token: "test",
  expires: "2030-01-01T00:00:00Z",
};
const journal = {
  jobs: [
    {
      id: "persistent-id",
      path: "/reports",
      payload: { description: "Private drill content" },
    },
  ],
  reports: [{ id: 7 }],
};
beforeEach(() => {
  files.clear();
  Secure.items.clear();
});

test("T04 server origin, profile and account isolate credentials and offline data", async () => {
  await saveSession(first, false, account);
  const local = await vault(first, false, 5);
  local.save(journal);
  const [encrypted] = files.values();
  expect(Buffer.from(encrypted).includes("Private drill content")).toBe(false);
  expect(await restore(first, false)).toEqual(account);
  for (const [api, cloud] of [
    [second, false],
    [first, true],
  ]) {
    expect(await restore(api, cloud)).toBeNull();
    expect((await vault(api, cloud, 5)).read().jobs).toEqual([]);
  }
  expect((await vault(first, false, 9)).read().reports).toEqual([]);
  expect((await vault(first, false, 5)).read()).toEqual(journal);
});
test("T11 session lock preserves pending work only and local sign out clears files", async () => {
  const local = await vault(first, false, 5);
  local.save(journal);
  local.save(journal);
  local.lock();
  expect(files.size).toBe(1);
  expect((await vault(first, false, 5)).read()).toEqual({
    jobs: journal.jobs,
    reports: [],
  });
  await local.clear();
  expect(files.size).toBe(0);
  expect(Secure.items.size).toBe(0);
});
test("T04 legacy records without a server binding stay sealed and are never replayed", async () => {
  Secure.items.set("resq-session", JSON.stringify(account));
  Secure.items.set("resq-5", "legacy key");
  const legacy = new Uint8Array([7, 8, 9]);
  files.set("resq-5.bin", legacy);
  expect(await restore(first, false)).toBeNull();
  const local = await vault(first, false, 5);
  expect(local.read()).toEqual({ jobs: [], reports: [] });
  await local.clear();
  expect(files.get("resq-5.bin")).toBe(legacy);
  expect(Secure.items.get("resq-5")).toBe("legacy key");
});
