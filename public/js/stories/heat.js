// One chart state per .step of heat.html; numbers come from d.facts, missing keys are skipped.
export default function (d) {
  const F = (k) => d.facts[k]?.display ?? "";
  const cities = Object.keys(d.series).filter((k) => /_35$/.test(k)).map((k) => k.slice(0, -3));
  const name = (c) => d.series[c + "_35"].label.split(" ")[0];
  const S = (key, emphasis = "normal", label = d.series[key]?.label) =>
    d.series[key] && { key, label, values: d.series[key].values, emphasis };
  const all = (suffix, lead) => cities.map((c) => S(c + suffix, c === lead ? "focus" : "normal", name(c)));
  const Y = (label = "Days a year", format = "int", zero = true) => ({ label, format, zero });
  const dom = (ss, zero) => {
    const v = ss.flatMap((s) => s.values.map((p) => p[1])).filter((n) => n != null);
    if (!v.length) return [0, 1];
    const step = zero ? 10 : 2;
    return [zero ? 0 : Math.floor(Math.min(...v)) - 1, Math.ceil((Math.max(...v) * 1.05) / step) * step];
  };
  const st = (list, y, description, extra = {}) => {
    const series = list.filter(Boolean);
    const { zero, ...rest } = y;
    return { mode: "lines", series, y: { ...rest, domain: dom(series, zero) }, description, ...extra };
  };
  const [t35, t40] = [F("thr_35"), F("thr_40")];
  const peak = d.facts.delhi_40_max;

  const s = [
    st([S("delhi_40", "focus")], Y(),
      `Delhi, days a year at or above ${t40}. The average is ${F("delhi_40_mean")}; the most in one year was ${F("delhi_40_max")} in ${F("delhi_40_max_year")}, the fewest ${F("delhi_40_min")} in ${F("delhi_40_min_year")}.`,
      { annotations: peak ? [{ x: String(d.facts.delhi_40_max_year.value), y: peak.value, text: `Most: ${F("delhi_40_max")}` }] : [] }),
    st(all("_40", "delhi"), Y(),
      `Days a year at or above ${t40} in ${F("n_cities")} cities. Yearly averages: Nagpur ${F("nagpur_40_mean")}, Ahmedabad ${F("ahmedabad_40_mean")}, Delhi ${F("delhi_40_mean")}, Hyderabad ${F("hyderabad_40_mean")}. ${F("zero_40_cities")} never reach it.`),
    st(all("_35", "delhi"), Y(),
      `Days a year at or above ${t35} in ${F("n_cities")} cities. ${F("max_35_city")} has the most, ${F("max_35_mean")} a year on average; ${F("min_35_city")} the fewest, ${F("min_35_mean")}.`),
    st([S("delhi_35", "muted", "Delhi, all year"), S("delhi_35_aprjun", "focus", "April to June"), S("delhi_35_rest", "normal", "Other months")], Y(),
      `Delhi, days a year at or above ${t35}, split into April to June and the rest of the year. ${F("delhi_35_aprjun_share")} fall between April and June; the peak month is ${F("delhi_35_peak_month")}.`),
    st(all("_tmax_pre", "nagpur"), Y("Mean daily high, March to May (°C)", "num", false),
      `Mean daily high from March to May, by year, in ${F("n_cities")} cities. ${F("pre_monsoon_first")} is hottest at ${F("pre_monsoon_first_c")}, then ${F("pre_monsoon_second")} at ${F("pre_monsoon_second_c")}.`),
    st([S("delhi_40", "focus", "Delhi ≥ " + t40), S("delhi_40_trend", "focus", "Trend " + t40), S("delhi_35", "normal", "Delhi ≥ " + t35), S("delhi_35_trend", "normal", "Trend " + t35)], Y(),
      `Delhi, days a year at or above ${t40} and ${t35}, with fitted trend lines. At ${t40}: ${F("delhi_40_slope")} days per decade, interval ${F("delhi_40_ci")}, ${F("delhi_40_verdict")}. At ${t35}: ${F("delhi_35_slope")}, interval ${F("delhi_35_ci")}, ${F("delhi_35_verdict")}.`),
    st(all("_35_trend", "delhi"), Y(),
      `Fitted trend lines for days a year at or above ${t35}, ${F("n_cities")} cities. Of ${F("n_tested")} testable series, ${F("n_rise")} show a clear rise, ${F("n_fall")} a fall and ${F("n_none")} no clear change.`),
    st([S("delhi_35", "focus", "Delhi"), S("chennai_35", "focus", "Chennai")], Y(),
      `Days a year at or above ${t35} in Delhi (average ${F("delhi_35_mean")}) and Chennai (${F("chennai_35_mean")}). Both are reanalysis on a grid of about ${F("grid_km")}; neither counts humidity.`),
    st([S("delhi_40", "focus", "Delhi ≥ " + t40), S("delhi_40_trend", "muted", "Trend " + t40)], Y(),
      `Delhi, days a year at or above ${t40}, with its trend line. Station records and a humidity measure would test the model.`),
  ];
  // The method-sensitivity step reuses the trend chart of the step before it.
  s.splice(7, 0, { ...s[6], description: `Same trend lines. An independent-years interval calls ${F("sen_n_rise")} rises and ${F("sen_n_fall")} falls.` });
  return s;
}
