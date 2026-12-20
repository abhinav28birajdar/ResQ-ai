"use client";
import { useState } from "react";
import {
  api,
  describe,
  save,
  useApp,
  useData,
  useAction,
  type Region,
  type Scope,
} from "./core";
import { clearDevice, pending } from "./offline";
export type Identity = {
  user: null | { id: number; name: string; role: string; region: Region };
  test: boolean;
  hosted: boolean;
  firebase: boolean;
};
export async function leave(scope: Scope) {
  await Promise.all(
    (["Pune", "Mumbai"] as const).map((region) =>
      clearDevice({ ...scope, region }),
    ),
  );
  for (const key of ["star", "places", "identity"])
    localStorage.removeItem("resq:" + key);
  location.replace(location.pathname);
  location.reload();
}
export function Account() {
  const { scope, t, region, refresh, go, lang } = useApp();
  const [provider, selectProvider] = useState(false);
  async function firebaseLogin(flow: string, email = "", password = "") {
    setBusy(true);
    try {
      setError(
        await (
          await import("./cloud")
        ).federated(flow, email, password, scope, lang),
      );
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  const [mode, choose] = useState("login"),
    [secret, setSecret] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const devices = useData<{
    provider: string;
    enrolled: boolean;
    requested: string | null;
    devices: { label: string; id: number; expires: string; current: boolean }[];
  }>(scope.uid ? "/auth/devices" : null);
  const labels: Record<string, string> = {
    login: t("Sign in", "लॉग इन", "प्रवेश करा"),
    register: t("Create account", "खाता बनाएं", "खाते तयार करा"),
    recover: t("Forgot password", "पासवर्ड भूल गए", "पासवर्ड विसरलात"),
    verify: t("Verify email", "ईमेल सत्यापित करें", "ईमेल सत्यापित करा"),
    reset: t("Reset password", "पासवर्ड बदलें", "पासवर्ड बदला"),
  };
  async function submit(form: FormData) {
    const val = (k: string) => String(form.get(k) || "");
    const email = val("email"),
      password = val("password"),
      code = val("code");
    setBusy(true);
    setError("");
    try {
      if (provider) return await firebaseLogin(mode, email, password);
      if (mode === "login") {
        const current = await api<Identity>("/auth/login", scope, {
          email,
          password,
          otp: val("otp"),
        });
        if (current.user) {
          save("region", current.user.region);
          location.hash =
            current.user.role === "researcher"
              ? "research"
              : current.user.role === "citizen"
                ? "home"
                : current.user.role;
          location.reload();
        }
      } else if (mode === "register") {
        await api("/auth/register", scope, {
          email,
          password,
          name: val("name"),
          region,
        });
        choose("verify");
      } else if (mode === "recover") {
        await api("/auth/recover", scope, { email });
        choose("reset");
      } else {
        await api(
          "/auth/redeem",
          scope,
          mode === "reset" ? { code, password } : { code },
        );
        choose("login");
      }
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  async function manage(path: string, body: unknown = {}, method = "POST") {
    try {
      setError("");
      if (
        path === "logout" &&
        (await pending(scope)).length &&
        !confirm("Signing out clears unsent changes on this device. Continue?")
      )
        return;
      const result = await api<{ secret?: string }>(
        "/auth/" + path,
        scope,
        body,
        method,
      );
      if (path === "logout") {
        if (devices.data?.provider === "firebase")
          await (await import("./cloud")).disconnect().catch(() => {});
        await leave(scope);
      }
      setSecret(result.secret || "");
      refresh();
    } catch (e) {
      setError(describe(e));
    }
  }
  if (scope.hosted)
    return (
      <div className="panel stack">
        <h2>Public exercise</h2>
        <p>
          Temporary, synthetic data only. This demo sleeps and resets. No staff
          access or external emergency delivery.
        </p>
        <button
          className="btn"
          onClick={() =>
            api("/demo/reset", scope, {})
              .then(() => leave(scope))
              .catch((e) => setError(describe(e)))
          }
        >
          Reset exercise
        </button>
        {error}
      </div>
    );
  return (
    <section
      className="panel stack"
      style={{ maxWidth: 580, marginInline: "auto", width: "100%" }}
    >
      <small>
        {t(
          "Local drill · No rescue dispatch",
          "स्थानीय अभ्यास · बचाव सेवा नहीं",
          "स्थानिक सराव · बचाव सेवा नाही",
        )}{" "}
        · {region}
      </small>
      {scope.uid ? (
        <>
          <h2>
            {scope.user} · #{scope.uid}
          </h2>
          <button className="btn" onClick={() => void manage("logout")}>
            {t("Sign out", "लॉग आउट", "बाहेर पडा")}
          </button>
          <h3>Signed-in devices</h3>
          {devices.error}
          {devices.data?.devices.map((d) => (
            <div className="between" key={d.id}>
              {d.label} · {new Date(d.expires).toLocaleString()}{" "}
              {d.current ? (
                "This device"
              ) : (
                <button
                  className="btn"
                  onClick={() =>
                    void manage("devices/" + d.id, undefined, "DELETE")
                  }
                >
                  Revoke
                </button>
              )}
            </div>
          ))}
          {devices.data?.provider === "local" &&
            (!devices.data.enrolled ? (
              <>
                {secret ? (
                  <form
                    className="stack"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void manage("confirm", {
                        otp: new FormData(e.currentTarget).get("otp"),
                      });
                    }}
                  >
                    <p>
                      Add this key to your authenticator and keep it private.
                    </p>
                    <code style={{ overflowWrap: "anywhere" }}>{secret}</code>
                    <label>
                      Authenticator code
                      <input required name="otp" inputMode="numeric" />
                    </label>
                    <button className="btn">Confirm</button>
                  </form>
                ) : (
                  <button className="btn" onClick={() => void manage("enroll")}>
                    Set up two-step login
                  </button>
                )}
              </>
            ) : (
              scope.user === "citizen" && (
                <form
                  className="stack"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void manage("request", {
                      role: new FormData(e.currentTarget).get("role"),
                    });
                  }}
                >
                  <label>
                    Request district access
                    <select name="role">
                      {["responder", "operator", "ngo", "researcher"].map(
                        (r) => (
                          <option key={r}>{r}</option>
                        ),
                      )}
                    </select>
                  </label>
                  <button className="btn">Submit for approval</button>
                  {devices.data.requested && (
                    <small>Pending review · {devices.data.requested}</small>
                  )}
                </form>
              )
            ))}
        </>
      ) : (
        <>
          <h2>{labels[mode]}</h2>
          {scope.firebase && (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={provider}
                  onChange={(e) => {
                    selectProvider(e.target.checked);
                    choose("login");
                  }}
                />{" "}
                Firebase resident account
              </label>
              <button
                className="btn"
                disabled={busy}
                onClick={() => void firebaseLogin("google")}
              >
                Continue with Google
              </button>
            </>
          )}
          <form
            key={mode}
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              void submit(new FormData(e.currentTarget));
            }}
          >
            {mode === "register" && (
              <label>
                {t("Name", "नाम", "नाव")}
                <input required name="name" maxLength={120} />
              </label>
            )}
            {["login", "register", "recover"].includes(mode) ? (
              <label>
                {t("Email", "ईमेल", "ईमेल")}
                <input
                  name="email"
                  type="email"
                  autoComplete="username"
                  required
                />
              </label>
            ) : (
              <label>
                {t(
                  "Code from the private local mailbox",
                  "स्थानीय मेलबॉक्स का कोड",
                  "स्थानिक मेलबॉक्सचा कोड",
                )}{" "}
                (.local/mail · 15 min)
                <input name="code" required autoComplete="one-time-code" />
              </label>
            )}
            {["login", "register", "reset"].includes(mode) && (
              <label>
                {t("Password", "पासवर्ड", "पासवर्ड")} (12+)
                <input
                  required
                  name="password"
                  minLength={12}
                  type="password"
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                />
              </label>
            )}
            {mode === "login" && (
              <label>
                {t(
                  "Authenticator code if enabled",
                  "सक्षम होने पर कोड",
                  "सक्षम असल्यास कोड",
                )}
                <input
                  name="otp"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                />
              </label>
            )}
            <button disabled={busy} className="btn primary">
              {labels[mode]}
            </button>
          </form>
          <div
            className="row"
            style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
          >
            {Object.keys(labels)
              .filter(
                (k) =>
                  k !== mode && (!provider || !["reset", "verify"].includes(k)),
              )
              .map((k) => (
                <button
                  key={k}
                  className="btn light"
                  onClick={() => {
                    choose(k);
                    setError("");
                  }}
                >
                  {labels[k]}
                </button>
              ))}
          </div>
          <button className="btn" onClick={() => go("contacts")}>
            {t("Official contacts", "आधिकारिक संपर्क", "अधिकृत संपर्क")}
          </button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
export function Applications() {
  const { space } = useApp(),
    { act, error } = useAction();
  const list = useData<{ id: number; name: string; role: string }[]>(
    "/auth/applications",
    15000,
  );
  return (
    <section className="panel stack">
      <h2>Staff applications</h2>
      {list.error || error || (!list.data?.length && "No pending requests")}
      {list.data?.map((u) => (
        <form
          className="stack"
          key={u.id}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            void act("/auth/applications/" + u.id, {
              role: u.role,
              approve: true,
              org_id: Number(f.get("org")) || null,
            });
          }}
        >
          <strong>
            #{u.id} · {u.name} · {u.role}
          </strong>
          {u.role === "ngo" && (
            <select required aria-label="Organization" name="org">
              {space?.organizations.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          )}
          <button className="btn primary">Approve verified member</button>
          <button
            type="button"
            className="btn"
            onClick={() =>
              void act("/auth/applications/" + u.id, {
                role: u.role,
                approve: false,
              })
            }
          >
            Decline
          </button>
        </form>
      ))}
    </section>
  );
}
