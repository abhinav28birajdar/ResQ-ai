// Editorial review window for guidance only. Application windows are set by MahaDBT.
export function irrigationGuide(question: string, at: number) {
  const matches =
    /\bpmksy\b|micro[- ]irrigation|सूक्ष्म सिंचाई|सूक्ष्म सिंचन|per drop more crop/i.test(
      question,
    );
  const reviewed = Date.parse("2026-12-20T00:00:00+05:30");
  if (!matches || !(at >= reviewed && at < reviewed + 90 * 86400000))
    return null;
  return {
    source:
      "https://mahadbt.maharashtra.gov.in/Farmer/SchemeData/SchemeData?str=E9DDFA703C38E51AC7B56240D6D84F28",
    name: "PMKSY · Per Drop More Crop",
    reviewed: "20 Dec 2026",
  };
}
