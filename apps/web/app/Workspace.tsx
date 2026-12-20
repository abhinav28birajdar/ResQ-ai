"use client";
import { useState, type ReactNode } from "react";
import {
  entries,
  HazardOptions,
  Modal,
  Retry,
  stamp,
  useAction,
  useApp,
  useData,
  type Bulletin,
  type Named,
  type Shelter,
} from "./core";
import { Reports } from "./Reports";
import { Sources } from "./Overview";
import { Guide } from "./Support";
type Row = { id: number };
type Relief = {
  organizations: Named[];
  stock: (Row & {
    org_id: number;
    item: string;
    quantity: number;
    committed: number;
    travel_minutes: number;
    capacity: number | null;
    compatible_with: string[];
  })[];
  requests: (Row & {
    org_id: number;
    report_id: number | null;
    item: string;
    quantity: number;
    status: string;
    accessible: boolean;
    committed: number;
    delivered: number;
    max_minutes: number;
    capacity: number | null;
    created_at: string;
  })[];
  reservations: (Row & {
    stock_id: number;
    request_id: number;
    quantity: number;
    status: string;
    created_at: string;
  })[];
  movements: (Row & {
    stock_id: number;
    action: string;
    delta: number;
    committed_delta: number;
    note: string;
    created_at: string;
  })[];
};
type Strategy = "optimized" | "greedy";
type Plan = Record<
  Strategy,
  {
    request_id: number;
    stock_id: number | null;
    quantity: number;
    unmet: number;
    reason: string;
  }[]
> & {
  metrics: Record<
    Strategy,
    { unmet: number; jain_fulfillment: number | null; runtime_ms: number }
  >;
};
type Admin = Record<
  "members" | "feedback" | "sources" | "audit" | "jobs",
  (Row & {
    role: string;
    action: string;
    created_at: string;
    updated_at: string;
    name: string;
    target: string;
    changes: unknown;
    kind: string;
    status: string;
    attempts: number;
    error: string;
    message: string;
    consent: boolean;
    approved: boolean;
  })[]
> & { notifications: { role: string; read: boolean; count: number }[] };
type Prompt = {
  title: string;
  path: string;
  fields?: ReactNode;
  body?: Record<string, unknown>;
  submit?: string;
  reason?: boolean;
};
function Form({ prompt: p, close }: { prompt: Prompt; close: () => void }) {
  const { act, busy, problem } = useAction();
  return (
    <Modal
      title={p.title}
      close={() => {
        if (!busy) close();
      }}
    >
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const f = entries(e.currentTarget),
            v: Record<string, unknown> = { ...p.body, ...f };
          for (const k of [
            "org_id",
            "report_id",
            "max_minutes",
            "quantity",
            "capacity",
            "delta",
            "travel_minutes",
            "lat",
            "lng",
            "stock_id",
          ])
            if (k in f) v[k] = Number(f[k]);
          if (f.expires_at) v.expires_at = new Date(f.expires_at).toISOString();
          if (p.path.startsWith("/alerts") && f.message) {
            v.translations = {
              ...(f.hi ? { hi: f.hi } : {}),
              ...(f.mr ? { mr: f.mr } : {}),
            };
            delete v.hi;
            delete v.mr;
          }
          if (p.path.endsWith("/approve")) v.accessible = !!f.accessible;
          if (p.path === "/shelters") v.verified = !!f.verified;
          if (f.compatible_with)
            v.compatible_with = f.compatible_with
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean);
          void act(p.path, v, close);
        }}
      >
        {p.fields}
        {p.reason !== false && (
          <label>
            Reason or note
            <textarea name="note" required maxLength={2400} />
          </label>
        )}
        {problem}
        <button disabled={busy} className="btn primary">
          {p.submit || "Confirm"}
        </button>
      </form>
    </Modal>
  );
}
function Empty() {
  return <p className="muted">No entries in this workspace.</p>;
}
function Inventory() {
  const { page } = useApp(),
    [prompt, ask] = useState<Prompt>();
  const field = page === "responder",
    ngo = page === "ngo";
  const { data: d, error, retry } = useData<Relief>("/relief", 12000);
  const plan = useData<Plan>(field ? null : "/plan", 12000);
  if (!d) return <Retry error={error} retry={retry} />;
  const name = (id: number) =>
    d.organizations.find((o) => o.id === id)?.name || "—";
  function reserve(
    request_id: number,
    stock_id?: number | null,
    quantity?: number,
  ) {
    const request = d!.requests.find((r) => r.id === request_id)!;
    ask({
      title: "Reserve for request #" + request_id,
      path: "/reservations",
      body: { request_id },
      fields: (
        <>
          <p>
            {request.item} · {name(request.org_id)} ·{" "}
            {request.quantity - request.committed - request.delivered} needed
          </p>
          <label>
            Stock
            <select name="stock_id" required defaultValue={stock_id || ""}>
              <option value="">Select available stock</option>
              {d!.stock
                .filter(
                  (s) =>
                    s.org_id === request.org_id && s.quantity > s.committed,
                )
                .map((s) => (
                  <option value={s.id} key={s.id}>
                    {s.item} · {s.quantity - s.committed} available
                  </option>
                ))}
            </select>
          </label>
          <label>
            Quantity
            <input
              name="quantity"
              min="1"
              type="number"
              required
              defaultValue={quantity}
            />
          </label>
          <small>
            Verify compatibility, access, capacity and travel time. Record
            reasons for overriding the proposal.
          </small>
        </>
      ),
      submit: "Confirm reservation",
    });
  }
  const item = (
    <label>
      Item or resource
      <input
        name="item"
        required
        maxLength={120}
        placeholder="Food, medicine, transport, personnel…"
      />
    </label>
  );
  const capacity = (
    <label>
      Trip capacity
      <input
        name="capacity"
        type="number"
        min="1"
        placeholder="No extra limit"
      />
    </label>
  );
  return (
    <div className="stack">
      {prompt && <Form prompt={prompt} close={() => ask(undefined)} />}
      {!field && (
        <section className="panel stack">
          <div className="between">
            <h2>Stock</h2>
            {ngo && (
              <button
                className="btn primary"
                onClick={() =>
                  ask({
                    title: "Pledge or reconcile stock",
                    path: "/stock",
                    fields: (
                      <>
                        {item}
                        <label>
                          Quantity change (+ or −)
                          <input name="delta" required type="number" />
                        </label>
                        <div className="two">
                          <label>
                            Travel time in minutes
                            <input
                              type="number"
                              min="0"
                              name="travel_minutes"
                            />
                          </label>
                          {capacity}
                        </div>
                        <label>
                          Compatible alternatives
                          <input
                            name="compatible_with"
                            placeholder="Separate items with commas"
                          />
                        </label>
                      </>
                    ),
                    submit: "Record stock change",
                  })
                }
              >
                Adjust stock
              </button>
            )}
          </div>
          {!d.stock.length ? (
            <Empty />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {[
                      "Item",
                      "Partner",
                      "In stock",
                      "Committed",
                      "Available",
                      "Travel",
                      "Capacity",
                    ].map((s) => (
                      <th key={s}>{s}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.stock.map((s) => (
                    <tr key={s.id}>
                      <td>{s.item}</td>
                      <td>{name(s.org_id)}</td>
                      <td>{s.quantity}</td>
                      <td>{s.committed}</td>
                      <td>{s.quantity - s.committed}</td>
                      <td>{s.travel_minutes} min</td>
                      <td>{s.capacity ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
      <section className="panel stack">
        <div className="between">
          <h2>Supply requests</h2>
          {!ngo && (
            <button
              className="btn primary"
              onClick={() =>
                ask({
                  title: "New supply request",
                  path: "/requests",
                  reason: false,
                  fields: (
                    <>
                      <label>
                        Partner
                        <select name="org_id" required defaultValue="">
                          <option value="">Choose a relief partner</option>
                          {d.organizations.map((o) => (
                            <option key={o.id} value={o.id}>
                              {o.name}
                            </option>
                          ))}
                        </select>
                      </label>
                      {item}
                      <div className="two">
                        <label>
                          Quantity
                          <input
                            name="quantity"
                            type="number"
                            min="1"
                            required
                          />
                        </label>
                        <label>
                          SOS number (optional)
                          <input name="report_id" min="1" type="number" />
                        </label>
                        <label>
                          Time limit in minutes
                          <input
                            name="max_minutes"
                            type="number"
                            min="1"
                            defaultValue="1440"
                          />
                        </label>
                        {capacity}
                      </div>
                    </>
                  ),
                  submit: "Request approval",
                })
              }
            >
              New request
            </button>
          )}
        </div>
        {!d.requests.length && <Empty />}
        {d.requests.map((r) => (
          <div key={r.id} className="between inset">
            <div>
              <b>
                #{r.id} · {r.item} × {r.quantity}
              </b>{" "}
              · {r.status}
              <p>
                {name(r.org_id)} {r.report_id && "· SOS #" + r.report_id}
              </p>
              <small>
                {r.committed} committed · {r.delivered} delivered ·{" "}
                {r.quantity - r.committed - r.delivered} needed ·{" "}
                {r.max_minutes} min ·{" "}
                {r.accessible ? "Access reviewed" : "Access unconfirmed"}
              </small>
            </div>
            {page === "operator" &&
              !r.committed &&
              ["pending", "approved"].includes(r.status) && (
                <button
                  className="btn"
                  onClick={() =>
                    ask({
                      title: "Review request #" + r.id,
                      path: "/requests/" + r.id + "/approve",
                      fields: (
                        <>
                          <p>
                            {r.item} × {r.quantity} · {name(r.org_id)}
                          </p>
                          <label className="row">
                            <input
                              type="checkbox"
                              name="accessible"
                              defaultChecked={r.accessible}
                            />
                            Access verified for this exercise
                          </label>
                        </>
                      ),
                      submit: "Approve request",
                    })
                  }
                >
                  Review request
                </button>
              )}
            {!field &&
              r.accessible &&
              ["approved", "partial"].includes(r.status) && (
                <button className="btn" onClick={() => reserve(r.id)}>
                  Reserve
                </button>
              )}
          </div>
        ))}
      </section>
      {!field && (
        <>
          <section className="panel stack">
            <h2>Allocation proposals</h2>
            <p>
              Review both strategies. Only a confirmed reservation changes
              stock.
            </p>
            {!plan.data ? (
              <Retry error={plan.error} retry={plan.retry} />
            ) : (
              <div className="two">
                {(["greedy", "optimized"] as const).map((k) => (
                  <div key={k} className="inset stack">
                    <h3>
                      {k === "greedy" ? "First available" : "Fair allocation"}
                    </h3>
                    <small>
                      {plan.data!.metrics[k].unmet} unmet · Jain index{" "}
                      {plan.data!.metrics[k].jain_fulfillment ?? "—"} ·{" "}
                      {plan.data!.metrics[k].runtime_ms} ms
                    </small>
                    {plan.data![k].map((p, i) => (
                      <div key={i}>
                        <b>
                          Request #{p.request_id} · {p.quantity} proposed
                        </b>
                        <p>
                          {p.reason} · {p.unmet} unmet
                        </p>
                        {p.quantity > 0 && (
                          <button
                            className="link"
                            onClick={() =>
                              reserve(p.request_id, p.stock_id, p.quantity)
                            }
                          >
                            Review proposal
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </section>
          <section className="panel stack">
            <h2>Reservations</h2>
            {!d.reservations.length && <Empty />}
            {d.reservations.map((r) => (
              <div className="between" key={r.id}>
                <b>
                  Request #{r.request_id} · {r.quantity} ×{" "}
                  {d.stock.find((s) => s.id === r.stock_id)?.item} · {r.status}
                </b>
                {r.status === "reserved" && (
                  <div className="row">
                    {["deliver", "release"].map((action) => (
                      <button
                        className="btn"
                        key={action}
                        onClick={() =>
                          ask({
                            title:
                              action === "deliver"
                                ? "Confirm delivery"
                                : "Release reservation",
                            path: "/reservations/" + r.id + "/actions",
                            body: { action },
                            fields: (
                              <p>
                                Request #{r.request_id} · {r.quantity} units
                              </p>
                            ),
                          })
                        }
                      >
                        {action === "deliver" ? "Record delivery" : "Release"}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </section>
          <details className="panel">
            <summary>Stock movements</summary>
            {!d.movements.length && <Empty />}
            {d.movements.map((m) => (
              <div className="history" key={m.id}>
                {stamp(m.created_at)} ·{" "}
                {d.stock.find((s) => s.id === m.stock_id)?.item} · {m.action} ·
                Δ {m.delta} · Δ committed {m.committed_delta}
                <p>{m.note}</p>
              </div>
            ))}
          </details>
        </>
      )}
    </div>
  );
}
function Publishing() {
  const { alerts, region } = useApp(),
    [prompt, ask] = useState<Prompt>();
  function fields(a?: Bulletin) {
    return (
      <>
        <p>In-app exercise for {region} only.</p>
        {!a && (
          <label>
            Hazard
            <select name="hazard">
              <HazardOptions />
            </select>
          </label>
        )}
        <label>
          Title
          <input
            required
            name="title"
            maxLength={120}
            defaultValue={a?.title}
          />
        </label>
        <label>
          Message
          <textarea
            required
            maxLength={2400}
            name="message"
            defaultValue={a?.message}
          />
        </label>
        <div className="two">
          <label>
            हिन्दी
            <textarea name="hi" defaultValue={a?.translations.hi} />
          </label>
          <label>
            मराठी
            <textarea name="mr" defaultValue={a?.translations.mr} />
          </label>
        </div>
        <label>
          Expires at (device time)
          <input name="expires_at" type="datetime-local" required={!a} />
        </label>
      </>
    );
  }
  return (
    <section className="stack">
      <div className="between">
        <h2>Regional drill alerts</h2>
        <button
          className="btn primary"
          onClick={() =>
            ask({
              title: "New drill alert",
              path: "/alerts",
              reason: false,
              fields: fields(),
              submit: "Save draft",
            })
          }
        >
          New draft
        </button>
      </div>
      {!alerts.length && <Empty />}
      {alerts.map((a) => (
        <article key={a.id} className="panel stack">
          <div className="between">
            <h3>{a.title}</h3>
            <span className="chip">
              {a.status} · v{a.version}
            </span>
          </div>
          <p>{a.message}</p>
          <small>
            {region} · {a.hazard} · Expires {stamp(a.expires_at)} IST
          </small>
          <div className="row">
            {(a.status === "draft"
              ? ["publish", "cancel"]
              : a.status === "published"
                ? ["correct", "expire", "cancel"]
                : []
            ).map((action) => (
              <button
                className="btn"
                key={action}
                onClick={() =>
                  ask({
                    title: "Review · " + action + " alert",
                    path: "/alerts/" + a.id + "/actions",
                    body: { version: a.version, action },
                    fields:
                      action === "correct" ? (
                        fields(a)
                      ) : (
                        <>
                          <p>
                            {a.title} · {region}
                          </p>
                          <p>{a.message}</p>
                          {Object.values(a.translations).map((m, i) => (
                            <p key={i}>{m}</p>
                          ))}
                        </>
                      ),
                    submit: "Confirm " + action,
                  })
                }
              >
                {action[0].toUpperCase() + action.slice(1)}
              </button>
            ))}
          </div>
        </article>
      ))}
      {prompt && <Form prompt={prompt} close={() => ask(undefined)} />}
    </section>
  );
}
function Administration({ tab }: { tab: string }) {
  const { region } = useApp();
  const { data, error, retry } = useData<Admin>("/admin", 15000),
    shelters = useData<Shelter[]>("/shelters?region=" + region);
  const [prompt, ask] = useState<Prompt>();
  if (!data) return <Retry error={error} retry={retry} />;
  if (tab === "Notifications")
    return (
      <div className="panel stack">
        <h2>Local notification activity</h2>
        <p>
          Aggregated by workspace in {region}. Read status records an inbox
          action only.
        </p>
        {!data.notifications.length && <Empty />}
        {data.notifications.map((n) => (
          <div className="between history" key={n.role + String(n.read)}>
            <b>
              {n.role} · {n.read ? "Read" : "Unread"}
            </b>
            <span className="chip">{n.count}</span>
          </div>
        ))}
      </div>
    );
  const kind = tab.toLowerCase() as Exclude<keyof Admin, "notifications">;
  function edit(s?: Shelter) {
    ask({
      title: "Drill shelter",
      path: "/shelters",
      body: { id: s?.id },
      reason: false,
      fields: (
        <>
          <label>
            Name
            <input name="name" required defaultValue={s?.name} />
          </label>
          <label>
            Location
            <input name="location" required defaultValue={s?.location} />
          </label>
          <div className="two">
            <label>
              Latitude
              <input
                name="lat"
                type="number"
                step="any"
                min="-90"
                max="90"
                required
                defaultValue={s?.lat}
              />
            </label>
            <label>
              Longitude
              <input
                name="lng"
                type="number"
                step="any"
                min="-180"
                max="180"
                required
                defaultValue={s?.lng}
              />
            </label>
          </div>
          <label>
            Capacity
            <input
              type="number"
              name="capacity"
              min="0"
              placeholder="Unknown"
              defaultValue={s?.capacity ?? ""}
            />
          </label>
          <label className="row">
            <input
              type="checkbox"
              name="verified"
              defaultChecked={s?.verified}
            />
            Reviewed for drill listing
          </label>
        </>
      ),
    });
  }
  return (
    <div className="stack">
      {prompt && <Form prompt={prompt} close={() => ask(undefined)} />}
      {tab === "Shelters" ? (
        <div className="panel stack">
          <div className="between">
            <h2>Shelters</h2>
            <button className="btn" onClick={() => edit()}>
              Add drill shelter
            </button>
          </div>
          {shelters.data?.map((s) => (
            <div key={s.id} className="between">
              <b>
                {s.name} · {s.verified ? "Listed" : "Hidden"}
              </b>
              <button className="link" onClick={() => edit(s)}>
                Edit
              </button>
            </div>
          ))}
        </div>
      ) : tab === "Guidance" ? (
        <Guide />
      ) : (
        <section className="stack panel">
          <h2>{kind === "sources" ? "Local report analysis" : tab}</h2>
          {!data[kind]?.length && <Empty />}
          {data[kind]?.map((r) => {
            const a =
              kind === "members" && !["citizen", "admin"].includes(r.role)
                ? r.approved
                  ? "suspend"
                  : "approve"
                : kind === "jobs" && r.status === "failed"
                  ? "retry"
                  : kind === "feedback" && r.status !== "closed"
                    ? "close"
                    : kind === "sources"
                      ? r.status === "enabled"
                        ? "disable"
                        : "enable"
                      : null;
            return (
              <div key={r.id} className="between history">
                <div>
                  <b>
                    {[r.name, r.kind, r.role, r.action, r.target, r.status]
                      .filter(Boolean)
                      .join(" · ")}
                  </b>
                  {r.message && (
                    <p>
                      {r.message} · Research consent {r.consent ? "yes" : "no"}
                    </p>
                  )}
                  {kind === "jobs" && (
                    <p>
                      {r.attempts} attempts · {r.error || "No errors recorded"}
                    </p>
                  )}
                  {!!r.changes && <p>{JSON.stringify(r.changes)}</p>}
                  <small>
                    {kind === "members"
                      ? r.approved
                        ? "Active"
                        : "Suspended"
                      : stamp(r.created_at || r.updated_at)}
                  </small>
                </div>
                {a && (
                  <button
                    className="btn"
                    onClick={() =>
                      ask({
                        title: "Confirm " + a + " · " + (r.name || "#" + r.id),
                        path: "/admin/" + kind + "/" + r.id,
                        body: { action: a },
                      })
                    }
                  >
                    {a}
                  </button>
                )}
              </div>
            );
          })}
        </section>
      )}
      {kind === "sources" && <Sources />}
    </div>
  );
}
export function Workspace() {
  const { page } = useApp(),
    tabs =
      page === "admin"
        ? [
            "Members",
            "Sources",
            "Shelters",
            "Jobs",
            "Feedback",
            "Notifications",
            "Guidance",
            "Audit",
          ]
        : page === "ngo"
          ? ["Supplies"]
          : page === "operator"
            ? ["Incidents", "Supplies", "Drill alerts"]
            : ["Assignments", "Supplies"];
  const [tab, choose] = useState(tabs[0]);
  return (
    <>
      {tabs.length > 1 && (
        <div className="row">
          {tabs.map((x) => (
            <button
              key={x}
              className={"btn " + (x === tab ? "primary" : "")}
              onClick={() => choose(x)}
            >
              {x}
            </button>
          ))}
        </div>
      )}
      {page === "admin" ? (
        <Administration tab={tab} />
      ) : tab === "Supplies" ? (
        <Inventory />
      ) : tab === "Drill alerts" ? (
        <Publishing />
      ) : (
        <Reports />
      )}
    </>
  );
}
