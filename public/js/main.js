// Story bootstrap: data + story module -> chart states -> scroller. Does nothing without data-story.
import { createChart } from "./chart/index.js";
import { createScrolly } from "./scrolly.js";

const id = document.body.dataset.story;
if (id) boot(id);

async function boot(story) {
  const holder = document.getElementById("chart");
  if (!holder) return;
  try {
    if (!/^[\w-]+$/.test(story)) throw new Error("Invalid story id: " + story);
    const [data, mod] = await Promise.all([
      fetch(`data/${story}.json`).then((r) => {
        if (!r.ok) throw new Error(`data/${story}.json: HTTP ${r.status}`);
        return r.json();
      }),
      import(`./stories/${story}.js`),
    ]);
    const states = mod.default(data);
    if (!Array.isArray(states) || !states.length) throw new Error("Story module returned no states");
    const steps = Array.from(document.querySelectorAll(".scrolly__steps .step"));
    if (steps.length !== states.length) console.warn(`${story}: ${steps.length} steps, ${states.length} chart states`);

    const chart = createChart(holder, {
      xType: data.x,
      height: () => Math.min(560, Math.max(240, holder.clientHeight - 64)),
    });
    const onStep = (i) => {
      try {
        chart.update(states[Math.min(i, states.length - 1)], { duration: 700 });
      } catch (err) {
        console.error(err);
      }
    };
    if (!steps.length) return onStep(0);

    // On narrow screens the chart sits on top, so the trigger line moves below it.
    const narrow = matchMedia("(max-width: 800px)");
    let scroller;
    const start = () => {
      scroller?.destroy();
      scroller = createScrolly({ steps, onStep, offset: narrow.matches ? 0.8 : 0.5 });
    };
    narrow.addEventListener?.("change", start);
    start();
  } catch (err) {
    console.error(err);
    const p = document.createElement("p");
    p.className = "chart-error";
    p.textContent = "The chart could not be loaded. The text still tells the story; reloading the page may help.";
    holder.replaceChildren(p);
  }
}
