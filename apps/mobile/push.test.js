// Test doubles only. This suite never initializes a real notification provider.
import * as notices from "expo-notifications";
import * as provider from "@react-native-firebase/messaging";
import { background, enable, listen } from "./push";

jest.mock("expo-notifications", () => ({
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
  getToken: jest.fn(async () => "exercise registration"),
  onTokenRefresh: jest.fn(),
  onMessage: jest.fn(),
  setBackgroundMessageHandler: jest.fn(),
}));
const ref = "a".repeat(64);
beforeEach(() => jest.clearAllMocks());

test("T23 denied permission never obtains or registers a token", async () => {
  notices.requestPermissionsAsync.mockResolvedValue({ granted: false });
  const register = jest.fn();
  await expect(enable(register)).rejects.toThrow("Permission denied");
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
  const stop = await enable(register);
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
