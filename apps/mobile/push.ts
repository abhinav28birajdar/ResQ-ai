import { Platform } from "react-native";
import {
  getMessaging,
  onMessage,
  onTokenRefresh,
  getToken,
  deleteToken,
  setBackgroundMessageHandler,
} from "@react-native-firebase/messaging";
import * as Notices from "expo-notifications";
import * as Secure from "expo-secure-store";
import { CryptoDigestAlgorithm, digestStringAsync } from "expo-crypto";

type Owner = { token: string; expires: string };
const consentStorageSlot = "resq-routine-v1";
let generation = 0;
let tokenRequested = false;
let pending: Promise<unknown> = Promise.resolve();
async function ownerId(session: Owner) {
  return digestStringAsync(CryptoDigestAlgorithm.SHA256, session.token);
}
async function consent() {
  try {
    const record = JSON.parse(
      (await Secure.getItemAsync(consentStorageSlot)) || "null",
    );
    return record && Date.parse(record.expires) > Date.now()
      ? record.owner
      : null;
  } catch {
    return null;
  }
}
export async function enrolled(session: Owner) {
  return (await consent()) === (await ownerId(session));
}
export async function withdraw(unlink?: () => Promise<unknown>) {
  generation++;
  const stored = await Secure.getItemAsync(consentStorageSlot);
  await Secure.deleteItemAsync(consentStorageSlot);
  const remove = async () => {
    // A failed registration can leave an SDK token without saved consent.
    // An explicit opt-out also retries failed deletion after an app restart.
    async function revokeToken() {
      if (!stored && !tokenRequested && !unlink) return;
      await deleteToken(getMessaging());
      tokenRequested = false;
    }
    const results = await Promise.allSettled([
      revokeToken(),
      ...(unlink ? [unlink()] : []),
      Notices.clearLastNotificationResponse(),
      Notices.dismissAllNotificationsAsync(),
    ]);
    if (results.some((r) => r.status === "rejected"))
      throw Error("Local alerts off. Check the connection and retry removal.");
  };
  pending = pending.then(remove, remove);
  await pending;
}
export function listen(open: (ref: string) => Promise<void>) {
  let last = "";
  function respond(response: Notices.NotificationResponse | null) {
    const message = response?.notification.request.content.data;
    if (
      !message ||
      typeof message.ref !== "string" ||
      !/^[a-f0-9]{64}$/.test(message.ref) ||
      message.ref === last ||
      !allow.includes(String(message.kind))
    )
      return;
    last = message.ref;
    void open(last);
    Notices.clearLastNotificationResponse();
  }
  const subscription = Notices.addNotificationResponseReceivedListener(respond);
  respond(Notices.getLastNotificationResponse());
  return () => subscription.remove();
}

const allow = [
  "tank_check",
  "farm_plan",
  "water_budget",
  "daily_weather",
  "weekly_weather",
  "account_update",
];
async function receive(message: { data?: Record<string, string | object> }) {
  const data = message.data;
  if (
    !data ||
    !allow.includes(String(data.kind)) ||
    !/^[a-f0-9]{64}$/.test(String(data.ref))
  )
    return;
  if (!(await consent())) return;
  await Notices.scheduleNotificationAsync({
    content: {
      title: "ResQ AI",
      body: "A routine update is available.",
      data: { ref: data.ref, kind: data.kind },
    },
    trigger: Platform.OS === "android" ? { channelId: "routine" } : null,
  });
}
export function background() {
  Notices.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldSetBadge: false,
      shouldPlaySound: false,
    }),
  });
  setBackgroundMessageHandler(getMessaging(), receive);
}
export async function enable(
  register: (token: string) => Promise<void>,
  session: Owner,
  resume = false,
  failed = () => {},
) {
  const sequence = ++generation;
  const owner = await ownerId(session);
  if (resume && owner !== (await consent())) throw Error("No saved permission");
  if (Platform.OS === "android")
    await Notices.setNotificationChannelAsync("routine", {
      name: "Routine updates",
      importance: Notices.AndroidImportance.DEFAULT,
    });
  const permission = await (resume
    ? Notices.getPermissionsAsync()
    : Notices.requestPermissionsAsync());
  if (!permission.granted) throw Error("Permission denied");
  const service = getMessaging();
  async function update(token: string) {
    if (sequence !== generation || !(Date.parse(session.expires) > Date.now()))
      throw Error("Session ended");
    await register(token);
    if (sequence !== generation) throw Error("Session ended");
    await Secure.setItemAsync(
      consentStorageSlot,
      JSON.stringify({ owner, expires: session.expires }),
      { keychainAccessible: Secure.WHEN_UNLOCKED_THIS_DEVICE_ONLY },
    );
    if (sequence !== generation) await Secure.deleteItemAsync(consentStorageSlot);
  }
  const start = async () => {
    if (sequence !== generation) throw Error("Session ended");
    tokenRequested = true;
    await update(await getToken(service));
  };
  pending = pending.then(start, start);
  await pending;
  if (sequence !== generation) throw Error("Session ended");
  const rotate = onTokenRefresh(service, (token) => {
      if (sequence !== generation) return;
      const refresh = () => update(token);
      pending = pending.then(refresh, refresh).catch(failed);
      return pending as Promise<void>;
    }),
    foreground = onMessage(service, receive);
  return () => {
    if (sequence === generation) generation++;
    rotate();
    foreground();
  };
}
