"use client";
import { useState } from "react";
import { defaults, project } from "./harvest";

export function RainChat({ text, lang }: { text: string; lang: string }) {
  const locale = /पावसा|साठव|शेत|टाकी/.test(text)
    ? "mr"
    : /बारिश|मेरे|खेत|कैसे/.test(text)
      ? "hi"
      : lang;
  const t = (en: string, hi: string, mr: string) =>
    locale === "mr" ? mr : locale === "hi" ? hi : en;
  const [values, set] = useState(defaults);
  const [ready, show] = useState(false);
  const answer = project({ ...values, shape: "measured" });
  const labels = {
    area: t("Roof area", "छत का क्षेत्रफल", "छताचे क्षेत्रफळ") + " (m²)",
    rain: t("Rain", "बारिश", "पाऊस") + " (mm)",
    efficiency: t("Efficiency", "दक्षता", "कार्यक्षमता") + " (0–1)",
    loss: t("Extra loss", "अतिरिक्त नुकसान", "अतिरिक्त घट") + " (L)",
    capacity: t("Tank capacity", "टैंक क्षमता", "टाकीची क्षमता") + " (L)",
    fill: t("Current fill", "मौजूदा पानी", "सध्याचा साठा") + " (L)",
  };
  const fmt = (n: number) =>
    n.toLocaleString(locale + "-IN", { maximumFractionDigits: 2 }) + " L";
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        show(true);
      }}
    >
      <strong>
        {t(
          "How large is the catchment and how much room is in the tank?",
          "संग्रह क्षेत्र कितना है और टैंक में कितनी जगह खाली है?",
          "संकलन क्षेत्र किती आहे आणि टाकीत किती जागा आहे?",
        )}
      </strong>
      <small>
        {t(
          "Replace the example values. This calculation stays on your device.",
          "उदाहरण की जगह अपने माप भरें। गणना निजी है।",
          "उदाहरणाऐवजी तुमची मापे भरा. गणना खाजगी आहे.",
        )}
      </small>
      <div className="hub-fields">
        {(Object.keys(labels) as (keyof typeof labels)[]).map((k) => (
          <label key={k}>
            {labels[k]}
            <input
              type="number"
              required
              min="0"
              max={k === "efficiency" ? 1 : 1e10}
              step="any"
              value={Number.isNaN(values[k]) ? "" : values[k]}
              onChange={(e) => {
                show(false);
                set({ ...values, [k]: e.target.valueAsNumber });
              }}
            />
          </label>
        ))}
      </div>
      <button className="btn">
        {t("Calculate here", "यहाँ गणना करें", "इथे गणना करा")}
      </button>
      {ready && (
        <div role="status">
          {answer ? (
            <>
              <p>
                {t("Gross", "कुल", "एकूण")} {fmt(answer.gross)} ·{" "}
                {t("Collectable", "संग्रह योग्य", "संकलनयोग्य")}{" "}
                {fmt(answer.collectable)}
              </p>
              <p>
                {t("Fits in tank", "टैंक में आएगा", "टाकीत मावेल")}{" "}
                {fmt(answer.stored)} ·{" "}
                {t(
                  "Overflow beyond free space",
                  "खाली जगह से अधिक पानी",
                  "जागेपेक्षा जास्त पाणी",
                )}{" "}
                {fmt(answer.overflow)}
              </p>
              <small>
                {t(
                  "Area × rain × efficiency − extra loss. Count the first flush once.",
                  "क्षेत्र × बारिश × दक्षता − नुकसान। पहली धुलाई एक बार गिनें।",
                  "क्षेत्र × पाऊस × कार्यक्षमता − घट. पहिली धुवाई एकदाच वजा करा.",
                )}
              </small>
            </>
          ) : (
            t(
              "Check the area, fill and capacity.",
              "क्षेत्र, भराव और क्षमता जाँचें।",
              "क्षेत्र, साठा आणि क्षमता तपासा.",
            )
          )}
        </div>
      )}
      <a href="https://epubs.icar.org.in/index.php/IndFarm/article/view/163880">
        ICAR ·{" "}
        {t("Rainwater management", "वर्षा जल प्रबंधन", "पावसाचे पाणी व्यवस्थापन")} ↗
      </a>
    </form>
  );
}
