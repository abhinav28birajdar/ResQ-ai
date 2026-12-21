import React, { useState } from "react";
import { View } from "react-native";
import {
  choices,
  input,
  ist,
  labels,
  regions,
  useRows,
  useSubmit,
  type Hub,
} from "./controls";
import { defaults, project } from "./harvest";

type Thread = {
  id: number;
  status: string;
  region: string;
  team_listed: boolean;
  posts: {
    id: number;
    body: string;
    mine: boolean;
    created_at: string;
    read: boolean;
  }[];
};
type Props = {
  hub: Hub;
  queue: (path: string, body: Record<string, unknown>) => void;
  water: () => void;
};
export function District({ hub: h, queue, water }: Props) {
  const { t, button, line } = h;
  const [draft, write] = useState("");
  const [review, show] = useState(false);
  const [reply, select] = useState<Thread | null>(null);
  const [region, area] = useState(h.region);
  const [category, topic] = useState("message");
  const history = useRows<Thread[]>(h, "/threads", 15000);
  const submit = useSubmit(h);
  const unknown = t("District unknown", "जिला अज्ञात", "जिल्हा अज्ञात");
  const kinds = {
    message: t("Message", "संदेश", "संदेश"),
    road: t("Road", "सड़क", "रस्ता"),
    water: t("Water supply", "जल आपूर्ति", "पाणीपुरवठा"),
    irrigation: t("Irrigation", "सिंचाई", "सिंचन"),
    shelter: t("Shelter", "आश्रय", "निवारा"),
    facility: t("Facility", "सुविधा", "सुविधा"),
  };
  const content = draft.trim();
  const rain = /harvest|rain.?water|वर्षा|बारिश|पाऊस|पावसा/i.test(content);
  const example = project({ ...defaults, shape: "measured" });
  return (
    <>
      <View style={h.card}>
        {line(t("District help", "जिला सहायता", "जिल्हा मदत"), true)}
        {line(
          t(
            "Exercise inbox only. Nothing is shared until you confirm. Do not include private details.",
            "केवल अभ्यास। पुष्टि से पहले कुछ साझा नहीं होता। निजी जानकारी न दें।",
            "फक्त सराव. पुष्टीपूर्वी काहीही पाठवले जात नाही. खाजगी माहिती देऊ नका.",
          ),
        )}
        {reply ? (
          <>
            {line("#" + reply.id + " · " + reply.region)}
            {button(t("New message", "नया संदेश", "नवीन संदेश"), () => {
              select(null);
              show(false);
              write("");
            })}
          </>
        ) : (
          !review && (
            <>
              {choices(
                h,
                { ...labels(regions), unmapped: unknown },
                region,
                area,
              )}
              {choices(h, kinds, category, topic)}
            </>
          )
        )}
        {review ? (
          <>
            {line(
              reply
                ? "#" + reply.id
                : (region === "unmapped" ? unknown : region) +
                    " · " +
                    kinds[category as keyof typeof kinds],
              true,
            )}
            {line(content)}
            {line(
              !reply && region === "unmapped"
                ? t(
                    "An administrator must find a district. No team assigned.",
                    "प्रशासक जिला तय करेगा। कोई टीम नियुक्त नहीं।",
                    "प्रशासक जिल्हा ठरवेल. पथक नेमलेले नाही.",
                  )
                : t(
                    "Visible to this exercise team and authorized reviewers.",
                    "अभ्यास टीम और अधिकृत समीक्षक देख सकेंगे।",
                    "सराव पथक आणि अधिकृत परीक्षक पाहू शकतील.",
                  ),
            )}
            {button(t("Edit draft", "संपादित करें", "मजकूर बदला"), () =>
              show(false),
            )}
            {button(
              t("Confirm and send", "पुष्टि कर भेजें", "पुष्टी करून पाठवा"),
              () => {
                if (!h.signedIn() || !content) return;
                queue(reply ? "/threads/" + reply.id + "/posts" : "/threads", {
                  text: content,
                  language: h.lang,
                  confirmed: true,
                  ...(reply ? {} : { region, category }),
                });
              },
            )}
          </>
        ) : (
          <>
            {input(
              h,
              t("Private draft", "निजी मसौदा", "खाजगी मसुदा"),
              draft,
              write,
              { multi: true, limit: 2400 },
            )}
            {rain && example && (
              <>
                {line(
                  t(
                    "Example only · 100 m², 25 mm rain, 80% efficiency, 1,500 L free",
                    "उदाहरण · 100 m², 25 mm वर्षा, 80% दक्षता, 1,500 L खाली",
                    "उदाहरण · 100 m², 25 mm पाऊस, 80% कार्यक्षमता, 1,500 L रिकामे",
                  ),
                )}
                {line(
                  t("Overflow", "अतिप्रवाह", "ओसंडलेले पाणी") +
                    " " +
                    example.overflow +
                    " L",
                )}
                {button(
                  t(
                    "Open calculator and leave draft",
                    "मसौदा छोड़कर गणना करें",
                    "मसुदा सोडून गणना करा",
                  ),
                  water,
                )}
              </>
            )}
            {content.length > 0 &&
              button(
                t("Review before sharing", "भेजने से पहले जाँचें", "पाठवण्याआधी तपासा"),
                () => show(true),
              )}
          </>
        )}
      </View>
      <View style={h.card}>
        {button(
          t("Refresh messages", "संदेश अपडेट करें", "संदेश तपासा"),
          history.reload,
        )}
        {history.status}
        {history.data?.length === 0 &&
          line(
            t(
              "No messages received yet.",
              "अभी कोई संदेश नहीं।",
              "अजून संदेश नाहीत.",
            ),
          )}
      </View>
      {history.data?.map((c) => (
        <View style={h.card} key={c.id}>
          {line(
            "#" +
              c.id +
              " · " +
              (c.status === "unmapped" ? unknown : c.region) +
              " · " +
              c.status,
            true,
          )}
          {!c.team_listed &&
            line(
              t(
                "No district team listed.",
                "कोई जिला टीम सूचीबद्ध नहीं।",
                "जिल्हा पथकाची नोंद नाही.",
              ),
            )}
          {c.posts.map((p) => (
            <View style={{ gap: 6 }} key={p.id}>
              {line(
                (p.mine ? t("You", "आप", "तुम्ही") : t("Team", "टीम", "पथक")) +
                  " · " +
                  ist(p.created_at),
              )}
              {line(p.body, true)}
              {p.mine && p.read && line(t("Read", "पढ़ा गया", "वाचले"))}
            </View>
          ))}
          {c.posts.some((p) => !p.mine && !p.read) &&
            button(t("Mark read", "पढ़ा चिह्नित करें", "वाचले म्हणून नोंदवा"), () =>
              submit("/threads/" + c.id + "/read", {}, history.reload),
            )}
          {!content &&
            !review &&
            button(t("Reply", "जवाब", "उत्तर") + " #" + c.id, () => select(c))}
        </View>
      ))}
    </>
  );
}
