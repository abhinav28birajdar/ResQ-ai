import React from "react";
import {
  render,
  screen,
  fireEvent,
  act,
  waitFor,
  cleanup,
} from "@testing-library/react-native";
import App from "./App";
import { Alert } from "react-native";
import { restore, saveSession, vault } from "./storage";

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
jest.mock("expo-crypto", () => {
  let sequence = 0;
  return { randomUUID: () => "local-example-id-" + ++sequence };
});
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
  jest.restoreAllMocks();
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
    clear: jest.fn(async () => {
      journal = { jobs: [], reports: [] };
    }),
    lock: jest.fn(() => {
      journal = { ...journal, reports: [] };
    }),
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
  await waitFor(() =>
    expect(vault).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1"),
      false,
      5,
    ),
  );
  return local;
}
test("T25 a private draft stays local until confirmation and queues with its destination", async () => {
  const local = await start("citizen");
  await tap("District help");
  await tap("District unknown");
  await fireEvent.changeText(
    await screen.findByLabelText("Private draft"),
    "Collect rainwater",
  );
  expect(await screen.findByText("Overflow 500 L")).toBeTruthy();
  await tap("Review before sharing");
  expect(await screen.findByText(/An administrator must find/)).toBeTruthy();
  expect(local.read().jobs).toHaveLength(0);
  expect(
    global.fetch.mock.calls.filter(
      ([url, opt]) => url.endsWith("/threads") && opt.method === "POST",
    ),
  ).toHaveLength(0);
  await tap("Edit draft");
  await fireEvent.changeText(
    await screen.findByLabelText("Private draft"),
    "Please check the exercise tank",
  );
  await tap("Review before sharing");
  await tap("Confirm and send");
  await waitFor(() => expect(local.read().jobs[0]?.tries).toBe(1));
  expect(local.read().jobs[0]).toMatchObject({
    path: "/threads",
    payload: {
      text: "Please check the exercise tank",
      language: "en",
      category: "message",
      region: "unmapped",
      confirmed: true,
    },
  });
  expect(
    await screen.findByText("District message saved on device"),
  ).toBeTruthy();
});

test("T25 a resident can read a team reply and queue a follow-up on the same thread", async () => {
  const local = await start("citizen");
  const fallback = global.fetch;
  global.fetch = jest.fn(async (url, opt) =>
    url.endsWith("/threads") && opt.method === "GET"
      ? {
          ok: true,
          json: async () => [
            {
              id: 14,
              status: "acknowledged",
              region: "Pune",
              team_listed: true,
              posts: [
                {
                  id: 2,
                  body: "Exercise received",
                  read: false,
                  mine: false,
                  created_at: "2026-12-18T11:00:00Z",
                },
              ],
            },
          ],
        }
      : fallback(url, opt),
  );
  await tap("District help");
  expect(await screen.findByText("Exercise received")).toBeTruthy();
  await tap("Reply #14");
  await fireEvent.changeText(
    await screen.findByLabelText("Private draft"),
    "Second message",
  );
  await tap("Review before sharing");
  await tap("Confirm and send");
  await waitFor(() =>
    expect(local.read().jobs[0]?.path).toBe("/threads/14/posts"),
  );
  expect(local.read().jobs[0].payload).toEqual({
    confirmed: true,
    text: "Second message",
    language: "en",
  });
});

test("a resident can estimate tank overflow offline", async () => {
  await start("citizen");
  await tap("Water");
  for (const [label, value] of [
    ["Area m²", "100"],
    ["Rain mm", "25"],
    ["Fill L", "1500"],
    ["Capacity L", "3000"],
  ]) {
    await fireEvent.changeText(await screen.findByLabelText(label), value);
  }
  await tap("Calculate");
  expect(await screen.findByText("Overflow 500 L")).toBeTruthy();
  expect(await screen.findByText("Added 1500 L")).toBeTruthy();
  expect(await screen.findByText(/Device estimate/)).toBeTruthy();
});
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

const rejected = (status, detail) => ({
  ok: false,
  status,
  json: async () => ({ detail }),
});
async function confirm(label) {
  const prompt = jest.spyOn(Alert, "alert").mockImplementation(() => {});
  await tap(label);
  await act(async () => {
    prompt.mock.calls[0][2][1].onPress();
  });
}

test.each([
  [401, "Session revoked"],
  [403, "Membership suspended"],
])(
  "T11 status %i locks cached assignments and keeps unsent changes",
  async (status, detail) => {
    const local = await start("responder");
    await fireEvent.press(screen.getAllByText("Reports")[0]);
    await screen.findByText("#7 · assigned");
    await fireEvent.changeText(screen.getByLabelText("Note"), "Drill accepted");
    await tap("Accept");
    await waitFor(() => expect(local.read().jobs[0].tries).toBe(1));
    const key = local.read().jobs[0].id;
    global.fetch.mockResolvedValueOnce(rejected(status, detail));
    await tap("Retry sync");
    expect(await screen.findByText(/Session ended/)).toBeTruthy();
    expect(saveSession).toHaveBeenLastCalledWith(
      expect.stringContaining("/api/v1"),
      false,
      null,
    );
    expect(local.lock).toHaveBeenCalledTimes(1);
    expect(local.clear).not.toHaveBeenCalled();
    expect(local.read().reports).toEqual([]);
    expect(local.read().jobs[0].id).toBe(key);
    await tap("Reports");
    expect(screen.queryByText("#7 · assigned")).toBeNull();
  },
);

test("T11 device sign out works offline and ignores a delayed private response", async () => {
  const local = await start("responder");
  await fireEvent.press(screen.getAllByText("Reports")[0]);
  await screen.findByText("#7 · assigned");
  let finish;
  global.fetch.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  // Changing language starts the normal background refresh.
  await tap("हिन्दी");
  await waitFor(() => expect(finish).toBeDefined());
  await tap("खाता");
  await confirm("लॉग आउट");
  await waitFor(() => expect(local.clear).toHaveBeenCalledTimes(1));
  await act(async () =>
    finish({
      ok: true,
      json: async () => [{ id: 98, description: "late private assignment" }],
    }),
  );
  expect(local.read()).toEqual({ reports: [], jobs: [] });
  expect(saveSession).toHaveBeenLastCalledWith(
    expect.stringContaining("/api/v1"),
    false,
    null,
  );
  expect(await screen.findByText(/सर्वर की पुष्टि बाकी/)).toBeTruthy();
  await tap("रिपोर्ट");
  expect(screen.queryByText(/late private assignment/)).toBeNull();
});

test("T02 rejected reports stay editable and do not retry indefinitely", async () => {
  const local = await start("citizen");
  await tap("SOS · Report");
  await fireEvent.changeText(
    screen.getByLabelText("What happened?"),
    "Exercise",
  );
  await fireEvent.changeText(screen.getByLabelText("People affected"), "-2");
  await tap("Confirm drill · flood");
  expect(await screen.findByText(/0–100000/)).toBeTruthy();
  expect(local.read().jobs).toHaveLength(0);
  await fireEvent.changeText(screen.getByLabelText("People affected"), "3");
  global.fetch.mockResolvedValueOnce(rejected(422, "Invalid location"));
  await tap("Confirm drill · flood");
  await screen.findByText("Edit rejected report");
  const [job] = local.read().jobs;
  expect(job.payload.people).toBe(3);
  await tap("Retry sync");
  expect(
    global.fetch.mock.calls.filter(([_, opt]) => opt.method === "POST"),
  ).toHaveLength(1);
  await tap("Edit rejected report");
  expect(screen.getByDisplayValue("Exercise")).toBeTruthy();
  expect(screen.getByDisplayValue("3")).toBeTruthy();
  await fireEvent.changeText(
    screen.getByLabelText("Landmark"),
    "Training location",
  );
  await tap("Confirm drill · flood");
  await waitFor(() => expect(local.read().jobs[0].error).toBe("retry"));
  expect(local.read().jobs).toHaveLength(1);
  const [updated] = local.read().jobs;
  expect(updated.id).not.toBe(job.id);
  expect(updated.payload.location).toBe("Training location");
});

test("T02 dropping an invalid attachment retains the server receipt without resubmission", async () => {
  const local = await start("citizen");
  local.save({
    reports: [
      {
        id: 18,
        description: "Training report",
        status: "received",
        version: 1,
      },
    ],
    jobs: [
      {
        id: "attachment",
        path: "/reports",
        payload: {},
        receipt: 18,
        photo: "xyz",
        error: "413",
        tries: 1,
        next: 0,
      },
    ],
  });
  await tap("Reports");
  await tap("Retry sync");
  await screen.findByText("#18 received · media pending");
  await confirm("Discard rejected photo");
  expect(local.read().jobs).toHaveLength(0);
  expect(local.read().reports[0].id).toBe(18);
  expect(
    global.fetch.mock.calls.filter(([_, opt]) => opt.method === "POST"),
  ).toHaveLength(0);
});
