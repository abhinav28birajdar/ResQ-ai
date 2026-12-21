import React, { useEffect, useRef, useState } from "react";
import { TextInput, View, type ViewStyle } from "react-native";
import { randomUUID } from "expo-crypto";
import type { Session } from "./storage";

export type Hub = {
  lang: string;
  region: string;
  auth: Session | null;
  card: ViewStyle;
  row: ViewStyle;
  ink: string;
  paper: string;
  t: (en: string, hi: string, mr: string) => string;
  button: (title: string, tap: () => void, kind?: boolean) => React.ReactNode;
  line: (title: string, bold?: boolean) => React.ReactNode;
  call: <T>(
    path: string,
    body?: unknown,
    key?: string,
    method?: "DELETE",
  ) => Promise<T>;
  run: (fn: () => Promise<void>) => Promise<void>;
  tell: (text: string) => void;
  help: () => void;
  signedIn: () => boolean;
};
export const regions = ["Pune", "Mumbai", "Nagpur"];

export function input(
  h: Hub,
  title: string,
  value: string,
  onChangeText: (s: string) => void,
  options: { numeric?: boolean; multi?: boolean; limit?: number } = {},
) {
  return (
    <View key={title} style={{ gap: 4 }}>
      {h.line(title)}
      <TextInput
        accessibilityLabel={title}
        value={value}
        onChangeText={onChangeText}
        keyboardType={options.numeric ? "decimal-pad" : "default"}
        maxLength={options.limit || (options.numeric ? 16 : 120)}
        autoCapitalize="none"
        multiline={options.multi}
        style={{
          borderWidth: 1,
          borderColor: "#758e7d",
          backgroundColor: h.paper,
          color: h.ink,
          padding: 13,
          borderRadius: 12,
          minHeight: options.multi ? 84 : 48,
          fontSize: 17,
        }}
      />
    </View>
  );
}
export function choices(
  h: Hub,
  values: Record<string, string>,
  selected: string,
  select: (item: string) => void,
) {
  return (
    <View style={h.row}>
      {Object.entries(values).map(([id, label]) =>
        h.button((selected === id ? "✓ " : "") + label, () => select(id)),
      )}
    </View>
  );
}
export const labels = (values: string[]) =>
  Object.fromEntries(values.map((x) => [x, x]));
export const ist = (s: string) =>
  new Date(s).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    hour12: false,
  }) + " IST";

// Only mounted views retain private responses. Ignore late reads after a change.
export function useRows<T>(h: Hub, path: string | null, interval = 0) {
  const [data, set] = useState<T>();
  const [error, failed] = useState(false);
  const [revision, refresh] = useState(0);
  const call = useRef(h.call);
  call.current = h.call;
  useEffect(() => {
    set(undefined);
    failed(false);
  }, [path, h.auth]);
  useEffect(() => {
    if (!path) return;
    let active = true,
      busy = false;
    const load = async () => {
      if (busy) return;
      busy = true;
      try {
        const x = await call.current<T>(path);
        if (active) {
          set(x);
          failed(false);
        }
      } catch {
        if (active) failed(true);
      } finally {
        busy = false;
      }
    };
    void load();
    const timer = interval ? setInterval(load, interval) : undefined;
    return () => {
      active = false;
      if (timer) clearInterval(timer);
    };
  }, [path, h.auth, interval, revision]);
  const reload = () => refresh((r) => r + 1);
  const status = !path ? null : error ? (
    <>
      {h.line(
        h.t(
          "Refresh failed. Data may be outdated.",
          "रिफ्रेश विफल। डेटा पुराना हो सकता है।",
          "माहिती ताजी करता आली नाही. जुनी असू शकते.",
        ),
      )}
      {h.button(h.t("Retry", "फिर कोशिश करें", "पुन्हा प्रयत्न"), reload)}
    </>
  ) : data === undefined ? (
    h.line("…")
  ) : null;
  return { data, status, reload, error };
}

// A dropped response must not mint a new request ID on explicit retry.
export function useSubmit(h: Hub) {
  const pending = useRef(new Map<string, string>());
  return function submit<T>(
    path: string,
    body: unknown,
    done: (result: T) => void,
  ) {
    const fingerprint = JSON.stringify([path, body]);
    const key = pending.current.get(fingerprint) || randomUUID();
    pending.current.set(fingerprint, key);
    void h.run(async () => {
      const response = await h.call<T>(path, body, key);
      pending.current.delete(fingerprint);
      done(response);
    });
  };
}
