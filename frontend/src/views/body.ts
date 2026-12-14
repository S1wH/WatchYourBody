import { emptyState, viewHead } from "../ui/components.js";
import { h } from "../core/dom.js";
import { clamp, formatMetric, formatNumber, share } from "../core/format.js";
import { icons } from "../ui/icons.js";
import type { AppContext, BodyMode, SegmentValue, Segments, Sex } from "../core/types.js";

const REGION_LABELS: Record<string, string> = {
  left_arm: "Левая рука",
  right_arm: "Правая рука",
  torso: "Туловище",
  left_leg: "Левая нога",
  right_leg: "Правая нога",
};

const REGION_ORDER = ["left_arm", "right_arm", "torso", "left_leg", "right_leg"];

type Anchor = "start" | "middle" | "end";
type StatusKey = "low" | "normal" | "high";

let bodyMode: BodyMode = "muscle";
let selectedRegion: string | null = null;

const figureCache = new Map<string, Promise<string>>();

const MUSCLE_GROUP_REGIONS: Record<string, "torso" | "arm" | "leg"> = {
  chest: "torso",
  core: "torso",
  upper_back: "torso",
  hips: "leg",
  joints: "leg",
  connective_tissue: "leg",
  shoulders: "arm",
  upper_arms: "arm",
  forearms: "arm",
  quadriceps: "leg",
  calves: "leg",
  shins: "leg",
  adductors: "leg",
};

const BODY_PART_REGIONS: Record<string, "torso" | "arm" | "leg"> = {
  chest: "torso",
  obliques: "torso",
  abs: "torso",
  deltoids: "arm",
  biceps: "arm",
  triceps: "arm",
  forearm: "arm",
  hands: "arm",
  adductors: "leg",
  quadriceps: "leg",
  knees: "leg",
  tibialis: "leg",
  calves: "leg",
  ankles: "leg",
  feet: "leg",
};

function regionForElement(group: string | null, side: string | null): string | null {
  const kind = MUSCLE_GROUP_REGIONS[group ?? ""];
  if (!kind || (side !== "left" && side !== "right")) return null;
  if (kind === "torso") return "torso";
  return `${side}_${kind}`;
}

function regionForPart(part: string | null, side: string | null): string | null {
  const kind = BODY_PART_REGIONS[part ?? ""];
  if (!kind || (side !== "left" && side !== "right")) return null;
  if (kind === "torso") return "torso";
  return `${side}_${kind}`;
}

function loadFigure(sex: Sex | null): Promise<string> {
  const key = sex === "female" ? "female" : "male";
  let cached = figureCache.get(key);
  if (!cached) {
    cached = fetch(`/assets/body-${key}.svg`).then((response) => {
      if (!response.ok) throw new Error("Не удалось загрузить схему тела");
      return response.text();
    });
    figureCache.set(key, cached);
  }
  return cached;
}

function statusFor(percent: number | null): { key: StatusKey; label: string } {
  if (percent === null) return { key: "normal", label: "Нет данных" };
  if (percent < 90) return { key: "low", label: "Ниже нормы" };
  if (percent > 110) return { key: "high", label: "Выше нормы" };
  return { key: "normal", label: "Норма" };
}

function normalKg(value?: SegmentValue): number | null {
  if (!value || value.kg === null || value.kg === undefined) return null;
  if (value.percent === null || value.percent === 0) return null;
  return value.kg / (value.percent / 100);
}

function regionDescription(name: string, value?: SegmentValue): string {
  const parts = [REGION_LABELS[name] ?? name];
  if (value?.kg !== null && value?.kg !== undefined) {
    parts.push(formatMetric(value.kg, "кг", 2));
  }
  if (value?.percent !== null && value?.percent !== undefined) {
    parts.push(`${formatNumber(value.percent, 1)} % нормы`);
  }
  return parts.join(" · ");
}

function tintFor(percent: number | null): string {
  if (percent === null) return "#8a8f85";
  const status = statusFor(percent).key;
  const color =
    status === "low" ? "#5b8db8" : status === "high" ? "#f07a59" : "#2f9e6f";
  return color;
}

function text(
  value: string,
  x: number,
  y: number,
  className: string,
  anchor: Anchor,
): string {
  return `<text x="${x}" y="${y}" class="${className}" text-anchor="${anchor}">${value}</text>`;
}

function pill(
  value: string,
  status: StatusKey,
  x: number,
  y: number,
  anchor: Anchor,
): string {
  const width = Math.max(58, value.length * 8 + 18);
  const left = anchor === "start" ? x : anchor === "end" ? x - width : x - width / 2;
  return `<g class="status-pill ${status}"><rect x="${left}" y="${y}" width="${width}" height="28" rx="14"/><text x="${left + width / 2}" y="${y + 19}" text-anchor="middle">${value}</text></g>`;
}

function normalChip(value: string, x: number, y: number, anchor: Anchor): string {
  const width = 136;
  const left = anchor === "start" ? x : anchor === "end" ? x - width : x - width / 2;
  return `<g class="normal-chip"><rect x="${left}" y="${y}" width="${width}" height="26" rx="13"/><text x="${left + width / 2}" y="${y + 17.5}" text-anchor="middle">${value}</text></g>`;
}

function miniScale(
  percent: number | null,
  x: number,
  y: number,
  anchor: Anchor,
  width = 150,
): string {
  const min = 60;
  const max = bodyMode === "muscle" ? 140 : 200;
  const position = (value: number): number =>
    clamp((value - min) / (max - min), 0, 1) * width;
  const left = anchor === "start" ? x : anchor === "end" ? x - width : x - width / 2;
  const lowWidth = position(90);
  const normalWidth = position(110) - lowWidth;
  const highWidth = width - position(110);
  const marker = percent === null ? null : clamp(position(percent), 5, width - 5);
  return `<g class="mini-scale">
    <rect x="${left}" y="${y}" width="${lowWidth}" height="6" rx="3" class="mini-low"/>
    <rect x="${left + lowWidth}" y="${y}" width="${normalWidth}" height="6" class="mini-normal"/>
    <rect x="${left + lowWidth + normalWidth}" y="${y}" width="${highWidth}" height="6" rx="3" class="mini-high"/>
    <line x1="${left + lowWidth}" x2="${left + lowWidth}" y1="${y - 4}" y2="${y + 10}" class="mini-divider"/>
    <line x1="${left + lowWidth + normalWidth}" x2="${left + lowWidth + normalWidth}" y1="${y - 4}" y2="${y + 10}" class="mini-divider"/>
    ${marker === null ? "" : `<circle cx="${left + marker}" cy="${y + 3}" r="5" class="mini-marker"/>`}
  </g>`;
}

function labelBlock(
  region: string,
  x: number,
  y: number,
  anchor: Anchor,
  variant: "top" | "bottom",
  values: Record<string, SegmentValue>,
): string {
  const value = values[region];
  const percent = value?.percent ?? null;
  const status = statusFor(percent);
  const kgText = value?.kg !== null && value?.kg !== undefined ? formatMetric(value.kg, "кг", 2) : "—";
  const percentText = percent !== null ? `${formatNumber(percent, 1)} %` : "—";
  const normal = normalKg(value);
  const normalText = normal !== null ? `норма ${formatMetric(normal, "кг", 2)}` : "норма —";
  const name = REGION_LABELS[region] ?? region;
  const lines: string[] = [];

  if (variant === "top") {
    lines.push(text(name, x, y, "bl-name", anchor));
    lines.push(text(kgText, x, y + 42, "bl-value", anchor));
    lines.push(pill(percentText, status.key, x, y + 56, anchor));
    lines.push(text(status.label, x, y + 106, `bl-status ${status.key}`, anchor));
    lines.push(normalChip(normalText, x, y + 120, anchor));
    lines.push(miniScale(percent, x, y + 160, anchor));
  } else {
    lines.push(text(status.label, x, y, `bl-status ${status.key}`, anchor));
    lines.push(pill(percentText, status.key, x, y + 14, anchor));
    lines.push(text(kgText, x, y + 74, "bl-value", anchor));
    lines.push(text(name, x, y + 104, "bl-name", anchor));
    lines.push(normalChip(normalText, x, y + 118, anchor));
    lines.push(miniScale(percent, x, y + 158, anchor));
  }

  return `<g class="body-label" data-region="${region}" role="button" tabindex="0" aria-label="${regionDescription(region, value)}">${lines.join("")}</g>`;
}

function torsoLabel(values: Record<string, SegmentValue>): string {
  const value = values.torso;
  const percent = value?.percent ?? null;
  const status = statusFor(percent);
  const kgText = value?.kg !== null && value?.kg !== undefined ? formatMetric(value.kg, "кг", 2) : "—";
  const percentText = percent !== null ? `${formatNumber(percent, 1)} %` : "—";
  const normal = normalKg(value);
  const normalText = normal !== null ? `норма ${formatMetric(normal, "кг", 2)}` : "норма —";
  return `<g class="body-label torso-label" data-region="torso" role="button" tabindex="0" aria-label="${regionDescription("torso", value)}">
    <rect x="290" y="242" width="180" height="154" rx="18" class="bl-panel"/>
    <text x="380" y="270" class="bl-name" text-anchor="middle">Торс <tspan class="bl-status-inline ${status.key}">${status.label}</tspan></text>
    <text x="380" y="308" class="bl-value" text-anchor="middle">${kgText}</text>
    ${pill(percentText, status.key, 380, 318, "middle")}
    ${normalChip(normalText, 380, 354, "middle")}
    ${miniScale(percent, 380, 388, "middle", 140)}
  </g>`;
}

function bodyMarkup(mode: BodyMode, segments: Segments | null, sex: Sex | null): string {
  const values = segments?.[mode] ?? {};
  const armEndpoint = sex === "female" ? 310 : 286;
  const legEndpoint = sex === "female" ? 345 : 332;
  return `
  <svg class="body-svg body-map-svg mode-${mode} sex-${sex ?? "unknown"}" viewBox="0 0 760 660" preserveAspectRatio="xMidYMid slice" role="group" aria-label="Схема сегментов тела">
    <defs>
      <radialGradient id="body-glow" cx="50%" cy="45%" r="55%">
        <stop offset="0%" style="stop-color: var(--body-glow-color, var(--accent)); stop-opacity: .12"/>
        <stop offset="100%" style="stop-color: var(--accent); stop-opacity: 0"/>
      </radialGradient>
    </defs>
    <ellipse cx="380" cy="330" rx="250" ry="320" fill="url(#body-glow)"/>

    <g class="body-figure-slot"></g>

    <g class="body-leaders" aria-hidden="true">
      <path class="leader" d="M 214 120 C 246 140 266 172 ${armEndpoint} 200"/>
      <circle cx="${armEndpoint}" cy="200" r="3.5" class="leader-dot"/>
      <path class="leader" d="M 546 120 C 514 140 494 172 ${760 - armEndpoint} 200"/>
      <circle cx="${760 - armEndpoint}" cy="200" r="3.5" class="leader-dot"/>
      <path class="leader" d="M 214 500 C 248 490 290 482 ${legEndpoint} 470"/>
      <circle cx="${legEndpoint}" cy="470" r="3.5" class="leader-dot"/>
      <path class="leader" d="M 546 500 C 512 490 470 482 ${760 - legEndpoint} 470"/>
      <circle cx="${760 - legEndpoint}" cy="470" r="3.5" class="leader-dot"/>
    </g>

    ${labelBlock("left_arm", 24, 40, "start", "top", values)}
    ${labelBlock("right_arm", 736, 40, "end", "top", values)}
    ${torsoLabel(values)}
    ${labelBlock("left_leg", 24, 440, "start", "bottom", values)}
    ${labelBlock("right_leg", 736, 440, "end", "bottom", values)}
  </svg>`;
}

function legend(): HTMLElement {
  return h(
    "div",
    { class: "body-legend" },
    h("span", { class: "legend-zone low" }, h("i"), "Ниже · < 90 %"),
    h("span", { class: "legend-zone normal" }, h("i"), "Норма · 90–110 %"),
    h("span", { class: "legend-zone high" }, h("i"), "Выше · > 110 %"),
  );
}

async function mountFigure(
  map: HTMLElement,
  values: Record<string, SegmentValue>,
  sex: Sex | null,
  onSelect: (name: string) => void,
  onHover: (name: string, hovered: boolean) => void,
): Promise<void> {
  const slot = map.querySelector(".body-figure-slot");
  if (!slot) return;
  try {
    const markup = await loadFigure(sex);
    if (!map.isConnected) return;

    const parsed = new DOMParser().parseFromString(markup, "image/svg+xml");
    const svg = parsed.documentElement;
    if (!svg || svg.tagName.toLowerCase() !== "svg") return;

    // Defense in depth: assets are ours, but never inject scripts or inline
    // event handlers from an SVG file into the page.
    svg.querySelectorAll("script, foreignObject").forEach((element) => element.remove());
    svg.querySelectorAll("*").forEach((element) => {
      for (const attribute of [...element.attributes]) {
        const name = attribute.name.toLowerCase();
        if (
          name.startsWith("on") ||
          ((name === "href" || name === "xlink:href") &&
            attribute.value.trim().toLowerCase().startsWith("javascript:"))
        ) {
          element.removeAttribute(attribute.name);
        }
      }
    });

    svg.setAttribute("x", "226");
    svg.setAttribute("y", "20");
    svg.setAttribute("width", "308");
    svg.setAttribute("height", "622");
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    svg.setAttribute("class", "body-figure");
    svg.setAttribute("aria-hidden", "true");
    svg.removeAttribute("role");
    svg.removeAttribute("aria-label");

    svg.querySelectorAll<SVGElement>("[data-muscle-group], [data-part]").forEach((element) => {
      const region = element.hasAttribute("data-muscle-group")
        ? regionForElement(
            element.getAttribute("data-muscle-group"),
            element.getAttribute("data-side"),
          )
        : regionForPart(
            element.getAttribute("data-part"),
            element.getAttribute("data-side"),
          );
      if (region) element.setAttribute("data-region", region);
      element.removeAttribute("role");
      element.removeAttribute("tabindex");
      for (const attribute of [...element.attributes]) {
        if (attribute.name.startsWith("aria-")) {
          element.removeAttribute(attribute.name);
        }
      }
    });

    const imported = document.importNode(svg, true);
    slot.replaceChildren(imported);

    imported.querySelectorAll<SVGElement>("[data-region]").forEach((element) => {
      const region = element.getAttribute("data-region");
      if (!region) return;
      element.style.setProperty(
        "--region-tint",
        tintFor(values[region]?.percent ?? null),
      );
      element.classList.toggle("active", selectedRegion === region);
      element.addEventListener("click", () => onSelect(region));
      element.addEventListener("pointerenter", () => onHover(region, true));
      element.addEventListener("pointerleave", () => onHover(region, false));
    });
  } catch {
    // Labels still carry all values if the illustration fails to load.
  }
}

export function renderBody(ctx: AppContext): HTMLElement {
  const latest = ctx.measurements[0];
  const head = viewHead("Карта состава", "Тело");

  if (!latest) {
    return h(
      "section",
      { class: "view" },
      head,
      emptyState(
        icons.body,
        "Тело пока пустое",
        "Загрузите отчёт InBody с сегментным анализом, и здесь появится интерактивная карта мышц и жира.",
        h("a", { class: "btn btn-primary", href: "#/import" }, "Загрузить PDF"),
      ),
    );
  }

  const segments = latest.segments;
  const toggle = h("div", {
    class: "segmented",
    role: "group",
    "aria-label": "Что показать на карте",
  });
  const content = h("div", { class: "body-content" });

  const paint = (): void => {
    toggle.querySelectorAll<HTMLButtonElement>("button").forEach((button) => {
      button.classList.toggle("active", button.dataset.mode === bodyMode);
    });

    const values = segments?.[bodyMode] ?? {};
    const totalKg =
      bodyMode === "muscle"
        ? latest.muscle_mass_kg
        : (latest.body_fat_kg ?? (latest.weight_kg * latest.body_fat_pct) / 100);
    const totalShare = share(totalKg, latest.weight_kg);

    const map = h("div", {
      class: "body-map",
      html: bodyMarkup(bodyMode, segments, ctx.user.sex),
    });
    const caption = h(
      "p",
      { class: "body-caption muted" },
      selectedRegion
        ? regionDescription(selectedRegion, values[selectedRegion])
        : "Нажмите на сегмент или подпись, чтобы выделить зону",
    );
    const total = h(
      "div",
      { class: "body-total-inline" },
      h(
        "span",
        { class: "eyebrow" },
        bodyMode === "muscle" ? "Содержание мышц" : "Содержание жира",
      ),
      h("strong", null, formatMetric(totalKg, "кг", 1)),
      h(
        "span",
        { class: "muted" },
        totalShare === null ? "—" : `${formatNumber(totalShare, 1)} % от веса`,
      ),
    );

    const mobileList = h("div", { class: `body-mobile-list ${bodyMode}` });
    for (const name of REGION_ORDER) {
      const value = values[name];
      const percent = value?.percent ?? null;
      const status = statusFor(percent);
      const max = bodyMode === "muscle" ? 140 : 200;
      const position = (number: number): number =>
        clamp((number - 60) / (max - 60), 0, 1) * 100;
      const marker = percent === null ? null : clamp(position(percent), 2, 98);
      const normal = normalKg(value);
      mobileList.append(
        h(
          "div",
          {
            class: "mobile-segment",
            dataset: { region: name },
            role: "button",
            tabindex: "0",
          },
          h(
            "div",
            { class: "mobile-seg-head" },
            h("span", { class: `dot ${status.key}` }),
            h("strong", null, REGION_LABELS[name]),
            h(
              "span",
              { class: "kg" },
              value?.kg !== null && value?.kg !== undefined
                ? formatMetric(value.kg, "кг", 2)
                : "—",
            ),
            h(
              "span",
              { class: "pct" },
              percent !== null ? `${formatNumber(percent, 1)} %` : "—",
            ),
          ),
          h(
            "div",
            { class: "mobile-seg-sub" },
            h("span", { class: `status-text ${status.key}` }, status.label),
            h(
              "span",
              { class: "normal-chip-inline" },
              normal !== null ? `норма ${formatMetric(normal, "кг", 2)}` : "норма —",
            ),
          ),
          h(
            "div",
            { class: "mobile-scale" },
            h("span", { class: "zone low", style: `width:${position(90)}%` }),
            h("span", {
              class: "zone normal",
              style: `width:${position(110) - position(90)}%`,
            }),
            h("span", { class: "zone high", style: "flex:1" }),
            h("i", { class: "divider", style: `left:${position(90)}%` }),
            h("i", { class: "divider", style: `left:${position(110)}%` }),
            marker === null ? null : h("b", { class: "marker", style: `left:${marker}%` }),
          ),
        ),
      );
    }

    content.replaceChildren(
      h(
        "article",
        { class: "card body-map-card" },
        h("div", { class: "body-map-stage" }, map),
        caption,
        mobileList,
        h(
          "div",
          { class: "body-map-foot" },
          total,
          h(
            "div",
            { class: "body-foot-meta" },
            h(
              "span",
              { class: `sex-badge ${ctx.user.sex ?? "unknown"}` },
              ctx.user.sex === "female"
                ? "Женская модель"
                : ctx.user.sex === "male"
                  ? "Мужская модель"
                  : "Пол не указан",
            ),
            legend(),
          ),
        ),
        Object.keys(values).length === 0
          ? h(
              "p",
              { class: "muted body-empty-note" },
              "В этом отчёте нет сегментных данных, но общие показатели сохранены.",
            )
          : null,
      ),
    );

    const selectRegion = (name: string): void => {
      selectedRegion = name;
      content.querySelectorAll<Element>("[data-region]").forEach((other) => {
        other.classList.toggle("active", other.getAttribute("data-region") === name);
      });
      caption.textContent = regionDescription(name, values[name]);
    };
    const setHover = (name: string, hovered: boolean): void => {
      content
        .querySelectorAll<Element>(`[data-region="${name}"]`)
        .forEach((element) => element.classList.toggle("hover", hovered));
    };
    content.querySelectorAll<Element>("[data-region]").forEach((element) => {
      const name = element.getAttribute("data-region");
      if (!name) return;
      element.addEventListener("click", () => selectRegion(name));
      element.addEventListener("pointerenter", () => setHover(name, true));
      element.addEventListener("pointerleave", () => setHover(name, false));
      element.addEventListener("keydown", (event) => {
        const keyboard = event as KeyboardEvent;
        if (keyboard.key === "Enter" || keyboard.key === " ") {
          keyboard.preventDefault();
          selectRegion(name);
        }
      });
    });

    void mountFigure(map, values, ctx.user.sex, selectRegion, setHover);
  };

  for (const mode of ["muscle", "fat"] as BodyMode[]) {
    toggle.append(
      h(
        "button",
        {
          type: "button",
          dataset: { mode },
          class: bodyMode === mode ? "active" : "",
          onclick: () => {
            bodyMode = mode;
            selectedRegion = null;
            paint();
          },
        },
        mode === "muscle" ? "Мышцы" : "Жир",
      ),
    );
  }

  paint();

  return h("section", { class: "view" }, viewHead("Карта состава", "Тело", toggle), content);
}
