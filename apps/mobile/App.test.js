import React from "react";
import {
  render,
  screen,
  fireEvent,
  waitFor,
  cleanup,
} from "@testing-library/react-native";
import App from "./App";
import { restore, vault } from "./storage";

jest.mock("./storage", () => ({
  restore: jest.fn(),
  saveSession: jest.fn(),
  vault: jest.fn(),
}));
jest.mock("expo-audio", () => ({
  useAudioRecorder: () => ({ stop: jest.fn() }),
  RecordingPresets: { HIGH_QUALITY: {} },
  requestRecordingPermissionsAsync: async () => ({ granted: false }),
}));
jest.mock("expo-location", () => ({
  requestForegroundPermissionsAsync: async () => ({ granted: false }),
}));
jest.mock("expo-image-picker", () => ({}));
jest.mock("expo-crypto", () => ({ randomUUID: () => "local-example-id" }));
jest.mock("expo-file-system", () => ({
  Paths: { document: "documents" },
  File: class {
    create() {}
    write() {}
  },
}));
jest.mock("@scure/base", () => ({ base64: {} }));
jest.mock("react-native-maps", () => ({
  __esModule: true,
  default: "Map",
  Marker: "Marker",
}));

// React Native initializes native component shims on the first render.
jest.setTimeout(45000);
const original = global.fetch;
afterEach(async () => {
  await cleanup();
  global.fetch = original;
  jest.clearAllMocks();
});
const tap = async (label) => fireEvent.press(await screen.findByText(label));

async function start(role) {
  const report = {
    id: 7,
    location: "Drill sector",
    description: "Exercise only",
    version: 2,
    status: "assigned",
    priority: "reviewed",
  };
  let journal = { jobs: [], reports: role === "responder" ? [report] : [] };
  const local = {
    read: () => JSON.parse(JSON.stringify(journal)),
    save: (j) => {
      journal = j;
    },
  };
  restore.mockResolvedValue({
    user: { id: 5, name: "Exercise", region: "Pune", role },
    token: "local",
    expires: new Date(Date.now() + 360000).toISOString(),
  });
  vault.mockResolvedValue(local);
  global.fetch = jest.fn(async (url, opt) => {
    if (opt.method === "POST") throw Error("Offline");
    const data = url.endsWith("/reports")
      ? journal.reports
      : url.includes("/live?")
        ? { events: [] }
        : url.includes("/guidance")
          ? { guides: [] }
          : [];
    return { ok: true, json: async () => data };
  });
  await render(<App />);
  await waitFor(() => expect(vault).toHaveBeenCalledWith(5));
  return local;
}
test("citizen can queue text without microphone access", async () => {
  const local = await start("citizen");
  await tap("SOS · Report");
  await tap("Record voice · up to 45 s");
  expect(await screen.findByText(/Microphone denied/)).toBeTruthy();
  await fireEvent.changeText(
    screen.getByLabelText("What happened?"),
    "Practice flood",
  );
  await tap("Confirm drill · flood");
  await waitFor(() => expect(local.read().jobs[0]?.tries).toBe(1));
  expect(local.read().jobs[0]).toMatchObject({
    path: "/reports",
    payload: { description: "Practice flood", hazard: "flood" },
  });
  expect(local.read().jobs[0].voice).toBeUndefined();
});
test("persistence failure leaves the report editable and never claims success", async () => {
  const local = await start("citizen");
  await tap("SOS · Report");
  await fireEvent.changeText(
    screen.getByLabelText("What happened?"),
    "Keep this",
  );
  local.save = () => {
    throw Error("Storage full");
  };
  await tap("Confirm drill · flood");
  expect(await screen.findByText(/Unable to save/)).toBeTruthy();
  expect(screen.getByDisplayValue("Keep this")).toBeTruthy();
  expect(screen.queryByText("Saved on device")).toBeNull();
  expect(local.read().jobs).toHaveLength(0);
});
test("responder sees an assignment and queues a versioned decision offline", async () => {
  const local = await start("responder");
  await fireEvent.press(screen.getAllByText("Reports")[0]);
  await screen.findByText("#7 · assigned");
  await fireEvent.changeText(screen.getByLabelText("Note"), "Drill accepted");
  await tap("Accept");
  await waitFor(() => expect(local.read().jobs[0]?.tries).toBe(1));
  expect(local.read().jobs[0]).toMatchObject({
    path: "/reports/7/actions",
    payload: { action: "accept", version: 2, note: "Drill accepted" },
  });
});
