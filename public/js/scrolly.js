// Scroll-driven steps: the step crossing a trigger line becomes active. Steps are focusable;
// arrow and page keys move between them, and focusing one activates it.

/** createScrolly({ steps, onStep(index, el), offset = 0.5 }) -> { destroy() }; offset is the trigger line as a viewport fraction. */
export function createScrolly({ steps, onStep, offset = 0.5 }) {
  const list = Array.from(steps);
  let current = -1;

  function activate(i) {
    if (i < 0 || i === current) return;
    list[current]?.classList.remove("is-active");
    current = i;
    list[i].classList.add("is-active");
    if (onStep) onStep(i, list[i]);
  }

  function go(i) {
    const still = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    list[i].focus({ preventScroll: true });
    list[i].scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
  }

  const listeners = list.map((el, i) => {
    if (!el.hasAttribute("tabindex")) el.tabIndex = 0;
    const onFocus = () => activate(i);
    const onKey = (ev) => {
      if (ev.target !== el || ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
      const d = /^(ArrowDown|PageDown)$/.test(ev.key) ? 1 : /^(ArrowUp|PageUp)$/.test(ev.key) ? -1 : 0;
      if (!d || i + d < 0 || i + d >= list.length) return;
      ev.preventDefault();
      go(i + d);
    };
    el.addEventListener("focus", onFocus);
    el.addEventListener("keydown", onKey);
    return [el, onFocus, onKey];
  });

  // Choose the first step synchronously so a reload mid-page does not flash step one.
  const line = (globalThis.innerHeight || 0) * offset;
  let first = list.findIndex((el) => {
    const r = el.getBoundingClientRect();
    return r.top <= line && r.bottom >= line;
  });
  if (first < 0) {
    first = 0;
    list.forEach((el, i) => el.getBoundingClientRect().top <= line && (first = i));
  }
  activate(first);

  const io =
    typeof IntersectionObserver === "function" &&
    new IntersectionObserver((entries) => entries.forEach((e) => e.isIntersecting && activate(list.indexOf(e.target))), {
      rootMargin: `-${(offset * 100).toFixed(2)}% 0px -${((1 - offset) * 100).toFixed(2)}% 0px`,
    });
  if (io) list.forEach((el) => io.observe(el));

  return {
    destroy() {
      if (io) io.disconnect();
      for (const [el, f, k] of listeners) {
        el.removeEventListener("focus", f);
        el.removeEventListener("keydown", k);
      }
      list[current]?.classList.remove("is-active");
      current = -1;
    },
  };
}
