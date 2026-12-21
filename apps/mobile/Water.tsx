import React, { useRef, useState } from "react";
import { Alert, View } from "react-native";
import type { Weather } from "../web/app/feed-types";
import { defaults, project, type Measures } from "./harvest";
import { choices, input, ist, useRows, useSubmit, type Hub } from "./controls";

type MeasureKey = keyof typeof defaults;
type Request = Measures & { forecast: number[]; language: string };
type Projection = NonNullable<ReturnType<typeof project>>;
type Plan = {
  id: number;
  name: string;
  use: string;
  notes: string;
  catchment: string;
  measurements: Request;
  reminder?: string | null;
};
const strings = (v: Measures) =>
  Object.fromEntries(
    (Object.keys(defaults) as MeasureKey[]).map((k) => [k, String(v[k])]),
  ) as Record<MeasureKey, string>;
const empty = {
  ...strings({ ...defaults, shape: "measured" }),
  area: "",
  rain: "",
  fill: "",
  capacity: "",
};

export function reminderUTC(when: string) {
  if (!/^\d{4}-\d{2}-\d{2} [0-2]\d:[0-5]\d$/.test(when)) return null;
  const local = when.replace(" ", "T");
  const instant = Date.parse(local + ":00+05:30");
  if (
    !Number.isFinite(instant) ||
    instant <= Date.now() ||
    new Date(instant + 19800000).toISOString().slice(0, 16) !== local
  )
    return null;
  return new Date(instant).toISOString();
}
export function Water({
  hub: h,
  weather,
}: {
  hub: Hub;
  weather?: Weather | null;
}) {
  const { line, t, button } = h;
  const [values, change] = useState(empty),
    [shape, choose] = useState("measured");
  const [name, setName] = useState(""),
    [use, setUse] = useState("household"),
    [notes, setNotes] = useState(""),
    [catchment, setCatchment] = useState("");
  const [reminder, setReminder] = useState(""),
    [notice, say] = useState("");
  const [snapshot, save] = useState<{
    body: Request;
    result: Projection;
    checked: boolean;
    from?: string;
  }>();
  const revision = useRef(0);
  const citizen = h.auth?.user.role === "citizen";
  const plans = useRows<Plan[]>(h, citizen ? "/water/plans" : null);
  const submit = useSubmit(h);
  const fmt = (v: number) => String(Number(v.toFixed(2)));
  const shapeLabels = {
    measured: t("Measured tank", "मापी हुई टंकी", "मोजलेली टाकी"),
    rectangle: t("Rectangular", "आयताकार", "आयताकृती"),
    cylinder: t("Vertical cylinder", "बेलनाकार", "उभा दंडगोल"),
  };
  const labels: Record<MeasureKey, string> = {
    area: t("Area m²", "क्षेत्र m²", "क्षेत्रफळ m²"),
    rain: t("Rain mm", "बारिश mm", "पाऊस mm"),
    efficiency: t("Efficiency 0–1", "दक्षता 0–1", "कार्यक्षमता 0–1"),
    loss: t("Extra loss L", "अतिरिक्त हानि L", "अतिरिक्त घट L"),
    capacity: t("Capacity L", "क्षमता L", "क्षमता L"),
    fill: t("Fill L", "मौजूदा पानी L", "सध्याचा साठा L"),
    demand: t("Daily demand L", "दैनिक मांग L", "रोजची गरज L"),
    daily_loss: t("Daily loss L", "दैनिक हानि L", "दैनिक घट L"),
    reserve: t("Reserve L", "आरक्षित L", "राखीव L"),
    length: t("Length m", "लंबाई m", "लांबी m"),
    width:
      shape === "cylinder"
        ? t("Radius m", "त्रिज्या m", "त्रिज्या m")
        : t("Width m", "चौड़ाई m", "रुंदी m"),
    depth: t("Water depth m", "पानी की गहराई m", "पाण्याची खोली m"),
  };
  const uses: Record<string, string> = {
    household: t("Household", "घर", "घर"),
    farm: t("Farm", "खेत", "शेत"),
    community: t("Community", "समुदाय", "समुदाय"),
  };
  const invalid = t(
    "Check area, capacity, fill, reserve and units.",
    "क्षेत्र, क्षमता, भराव, आरक्षित पानी और इकाइयाँ जाँचें।",
    "क्षेत्र, क्षमता, साठा, राखीव पाणी व एकके तपासा.",
  );
  const visible = (k: MeasureKey) =>
    k === "capacity"
      ? shape === "measured"
      : k === "length"
        ? shape === "rectangle"
        : k === "width" || k === "depth"
          ? shape !== "measured"
          : true;
  function reset() {
    revision.current++;
    save(undefined);
    say("");
  }
  function calculate(includeForecast: boolean) {
    reset();
    const entries = Object.keys(defaults) as MeasureKey[];
    const numbers = Object.fromEntries(
      entries.map((k) => [
        k,
        visible(k)
          ? /^\d*\.?\d+$/.test(values[k].trim())
            ? Number(values[k])
            : NaN
          : 0,
      ]),
    ) as typeof defaults;
    const body: Request = {
      ...numbers,
      shape,
      language: h.lang,
      forecast:
        includeForecast && weather?.source.status === "fresh"
          ? weather.daily.slice(0, 7).map((d) => d.rain_mm)
          : [],
    };
    const result = project(body, body.forecast);
    if (!result) return say(invalid);
    const from =
      includeForecast && weather
        ? weather.source.name +
          " · " +
          ist(weather.source.observed_at || weather.time) +
          (weather.window === "UTC" ? " · 05:30 – 05:30 IST" : "")
        : undefined;
    save({ body, result, from, checked: false });
    // Calculate immediately even when offline. Only a matching response is
    // allowed to certify that the API has verified the same measurements.
    const seq = revision.current;
    void h
      .call<Projection>("/water/calculate", body)
      .then((server) => {
        if (seq !== revision.current) return;
        const fields = [
          "capacity",
          "gross",
          "collectable",
          "stored",
          "overflow",
          "spare",
          "total",
        ] as const;
        if (
          fields.some(
            (k) =>
              Math.abs(result[k] - server[k]) > 1e-8 ||
              !Number.isFinite(server[k]),
          )
        ) {
          save(undefined);
          say(
            t(
              "Different server result. Recheck values.",
              "सर्वर का परिणाम अलग है। माप जाँचें।",
              "सर्व्हरचे उत्तर वेगळे आहे. मापे तपासा.",
            ),
          );
          return;
        }
        save({ body, result, from, checked: true });
      })
      .catch(() => {});
  }
  function store() {
    const when = reminder.trim() ? reminderUTC(reminder.trim()) : null;
    if (!snapshot || !name.trim() || !catchment.trim())
      return say(
        t(
          "Enter a name and catchment.",
          "नाम और संग्रह का प्रकार लिखें।",
          "नाव व संकलनाचा प्रकार लिहा.",
        ),
      );
    if (reminder.trim() && !when)
      return say(
        t(
          "Use a future date and time in IST.",
          "भारतीय समय में भविष्य की तारीख और समय दें।",
          "भारतीय वेळेनुसार पुढील तारीख व वेळ द्या.",
        ),
      );
    submit<{ id: number }>(
      "/water/plans",
      {
        name: name.trim(),
        use,
        catchment: catchment.trim(),
        notes: notes.trim(),
        reminder: when,
        measurements: snapshot.body,
        confirmed: true,
      },
      (r) => {
        plans.reload();
        setName("");
        setReminder("");
        save(undefined);
        say(t("Plan saved", "योजना सहेजी", "योजना जतन केली") + " #" + r.id);
      },
    );
  }
  const r = snapshot?.result;
  return (
    <>
      <View style={h.card}>
        {line(
          t("Rainwater planner", "वर्षा जल योजना", "पावसाचे पाणी नियोजन"),
          true,
        )}
        {line(
          t(
            "1 mm over 1 m² gives 1 L before losses. Count first flush only once. Enter measured volume for sloped ponds.",
            "1 m² पर 1 mm वर्षा से हानि से पहले 1 L मिलता है। पहली धुलाई की हानि एक बार ही घटाएँ। ढलवाँ तालाब का मापा आयतन दें।",
            "1 m² वर 1 mm पावसानंतर घट होण्यापूर्वी 1 L मिळते. पहिल्या धुण्याची घट एकदाच वजा करा. उताराच्या तलावाचे मोजलेले घनफळ द्या.",
          ),
        )}
        {choices(h, shapeLabels, shape, (x) => {
          reset();
          choose(x);
        })}
        {(Object.keys(labels) as MeasureKey[]).filter(visible).map((k) =>
          input(
            h,
            labels[k],
            values[k],
            (text) => {
              reset();
              change({ ...values, [k]: text });
            },
            { numeric: true },
          ),
        )}
        {button(t("Calculate", "गणना करें", "गणना करा"), () => calculate(false))}
        {weather?.source.status === "fresh" &&
          weather.daily.length > 0 &&
          button(t("Add forecast scenarios", "पूर्वानुमान जोड़ें", "अंदाज जोडा"), () =>
            calculate(true),
          )}
      </View>
      {notice ? line(notice, true) : null}
      {r && snapshot && (
        <View style={h.card}>
          {line(
            snapshot.checked
              ? t(
                  "API checked estimate",
                  "सर्वर से जाँचा अनुमान",
                  "सर्व्हरवर तपासलेला अंदाज",
                )
              : t(
                  "Device estimate · reconnect to save",
                  "फ़ोन पर अनुमान · सहेजने के लिए जुड़ें",
                  "फोनवरील अंदाज · जतन करण्यासाठी जोडणी करा",
                ),
            true,
          )}
          {line(t("Gross", "कुल", "एकूण") + " " + fmt(r.gross) + " L")}
          {line(
            t("Collectable", "संग्रह योग्य", "संकलनयोग्य") +
              " " +
              fmt(r.collectable) +
              " L",
          )}
          {line(
            t("Free space", "खाली जगह", "रिकामी जागा") +
              " " +
              fmt(r.spare) +
              " L",
          )}
          {line(t("Added", "संग्रहित", "साठवले") + " " + fmt(r.stored) + " L")}
          {line(
            t("Overflow", "बहाव", "ओसंडले") + " " + fmt(r.overflow) + " L",
            true,
          )}
          {line(
            t("Final fill", "अंतिम जल", "अंतिम साठा") +
              " " +
              fmt(r.total) +
              " / " +
              fmt(r.capacity) +
              " L",
          )}
          {line(
            r.days === null
              ? t(
                  "Days unavailable at zero demand.",
                  "शून्य मांग पर दिनों का अनुमान उपलब्ध नहीं।",
                  "शून्य मागणी असल्यास दिवस मोजता येत नाहीत.",
                )
              : t("Days of cover", "पानी के दिन", "पुरेल इतके दिवस") +
                  " " +
                  fmt(r.days),
          )}
          {line(
            t(
              "Low, typical and high rain · added water",
              "कम, सामान्य और अधिक वर्षा · संग्रह",
              "कमी, सामान्य आणि जास्त पाऊस · साठा",
            ),
            true,
          )}
          {r.scenarios.map((s, i) => (
            <View key={i}>
              {line(fmt(s.rain) + " mm → " + fmt(s.stored) + " L")}
            </View>
          ))}
          {snapshot.from && line(snapshot.from)}
          {r.daily.map((day, i) => (
            <View key={i}>
              {line(
                t("Forecast day", "अनुमान दिन", "अंदाज दिवस") +
                  " " +
                  (i + 1) +
                  " · " +
                  t("Closing", "शेष", "शिल्लक") +
                  " " +
                  fmt(day.closing) +
                  " L · " +
                  t("Unmet", "कमी", "तूट") +
                  " " +
                  fmt(day.shortfall) +
                  " L",
              )}
            </View>
          ))}
          {citizen ? (
            <>
              {choices(h, uses, use, setUse)}
              {input(
                h,
                t("Plan name", "योजना का नाम", "योजनेचे नाव"),
                name,
                setName,
              )}
              {input(
                h,
                t("Catchment type", "संग्रह का प्रकार", "संकलनाचा प्रकार"),
                catchment,
                setCatchment,
              )}
              {input(
                h,
                t(
                  "Farm, crop or water source notes",
                  "खेत, फसल या जल स्रोत",
                  "शेत, पीक किंवा जलस्रोत",
                ),
                notes,
                setNotes,
                { multi: true, limit: 1200 },
              )}
              {line(
                t(
                  "Optional tank check. Leave blank for no reminder. Saved to your account.",
                  "वैकल्पिक टंकी जाँच। रिमाइंडर न चाहिए तो खाली छोड़ें। खाते में सहेजा जाएगा।",
                  "ऐच्छिक टाकी तपासणी. आठवण नको असल्यास रिकामे ठेवा. खात्यात जतन होईल.",
                ),
              )}
              {input(
                h,
                t("Reminder", "याद दिलाएँ", "आठवण") + " · YYYY-MM-DD HH:mm IST",
                reminder,
                setReminder,
              )}
              {button(
                t(
                  "Confirm and save plan",
                  "पुष्टि और योजना सहेजें",
                  "पुष्टी करा आणि योजना जतन करा",
                ),
                store,
              )}
            </>
          ) : (
            line(
              t(
                "A resident account is required to save.",
                "सहेजने के लिए निवासी खाता चाहिए।",
                "जतन करण्यासाठी रहिवासी खाते आवश्यक आहे.",
              ),
            )
          )}
        </View>
      )}
      {citizen && (
        <View style={h.card}>
          {line(t("My plans", "मेरी योजनाएँ", "माझ्या योजना"), true)}
          {plans.status}
          {plans.data?.length === 0 &&
            line(t("No saved plans.", "कोई योजना नहीं।", "योजना नाही."))}
          {plans.data?.map((p) => (
            <View key={p.id} style={{ gap: 8 }}>
              {line("#" + p.id + " · " + p.name + " · " + uses[p.use], true)}
              {line([p.catchment, p.notes].filter(Boolean).join(" · "))}
              {p.reminder &&
                line(
                  t("Tank check", "टंकी जाँच", "टाकी तपासणी") +
                    " · " +
                    ist(p.reminder),
                )}
              {button(
                t("Use measurements", "माप लें", "मापे वापरा") + " #" + p.id,
                () => {
                  reset();
                  change(strings(p.measurements));
                  choose(p.measurements.shape);
                  setUse(p.use);
                  setCatchment(p.catchment);
                  setNotes(p.notes);
                  setName("");
                  setReminder("");
                  h.tell(
                    t(
                      "Measurements loaded. Calculate above.",
                      "माप लोड हुए। ऊपर गणना करें।",
                      "मापे भरली. वर गणना करा.",
                    ),
                  );
                },
              )}
              {button(
                t("Remove plan", "योजना हटाएँ", "योजना काढा") + " #" + p.id,
                () =>
                  Alert.alert(
                    t(
                      "Remove plan and reminder?",
                      "योजना और रिमाइंडर हटाएँ?",
                      "योजना व आठवण काढायची?",
                    ),
                    p.name,
                    [
                      {
                        text: t("Cancel", "रद्द करें", "रद्द करा"),
                        style: "cancel",
                      },
                      {
                        text: t("Remove", "हटाएँ", "काढा"),
                        style: "destructive",
                        onPress: () =>
                          void h.run(async () => {
                            await h.call(
                              "/water/plans/" + p.id,
                              undefined,
                              undefined,
                              "DELETE",
                            );
                            plans.reload();
                          }),
                      },
                    ],
                  ),
              )}
            </View>
          ))}
        </View>
      )}
    </>
  );
}
