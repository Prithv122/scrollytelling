// One chart state per .step of grid.html. Every number shown comes from d.facts.
export default function (d) {
  const F = (k) => d.facts[k].display;
  const V = (k) => d.facts[k].value;
  const S = (key, emphasis = "normal") => ({ key, label: d.series[key].label, values: d.series[key].values, emphasis });
  const Y = (domain, label = "TWh per month", format = "num") => ({ domain, label, format });
  const from = (n) => ({ domain: [`${V("year_last") - n}-01`, V("data_end")] });
  const st = (mode, series, y, description, extra = {}) => ({ mode, series, y, description, ...extra });

  return [
    st("lines", [S("total", "focus")], Y([0, 200]),
      `Monthly total generation in India, up to ${F("data_end")}. Annual generation rose from ${F("total_base_twh")} TWh in ${F("year_base")} to ${F("total_last_twh")} TWh in ${F("year_last")}.`),
    st("lines", [S("solar", "focus")], Y([0, 30]),
      `Monthly solar generation up to ${F("data_end")}. Annual output grew ${F("solar_mult")} between ${F("year_base")} and ${F("year_last")}. The record is ${F("solar_record_twh")} TWh in ${F("solar_record_month")}.`,
      { annotations: [{ x: V("solar_record_month"), y: V("solar_record_twh"), text: `Record: ${F("solar_record_twh")} TWh` }] }),
    st("lines", [S("coal", "focus"), S("solar"), S("total", "muted")], Y([0, 200]),
      `Monthly coal, solar and total generation. Coal rose from ${F("coal_base_twh")} to ${F("coal_last_twh")} TWh a year between ${F("year_base")} and ${F("year_last")}. Annual solar output grew by ${F("solar_add_twh")} TWh over that time, and coal by ${F("coal_add_twh")} TWh.`),
    st("lines", [S("coal", "focus")], Y([0, 140]),
      `Monthly coal generation since ${F("year_prev")}. Coal fell ${F("coal_yoy_pct")} in ${F("year_last")}, then ran ${F("ytd_coal_pct")} above a year earlier in ${F("ytd_label")} ${F("ytd_year")}.`,
      { x: from(1) }),
    st("share", [S("coal", "focus"), S("gas", "muted"), S("clean", "focus")], Y(undefined, "Share of generation", "pct"),
      `Share of generation. Coal fell from ${F("coal_share_base")} in ${F("year_base")} to ${F("coal_share_last")} in ${F("year_last")}; clean sources rose from ${F("clean_share_base")} to ${F("clean_share_last")}.`),
    st("lines", [S("hydro", "focus"), S("wind", "focus")], Y([0, 30]),
      `Monthly hydro and wind generation. Hydro peaks in ${F("hydro_peak_month")} at ${F("hydro_peak_twh")} TWh; wind peaks in ${F("wind_peak_month")} at ${F("wind_peak_twh")} TWh.`,
      { x: from(3), annotations: [
        { x: V("hydro_peak_month"), y: V("hydro_peak_twh"), text: "Hydro peak" },
        { x: V("wind_peak_month"), y: V("wind_peak_twh"), text: "Wind peak" }] }),
    st("lines", [S("total", "focus")], Y([0, 200]),
      `Monthly total generation. The data ends in ${F("data_end")}. Monthly totals cannot show the evening peak, which needs hourly data.`,
      { annotations: [{ x: V("data_end"), y: d.series.total.values.at(-1)[1], text: "Data ends" }] }),
  ];
}
