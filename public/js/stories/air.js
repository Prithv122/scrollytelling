// One chart state per .step of air.html. Every number shown comes from d.facts.
export default function (d) {
  const F = (k) => d.facts[k].display;
  const V = (k) => d.facts[k].value;
  const S = (key, emphasis = "normal") => ({ key, label: d.series[key].label, values: d.series[key].values, emphasis });
  const at = (key, ym) => d.series[key].values.find((p) => p[0] === ym)[1];
  const Y = { domain: [0, 320], label: d.series.delhi.unit, format: "num" };
  const st = (series, description, extra = {}) => ({ mode: "lines", series, y: Y, description, ...extra });
  const winter = (y) => ({ x: `${y}-12`, y: at("delhi", `${y}-12`) });
  const recent = { domain: [`${+V("data_end").slice(0, 4) - 3}-01`, V("data_end")] };
  const all = (delhi, kol, mum, other) => [
    S("delhi", delhi), S("kolkata", kol), S("mumbai", mum), S("chennai", other), S("hyderabad", other),
  ];

  return [
    st([S("delhi", "focus")],
      `Delhi's monthly average PM2.5 from ${F("data_start")} to ${F("data_end")}: a tall peak every winter and a trough every monsoon.`),
    st([S("delhi", "focus")],
      `Delhi's highest month is ${F("delhi_peak_month")} at ${F("delhi_peak_value")}. November averages ${F("delhi_nov_avg")}, December ${F("delhi_dec_avg")}, January ${F("delhi_jan_avg")}.`,
      { annotations: [{ x: V("delhi_peak_month"), y: V("delhi_peak_value"), text: `Peak: ${F("delhi_peak_value")}` }] }),
    st([S("delhi", "focus")],
      `The last three years of Delhi's monthly average. August averages ${F("delhi_aug_avg")}; winter is ${F("winter_vs_monsoon")} the monsoon.`,
      { x: recent }),
    st([S("delhi", "focus")],
      `Delhi's monthly average against the daily limits of ${F("naaqs_24h")} (India) and ${F("who_24h")} (WHO). It is above India's limit in ${F("delhi_months_over_naaqs24")} of ${F("delhi_months")} months.`,
      { rules: [{ y: V("naaqs_24h"), text: `India daily limit ${F("naaqs_24h")}` }, { y: V("who_24h"), text: `WHO daily guideline ${F("who_24h")}` }] }),
    st(all("focus", "normal", "normal", "normal"),
      `Monthly PM2.5 at five monitors. In a typical December Delhi is ${F("dec_delhi")}, Kolkata ${F("dec_kolkata")}, Mumbai ${F("dec_mumbai")}, Hyderabad ${F("dec_hyderabad")}, Chennai ${F("dec_chennai")}.`),
    st(all("normal", "focus", "focus", "muted"),
      `Kolkata is the highest of the five in ${F("kolkata_top_months")} months; Mumbai runs ${F("dec_mumbai")} in December and ${F("aug_mumbai")} in August.`),
    st([S("delhi", "focus")],
      `Delhi's winters barely move. The ${F("winters_n")} complete winters range from ${F("winter_low")} to ${F("winter_high")}; the yearly average fell from ${F("delhi_annual_first")} in ${F("delhi_annual_first_year")} to ${F("delhi_annual_last")} in ${F("delhi_annual_last_year")}.`,
      { annotations: [{ ...winter(V("winter_low_year")), text: `Mildest winter: ${F("winter_low")}` }, { ...winter(V("winter_high_year")), text: `Worst winter: ${F("winter_high")}` }] }),
    st(all("normal", "normal", "normal", "normal"),
      `All five monitors, with gaps where under half the hours were valid. Mumbai and Kolkata have no averages after ${F("mk_last_month")}. One monitor per city, and a short record is not a trend.`,
      { annotations: [{ x: V("mk_last_month"), y: at("mumbai", V("mk_last_month")), text: "Mumbai data end" }] }),
  ];
}
