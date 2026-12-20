"use client";
import { useState, useEffect } from "react";
import { api, useApp, useAction, useData, describe } from "./core";
type Timing = {
  daily: boolean;
  weekly: boolean;
  hour: number;
  quiet_start: number;
  quiet_end: number;
};
type History = {
  identity: string;
  kind: string;
  state: string;
  received: string | null;
};
export function Routine() {
  const { scope, t, lang, toast, refresh } = useApp(),
    { act, error, busy } = useAction();
  const timing = useData<Timing>("/routine"),
    history = useData<History[]>("/routine/history", 30000);
  const [issue, set] = useState("");
  const vapid = process.env.NEXT_PUBLIC_FIREBASE_VAPID;
  const cloud = Boolean(vapid && scope.uid && scope.firebase);
  useEffect(() => {
    if (!cloud || !("serviceWorker" in navigator)) return;
    function message(e: MessageEvent) {
      const ref = e.data?.ref;
      if (typeof ref !== "string" || !/^[a-f0-9]{64}$/.test(ref)) return;
      void api("/routine/" + ref + "/observe", scope, {})
        .then(() => refresh())
        .catch(() => {});
    }
    navigator.serviceWorker.addEventListener("message", message);
    return () =>
      navigator.serviceWorker.removeEventListener("message", message);
  }, [cloud, scope, refresh]);
  async function enable() {
    try {
      if (
        !("Notification" in window) ||
        (await Notification.requestPermission()) !== "granted"
      )
        return set(t("Permission denied", "अनुमति नहीं", "परवानगी नाही"));
      const { setup } = await import("./cloud");
      const { getMessaging, getToken, isSupported } =
        await import("firebase/messaging");
      if (!(await isSupported())) return set("Push unavailable");
      const token = await getToken(getMessaging(setup()), {
        vapidKey: vapid,
        serviceWorkerRegistration: await navigator.serviceWorker.ready,
      });
      await api("/routine/register", scope, {
        token,
        language: lang,
        consent: true,
      });
      set("");
      toast("Registered · Test delivery requires authorization");
    } catch (e) {
      set(describe(e));
    }
  }
  return (
    <>
      <h2>{t("Weather summaries", "मौसम सारांश", "हवामान सारांश")}</h2>
      {timing.data && (
        <form
          key={JSON.stringify(timing.data)}
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            void act("/routine", {
              daily: f.has("daily"),
              weekly: f.has("weekly"),
              hour: Number(f.get("hour")),
              quiet_start: Number(f.get("quiet_start")),
              quiet_end: Number(f.get("quiet_end")),
            });
          }}
        >
          <div className="row">
            <label>
              <input
                type="checkbox"
                name="daily"
                defaultChecked={timing.data.daily}
              />{" "}
              {t("Daily", "रोज", "दररोज")}
            </label>
            <label>
              <input
                type="checkbox"
                name="weekly"
                defaultChecked={timing.data.weekly}
              />{" "}
              {t("Weekly · Monday", "साप्ताहिक · सोमवार", "साप्ताहिक · सोमवार")}
            </label>
          </div>
          <small>
            {t(
              "In-app forecast for your account district · India time",
              "खाते के जिले का पूर्वानुमान · भारतीय समय",
              "खात्यातील जिल्ह्याचा अंदाज · भारतीय वेळ",
            )}
          </small>
          <div className="hub-fields">
            {(["hour", "quiet_start", "quiet_end"] as const).map((k, i) => (
              <label key={k}>
                {
                  [
                    t("Delivery hour", "सूचना समय", "सूचना वेळ"),
                    t("Quiet from", "शांत समय शुरू", "शांत वेळ सुरू"),
                    t("Quiet until", "शांत समय समाप्त", "शांत वेळ समाप्त"),
                  ][i]
                }
                <select name={k} defaultValue={timing.data![k]}>
                  {Array.from({ length: 24 }, (_, h) => (
                    <option key={h} value={h}>
                      {String(h).padStart(2, "0")}:00
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          <button disabled={busy} className="btn light">
            {t("Save schedule", "समय सहेजें", "वेळ जतन करा")}
          </button>
        </form>
      )}
      {cloud && (
        <div className="row">
          <button className="btn" onClick={() => void enable()}>
            Enable routine test push
          </button>
          <button
            className="btn"
            onClick={() =>
              void act("/routine/register", undefined, undefined, "DELETE")
            }
          >
            Unlink device
          </button>
        </div>
      )}
      {history.data?.slice(0, 3).map((h) => (
        <small key={h.identity}>
          {h.kind} · {h.state} · {h.received ? "Observed" : "Receipt unknown"}
        </small>
      ))}
      {error || issue || timing.error}
    </>
  );
}
