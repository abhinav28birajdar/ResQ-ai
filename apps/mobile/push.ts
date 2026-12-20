import { Platform } from "react-native";
import {
  getMessaging,
  onMessage,
  onTokenRefresh,
  getToken,
  setBackgroundMessageHandler,
} from "@react-native-firebase/messaging";
import * as Notices from "expo-notifications";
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
export async function enable(register: (token: string) => Promise<void>) {
  if (Platform.OS === "android")
    await Notices.setNotificationChannelAsync("routine", {
      name: "Routine updates",
      importance: Notices.AndroidImportance.DEFAULT,
    });
  if (!(await Notices.requestPermissionsAsync()).granted)
    throw Error("Permission denied");
  const service = getMessaging();
  await register(await getToken(service));
  const rotate = onTokenRefresh(service, register),
    foreground = onMessage(service, receive);
  return () => {
    rotate();
    foreground();
  };
}
