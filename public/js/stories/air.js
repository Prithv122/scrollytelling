// One chart state per .step of air.html. Every number shown comes from d.facts.
export default function (d) {
  const F = (k) => d.facts[k].display;
  const V = (k) => d.facts[k].value;
  const S = (key, emphasis = "normal") => ({ key, label: d.series[key].label, values: d.series[key].values, emphasis });
  const at = (key, ym) => d.series[key].values.find((p) => p[0] === ym)?.[1] ?? null;
  const note = (x, y, text) => (y == null ? [] : [{ x, y, text }]);
  const Y = { domain: [0, 320], label: d.series.delhi.unit, format: "num" };
  const st = (series, description, extra = {}) => ({ mode: "lines", series, y: Y, description, ...extra });
  const winter = (k, what) => note(`${V(`winter_${k}_year`)}-12`, V(`winter_${k}`), `${what} winter average: ${F(`winter_${k}`)}`);
  const recent = { domain: [`${+V("data_end").slice(0, 4) - V("recent_years")}-01`, V("data_end")] };
  const H = F("hours_per_day");
  const all = (delhi, kol, mum, other) => [
    S("delhi", delhi), S("kolkata", kol), S("mumbai", mum), S("chennai", other), S("hyderabad", other),
  ];

  return [
    st([S("delhi", "focus")],
      `Delhi's monthly average PM2.5 from ${F("data_start")} to ${F("data_end")}: a tall peak every winter and a trough every monsoon.`),
    st([S("delhi", "focus")],
      `Delhi's highest month is ${F("delhi_peak_month")} at ${F("delhi_peak_value")}. November averages ${F("delhi_nov_avg")}, December ${F("delhi_dec_avg")}, January ${F("delhi_jan_avg")}.`,
      { annotations: note(V("delhi_peak_month"), V("delhi_peak_value"), `Peak: ${F("delhi_peak_value")}`) }),
    st([S("delhi", "focus")],
      `The last ${F("recent_years")} years of Delhi's monthly average. August averages ${F("delhi_aug_avg")}; winter is ${F("winter_vs_monsoon")} the monsoon.`,
      { x: recent }),
    st([S("delhi", "focus")],
      `Delhi's monthly average, with the levels of the daily standards, ${F("naaqs_24h")} for India and ${F("who_24h")} for the WHO, drawn for scale: a monthly average is not a daily reading. Counted by day, ${F("days_over_naaqs_delhi")} of ${F("days_valid_delhi")} days were above India's standard.`,
      { rules: [{ y: V("naaqs_24h"), text: `Level of India's ${H}-hour standard: ${F("naaqs_24h")}` }, { y: V("who_24h"), text: `Level of the WHO's ${H}-hour guideline: ${F("who_24h")}` }] }),
    st(all("focus", "normal", "normal", "normal"),
      `Monthly PM2.5 at ${F("cities_n")} monitors. In a typical December Delhi is ${F("dec_delhi")}, Kolkata ${F("dec_kolkata")}, Mumbai ${F("dec_mumbai")}, Hyderabad ${F("dec_hyderabad")}, Chennai ${F("dec_chennai")}.`),
    st(all("normal", "focus", "focus", "muted"),
      `Kolkata is the highest of the ${F("cities_n")} in ${F("kolkata_top_months")} months; Mumbai runs ${F("dec_mumbai")} in December and ${F("aug_mumbai")} in August.`),
    st([S("delhi", "focus")],
      `Delhi's yearly average was highest in ${F("delhi_annual_high_year")} at ${F("delhi_annual_high")}, then stayed between ${F("delhi_annual_band_min")} and ${F("delhi_annual_band_max")} with no steady direction. The ${F("winters_n")} complete winters (November to January) range from ${F("winter_low")} to ${F("winter_high")}.`,
      { annotations: [...winter("low", "Lowest"), ...winter("high", "Highest")] }),
    st(all("normal", "normal", "normal", "normal"),
      `All ${F("cities_n")} monitors, with gaps where under ${F("month_min_share")} of the hours were valid. Mumbai's last average is ${F("mumbai_last_month")}, Kolkata's ${F("kolkata_last_month")}. One monitor per city, and a short record is not a trend.`,
      { annotations: note(V("mumbai_last_month"), at("mumbai", V("mumbai_last_month")), "Mumbai data end") }),
  ];
}
