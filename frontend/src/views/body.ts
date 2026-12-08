import { emptyState, viewHead } from "../components.js";
import { h } from "../dom.js";
import { clamp, formatMetric, formatNumber, share } from "../format.js";
import { icons } from "../icons.js";
import type { AppContext, BodyMode, SegmentValue, Segments } from "../types.js";

const REGION_LABELS: Record<string, string> = {
  left_arm: "Левая рука",
  right_arm: "Правая рука",
  torso: "Туловище",
  left_leg: "Левая нога",
  right_leg: "Правая нога",
};

const REGION_ORDER = ["left_arm", "right_arm", "torso", "left_leg", "right_leg"];
const MUSCLE_FROM: [number, number, number] = [62, 74, 48];
const MUSCLE_TO: [number, number, number] = [198, 242, 78];
const FAT_FROM: [number, number, number] = [74, 56, 46];
const FAT_TO: [number, number, number] = [255, 122, 89];
const MIRROR = "translate(280 0) scale(-1 1)";

let bodyMode: BodyMode = "muscle";
let selectedRegion: string | null = null;

function mix(
  from: [number, number, number],
  to: [number, number, number],
  amount: number,
): string {
  const channels = from.map((channel, index) =>
    Math.round(channel + (to[index] - channel) * amount),
  );
  return `rgb(${channels.join(", ")})`;
}

function segmentColor(mode: BodyMode, percent: number): string {
  const amount =
    mode === "muscle"
      ? clamp((percent - 85) / 30, 0, 1)
      : clamp((percent - 100) / 90, 0, 1);
  return mode === "muscle"
    ? mix(MUSCLE_FROM, MUSCLE_TO, amount)
    : mix(FAT_FROM, FAT_TO, amount);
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

function bodyMarkup(mode: BodyMode, segments: Segments | null): string {
  const values = segments?.[mode] ?? {};

  const region = (name: string, shape: string, transform?: string): string => {
    const value = values[name];
    const percent = value?.percent ?? null;
    const color = percent !== null ? segmentColor(mode, percent) : "var(--surface-3)";
    const description = regionDescription(name, value);
    return `<g class="body-region" data-region="${name}" style="--region-color:${color};color:${color}" role="button" tabindex="0" aria-label="${description}"${
      transform ? ` transform="${transform}"` : ""
    }><title>${description}</title>${shape}</g>`;
  };

  const armShape = `
    <path d="M 94 124 C 80 132 74 148 71 168 C 67 192 60 236 55 276 C 53 292 56 308 65 314 C 73 319 81 312 83 300 C 88 268 93 230 98 198 C 102 174 105 148 103 132 C 101 126 98 122 94 124 Z" />
    <path d="M 55 300 C 47 304 44 314 48 322 C 52 330 62 331 68 324 C 73 318 70 308 65 302 Z" />`;

  const legShape = `
    <path d="M 108 286 C 98 306 94 332 96 358 C 98 386 103 412 106 438 C 108 456 110 470 114 480 C 117 490 127 495 136 489 C 144 483 145 471 143 458 C 139 432 135 406 135 380 C 135 352 139 322 147 296 C 149 288 149 282 147 278 Z" />
    <path d="M 116 476 C 104 479 96 487 98 496 C 100 505 114 508 128 502 C 136 498 139 490 137 482 Z" />`;

  return `
    <svg class="body-svg" viewBox="0 0 280 520" role="group" aria-label="Схема сегментов тела">
      <ellipse class="body-halo" cx="140" cy="266" rx="116" ry="228" />
      <ellipse class="body-shadow" cx="140" cy="506" rx="62" ry="8" />

      <path class="body-neutral" d="M 140 24 C 122 24 110 38 110 56 C 110 70 117 82 127 88 L 127 104 L 153 104 L 153 88 C 163 82 170 70 170 56 C 170 38 158 24 140 24 Z" />

      ${region(
        "torso",
        '<path d="M 140 100 C 126 100 112 105 102 113 C 92 121 84 127 82 138 C 80 148 85 157 91 164 C 87 184 92 204 100 224 C 105 238 104 254 101 268 C 110 284 124 293 140 293 C 156 293 170 284 179 268 C 176 254 175 238 180 224 C 188 204 193 184 189 164 C 195 157 200 148 198 138 C 196 127 188 121 178 113 C 168 105 154 100 140 100 Z" />',
      )}
      ${region("left_arm", armShape)}
      ${region("right_arm", armShape, MIRROR)}
      ${region("left_leg", legShape)}
      ${region("right_leg", legShape, MIRROR)}

      <g class="body-details" aria-hidden="true">
        <path d="M 140 116 C 130 113 118 117 106 126" />
        <path d="M 140 116 C 150 113 162 117 174 126" />
        <path d="M 140 124 L 140 238" />
        <path d="M 140 138 C 130 131 116 133 108 143 C 116 154 130 157 140 150" />
        <path d="M 140 138 C 150 131 164 133 172 143 C 164 154 150 157 140 150" />
        <path d="M 118 176 C 126 181 154 181 162 176" />
        <path d="M 116 196 C 126 201 154 201 164 196" />
        <path d="M 115 216 C 126 221 154 221 165 216" />
        <path d="M 108 258 C 122 266 158 266 172 258" />
        <circle cx="140" cy="229" r="1.6" />
        <path d="M 66 218 C 72 222 80 220 86 214" />
        <path d="M 214 218 C 208 222 200 220 194 214" />
        <path d="M 106 382 C 114 386 126 386 134 382" />
        <path d="M 174 382 C 166 386 154 386 146 382" />
        <path d="M 116 402 C 118 426 120 450 122 472" />
        <path d="M 164 402 C 162 426 160 450 158 472" />
      </g>
    </svg>`;
}

function scaleLegend(mode: BodyMode): HTMLElement {
  return h(
    "div",
    { class: `scale-legend ${mode}` },
    h(
      "div",
      {
        class: "scale-zones",
        role: "img",
        "aria-label": "Шкала: ниже нормы до 90 %, норма 90–110 %, выше нормы от 110 %",
      },
      h("span", { class: "zone low" }),
      h("span", { class: "zone normal" }),
      h("span", { class: "zone high" }),
    ),
    h(
      "div",
      { class: "scale-labels" },
      h("span", null, h("strong", null, "Ниже"), h("small", null, "< 90 %")),
      h("span", null, h("strong", null, "Норма"), h("small", null, "90–110 %")),
      h("span", null, h("strong", null, "Выше"), h("small", null, "> 110 %")),
    ),
  );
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

    const stage = h("div", { class: "body-stage", html: bodyMarkup(bodyMode, segments) });
    const caption = h(
      "p",
      { class: "body-caption muted" },
      selectedRegion
        ? regionDescription(selectedRegion, values[selectedRegion])
        : "Нажмите на сегмент, чтобы увидеть детали",
    );

    const list = h("ul", { class: "segment-list" });
    for (const name of REGION_ORDER) {
      const value = values[name];
      const percent = value?.percent ?? null;
      const color = percent !== null ? segmentColor(bodyMode, percent) : "var(--surface-3)";
      const maxPercent = bodyMode === "muscle" ? 130 : 210;
      const width = percent !== null ? clamp((percent / maxPercent) * 100, 4, 100) : 0;
      const normal = normalKg(value);
      const item = h(
        "li",
        {
          class: `segment-item${selectedRegion === name ? " active" : ""}`,
          dataset: { region: name },
          style: `--segment-color:${color}`,
        },
        h("span", { class: "dot" }),
        h("span", { class: "seg-name" }, REGION_LABELS[name]),
        h(
          "span",
          { class: "seg-kg" },
          value?.kg !== null && value?.kg !== undefined ? formatMetric(value.kg, "кг", 2) : "—",
        ),
        h(
          "span",
          { class: "seg-pct" },
          percent !== null ? `${formatNumber(percent, 1)} %` : "—",
        ),
        h(
          "span",
          { class: "seg-normal" },
          normal !== null ? `норма ${formatMetric(normal, "кг", 2)}` : "норма не рассчитана",
        ),
        h("span", { class: "bar" }, h("i", { style: `width:${width}%` })),
      );
      item.addEventListener("click", () => select(name));
      list.append(item);
    }

    const select = (name: string): void => {
      selectedRegion = name;
      stage.querySelectorAll(".body-region").forEach((region) => {
        region.classList.toggle(
          "active",
          region.getAttribute("data-region") === name,
        );
      });
      list.querySelectorAll<HTMLElement>(".segment-item").forEach((item) => {
        item.classList.toggle("active", item.dataset.region === name);
      });
      caption.textContent = regionDescription(name, values[name]);
    };

    stage.querySelectorAll<SVGGElement>(".body-region").forEach((region) => {
      const name = region.dataset.region;
      if (!name) return;
      region.addEventListener("click", () => select(name));
      region.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          select(name);
        }
      });
    });

    const segmentCard = h(
      "aside",
      { class: "card segment-card" },
      h(
        "div",
        { class: "body-total" },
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
      ),
      Object.keys(values).length > 0
        ? list
        : h(
            "p",
            { class: "muted segment-empty" },
            "В этом отчёте нет сегментных данных, но общие показатели сохранены.",
          ),
      scaleLegend(bodyMode),
    );

    content.replaceChildren(
      h(
        "div",
        { class: "body-layout" },
        h("article", { class: "card body-card" }, stage, caption),
        segmentCard,
      ),
    );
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
