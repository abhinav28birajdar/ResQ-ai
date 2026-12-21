// Test doubles only. This suite never initializes a real notification provider.
import * as notices from "expo-notifications";
import * as provider from "@react-native-firebase/messaging";
import { background, enable, listen, enrolled, withdraw } from "./push";

let mockConsent = null;
jest.mock("expo-secure-store", () => ({
  getItemAsync: async () => mockConsent,
  setItemAsync: async (_, s) => {
    mockConsent = s;
  },
  deleteItemAsync: async () => {
    mockConsent = null;
  },
}));
jest.mock("expo-crypto", () => ({
  CryptoDigestAlgorithm: { SHA256: "sha256" },
  digestStringAsync: async (_, token) =>
    token === "first" ? "digest1" : "digest2",
}));
const session = { token: "first", expires: "2100-01-01T00:00:00Z" };
jest.mock("expo-notifications", () => ({
  getPermissionsAsync: jest.fn(),
  dismissAllNotificationsAsync: jest.fn(),
  AndroidImportance: { DEFAULT: 3 },
  setNotificationChannelAsync: jest.fn(),
  requestPermissionsAsync: jest.fn(),
  setNotificationHandler: jest.fn(),
  scheduleNotificationAsync: jest.fn(),
  addNotificationResponseReceivedListener: jest.fn(),
  clearLastNotificationResponse: jest.fn(),
  getLastNotificationResponse: jest.fn(),
}));
jest.mock("@react-native-firebase/messaging", () => ({
  getMessaging: jest.fn(() => ({})),
  deleteToken: jest.fn(),
  getToken: jest.fn(async () => "exercise registration"),
  onTokenRefresh: jest.fn(),
  onMessage: jest.fn(),
  setBackgroundMessageHandler: jest.fn(),
}));
const ref = "a".repeat(64);
beforeEach(() => {
  mockConsent = null;
  jest.clearAllMocks();
});

test("T23 denied permission never obtains or registers a token", async () => {
  notices.requestPermissionsAsync.mockResolvedValue({ granted: false });
  const register = jest.fn();
  await expect(enable(register, session)).rejects.toThrow("Permission denied");
  expect(provider.getToken).not.toHaveBeenCalled();
  expect(register).not.toHaveBeenCalled();
});

test("T23 routine foreground and background previews are private and category restricted", async () => {
  notices.requestPermissionsAsync.mockResolvedValue({ granted: true });
  const register = jest.fn(),
    unregister = jest.fn();
  provider.onTokenRefresh.mockReturnValue(unregister);
  provider.onMessage.mockReturnValue(unregister);
  background();
  const stop = await enable(register, session);
  expect(register).toHaveBeenCalledWith("exercise registration");
  await provider.onTokenRefresh.mock.calls[0][1]("refreshed");
  expect(register).toHaveBeenLastCalledWith("refreshed");
  for (const listener of [
    provider.onMessage.mock.calls[0][1],
    provider.setBackgroundMessageHandler.mock.calls[0][1],
  ]) {
    notices.scheduleNotificationAsync.mockClear();
    for (const kind of [
      "sos",
      "dispatch",
      "evacuation",
      "flood",
      "unknown",
      "emergency",
      "warning",
    ]) {
      await listener({ data: { ref, kind } });
    }
    await listener({ data: { ref: "invalid", kind: "tank_check" } });
    expect(notices.scheduleNotificationAsync).not.toHaveBeenCalled();
    await listener({
      data: {
        ref,
        kind: "tank_check",
        body: "private content",
        path: "external",
      },
    });
    expect(notices.scheduleNotificationAsync).toHaveBeenCalledTimes(1);
    expect(notices.scheduleNotificationAsync.mock.calls[0][0].content).toEqual({
      title: "ResQ AI",
      body: "A routine update is available.",
      data: { ref, kind: "tank_check" },
    });
  }
  stop();
  expect(unregister).toHaveBeenCalledTimes(2);
});

test("T23 withdrawal prevents late rotation, previews and silent registration for a new session", async () => {
  notices.requestPermissionsAsync.mockResolvedValue({ granted: true });
  notices.getPermissionsAsync.mockResolvedValue({ granted: true });
  provider.onMessage.mockReturnValue(jest.fn());
  provider.onTokenRefresh.mockReturnValue(jest.fn());
  const register = jest.fn(),
    unlink = jest.fn();
  background();
  let stop = await enable(register, session);
  expect(await enrolled(session)).toBe(true);
  expect(mockConsent).not.toContain("first");
  expect(await enrolled({ ...session, token: "second" })).toBe(false);
  stop();
  stop = await enable(register, session, true);
  expect(notices.requestPermissionsAsync).toHaveBeenCalledTimes(1);
  expect(register).toHaveBeenCalledTimes(2);
  stop();
  await withdraw(unlink);
  expect(await enrolled(session)).toBe(false);
  expect(unlink).toHaveBeenCalledTimes(1);
  expect(provider.deleteToken).toHaveBeenCalledTimes(1);
  await provider.onTokenRefresh.mock.calls[1][1]("late");
  await provider.setBackgroundMessageHandler.mock.calls[0][1]({
    data: { ref, kind: "tank_check" },
  });
  expect(notices.scheduleNotificationAsync).not.toHaveBeenCalled();
  await expect(enable(register, session, true)).rejects.toThrow(
    "No saved permission",
  );
  expect(register).toHaveBeenCalledTimes(2);
});

test("T23 late server registration cannot re-enable previews after withdrawal", async () => {
  notices.requestPermissionsAsync.mockResolvedValue({ granted: true });
  let release;
  const gate = new Promise((r) => {
    release = r;
  });
  const calls = [];
  let started;
  const start = new Promise((r) => {
    started = r;
  });
  const result = enable(async () => {
    calls.push("register");
    started();
    await gate;
  }, session);
  await start;
  const removed = withdraw(async () => {
    calls.push("unlink");
  });
  release();
  await expect(result).rejects.toThrow("Session ended");
  await removed;
  expect(calls).toEqual(["register", "unlink"]);
  expect(await enrolled(session)).toBe(false);
});

test("T23 opt-out retries token deletion after registration and removal failures", async () => {
  notices.requestPermissionsAsync.mockResolvedValue({ granted: true });
  const unlink = jest.fn();
  await expect(
    enable(async () => {
      throw Error("registration failed");
    }, session),
  ).rejects.toThrow("registration failed");
  expect(await enrolled(session)).toBe(false);
  provider.deleteToken.mockRejectedValueOnce(Error("offline"));
  await expect(withdraw(unlink)).rejects.toThrow("retry removal");
  expect(unlink).toHaveBeenCalledTimes(1);
  await withdraw(unlink);
  expect(provider.deleteToken).toHaveBeenCalledTimes(2);
  expect(unlink).toHaveBeenCalledTimes(2);
  expect(await enrolled(session)).toBe(false);
});

test("T23 taps pass only one routine reference to the authenticated resolver", () => {
  const open = jest.fn(),
    remove = jest.fn();
  const response = (data) => ({
    notification: { request: { content: { data } } },
  });
  notices.getLastNotificationResponse.mockReturnValue(
    response({ ref, kind: "tank_check" }),
  );
  notices.addNotificationResponseReceivedListener.mockReturnValue({ remove });
  const stop = listen(open);
  const respond =
    notices.addNotificationResponseReceivedListener.mock.calls[0][0];
  respond(response({ ref, kind: "tank_check" }));
  respond(response({ ref: "b".repeat(64), kind: "emergency" }));
  respond(response({ ref: "https://example.org", kind: "account_update" }));
  expect(open).toHaveBeenCalledTimes(1);
  expect(open).toHaveBeenCalledWith(ref);
  stop();
  expect(remove).toHaveBeenCalledTimes(1);
});
