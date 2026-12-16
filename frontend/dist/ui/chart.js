import { clamp, formatDateShort, formatNumber } from "../core/format.js";
const SVG_NS = "http://www.w3.org/2000/svg";
let gradientCounter = 0;
function svgEl(tag, attrs = {}) {
    const element = document.createElementNS(SVG_NS, tag);
    for (const [key, value] of Object.entries(attrs)) {
        element.setAttribute(key, String(value));
    }
    return element;
}
function niceScale(min, max, tickCount = 4) {
    if (!Number.isFinite(min) || !Number.isFinite(max))
        return { min: 0, max: 1, ticks: [0, 1] };
    if (min === max) {
        const pad = Math.abs(min) * 0.05 || 1;
        min -= pad;
        max += pad;
    }
    const rawStep = (max - min) / Math.max(1, tickCount - 1);
    const magnitude = 10 ** Math.floor(Math.log10(rawStep));
    const normalized = rawStep / magnitude;
    const step = (normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10) * magnitude;
    const niceMin = Math.floor(min / step) * step;
    const niceMax = Math.ceil(max / step) * step;
    const ticks = [];
    for (let value = niceMin; value <= niceMax + step / 2; value += step) {
        ticks.push(Number(value.toPrecision(12)));
    }
    return { min: niceMin, max: niceMax, ticks };
}
function smoothPath(coords) {
    if (coords.length === 0)
        return "";
    if (coords.length === 1)
        return `M ${coords[0].x} ${coords[0].y}`;
    let path = `M ${coords[0].x} ${coords[0].y}`;
    for (let index = 0; index < coords.length - 1; index += 1) {
        const p0 = coords[index - 1] ?? coords[index];
        const p1 = coords[index];
        const p2 = coords[index + 1];
        const p3 = coords[index + 2] ?? p2;
        const cp1x = p1.x + (p2.x - p0.x) / 6;
        const cp1y = p1.y + (p2.y - p0.y) / 6;
        const cp2x = p2.x - (p3.x - p1.x) / 6;
        const cp2y = p2.y - (p3.y - p1.y) / 6;
        path += ` C ${cp1x.toFixed(2)} ${cp1y.toFixed(2)}, ${cp2x.toFixed(2)} ${cp2y.toFixed(2)}, ${p2.x.toFixed(2)} ${p2.y.toFixed(2)}`;
    }
    return path;
}
export function renderLineChart(container, points, options) {
    const sorted = [...points].sort((a, b) => a.date.localeCompare(b.date));
    const extras = (options.extras ?? []).map((series) => ({
        ...series,
        points: [...series.points].sort((a, b) => a.date.localeCompare(b.date)),
    }));
    const holder = container;
    holder.__wybObserver?.disconnect();
    container.classList.add("chart");
    const draw = () => {
        const width = Math.max(280, Math.round(container.clientWidth || 640));
        const height = options.height ?? clamp(Math.round(width * 0.42), 230, 340);
        container.replaceChildren();
        if (sorted.length === 0) {
            const empty = document.createElement("p");
            empty.className = "chart-empty";
            empty.textContent = "Нет данных для графика";
            container.append(empty);
            return;
        }
        const pad = { top: 18, right: 18, bottom: 36, left: 54 };
        const plotWidth = width - pad.left - pad.right;
        const plotHeight = height - pad.top - pad.bottom;
        const values = [
            ...sorted.map((point) => point.value),
            ...extras.flatMap((series) => series.points.map((point) => point.value)),
        ];
        const scale = niceScale(Math.min(...values), Math.max(...values));
        const y = (value) => pad.top + plotHeight - ((value - scale.min) / (scale.max - scale.min)) * plotHeight;
        const time = (iso) => new Date(`${iso}T12:00:00`).getTime();
        const allTimes = [
            ...sorted.map((point) => time(point.date)),
            ...extras.flatMap((series) => series.points.map((point) => time(point.date))),
        ];
        const firstTime = allTimes.length > 0 ? Math.min(...allTimes) : 0;
        const lastTime = allTimes.length > 0 ? Math.max(...allTimes) : 0;
        const x = (iso) => firstTime === lastTime
            ? pad.left + plotWidth / 2
            : pad.left + ((time(iso) - firstTime) / (lastTime - firstTime || 1)) * plotWidth;
        const coords = sorted.map((point) => ({
            x: x(point.date),
            y: y(point.value),
            point,
        }));
        const extraCoords = extras.map((series) => series.points.map((point) => ({
            x: x(point.date),
            y: y(point.value),
            point,
        })));
        const svg = svgEl("svg", {
            viewBox: `0 0 ${width} ${height}`,
            width: "100%",
            height,
            role: "img",
            "aria-label": "График динамики показателя",
        });
        for (const tick of scale.ticks) {
            const tickY = y(tick);
            svg.append(svgEl("line", {
                x1: pad.left,
                x2: width - pad.right,
                y1: tickY,
                y2: tickY,
                class: "chart-grid",
            }));
            const label = svgEl("text", {
                x: pad.left - 10,
                y: tickY + 4,
                class: "chart-axis",
                "text-anchor": "end",
            });
            label.textContent = formatNumber(tick, tick >= 100 ? 0 : 1);
            svg.append(label);
        }
        const labelIndices = sorted.length <= 4
            ? sorted.map((_, index) => index)
            : [0, Math.round((sorted.length - 1) / 3), Math.round((2 * (sorted.length - 1)) / 3), sorted.length - 1];
        for (const index of [...new Set(labelIndices)]) {
            const label = svgEl("text", {
                x: coords[index].x,
                y: height - 12,
                class: "chart-axis",
                "text-anchor": index === 0 ? "start" : index === sorted.length - 1 ? "end" : "middle",
            });
            label.textContent = formatDateShort(sorted[index].date);
            svg.append(label);
        }
        if (coords.length === 1) {
            const point = coords[0];
            svg.append(svgEl("line", {
                x1: pad.left,
                x2: width - pad.right,
                y1: point.y,
                y2: point.y,
                class: "chart-single-line",
            }));
            svg.append(svgEl("circle", { cx: point.x, cy: point.y, r: 5, class: "chart-dot chart-dot-latest" }));
        }
        else {
            const gradientId = `wyb-gradient-${(gradientCounter += 1)}`;
            const defs = svgEl("defs");
            const gradient = svgEl("linearGradient", {
                id: gradientId,
                x1: "0",
                x2: "0",
                y1: "0",
                y2: "1",
            });
            const topStop = svgEl("stop", { offset: "0%" });
            topStop.setAttribute("style", "stop-color: var(--accent); stop-opacity: .26");
            const bottomStop = svgEl("stop", { offset: "100%" });
            bottomStop.setAttribute("style", "stop-color: var(--accent); stop-opacity: 0");
            gradient.append(topStop, bottomStop);
            defs.append(gradient);
            svg.append(defs);
            const linePath = smoothPath(coords);
            const baseline = pad.top + plotHeight;
            svg.append(svgEl("path", {
                d: `${linePath} L ${coords[coords.length - 1].x} ${baseline} L ${coords[0].x} ${baseline} Z`,
                fill: `url(#${gradientId})`,
            }));
            svg.append(svgEl("path", { d: linePath, class: "chart-line" }));
            if (coords.length <= 24) {
                for (const point of coords) {
                    svg.append(svgEl("circle", { cx: point.x, cy: point.y, r: 3.2, class: "chart-dot" }));
                }
            }
            const latest = coords[coords.length - 1];
            svg.append(svgEl("circle", {
                cx: latest.x,
                cy: latest.y,
                r: 5.2,
                class: "chart-dot chart-dot-latest",
            }));
        }
        extraCoords.forEach((coordsForSeries, index) => {
            if (coordsForSeries.length > 1) {
                svg.append(svgEl("path", {
                    d: smoothPath(coordsForSeries),
                    class: `chart-line chart-line-extra-${index}`,
                }));
            }
            if (coordsForSeries.length <= 24) {
                for (const point of coordsForSeries) {
                    svg.append(svgEl("circle", {
                        cx: point.x,
                        cy: point.y,
                        r: 2.6,
                        class: `chart-dot chart-dot-extra-${index}`,
                    }));
                }
            }
        });
        const hoverLine = svgEl("line", {
            x1: 0,
            x2: 0,
            y1: pad.top,
            y2: pad.top + plotHeight,
            class: "chart-hover-line",
            opacity: 0,
        });
        const hoverDot = svgEl("circle", {
            cx: 0,
            cy: 0,
            r: 4.5,
            class: "chart-hover-dot",
            opacity: 0,
        });
        const hoverExtraDots = extraCoords.map((_, index) => svgEl("circle", {
            cx: 0,
            cy: 0,
            r: 4,
            class: `chart-hover-dot chart-hover-dot-extra-${index}`,
            opacity: 0,
        }));
        svg.append(hoverLine, hoverDot, ...hoverExtraDots);
        const overlay = svgEl("rect", {
            x: pad.left,
            y: pad.top,
            width: plotWidth,
            height: plotHeight,
            fill: "transparent",
        });
        svg.append(overlay);
        const tooltip = document.createElement("div");
        tooltip.className = "chart-tooltip";
        container.append(svg, tooltip);
        const move = (event) => {
            const rect = svg.getBoundingClientRect();
            const pointerX = (event.clientX - rect.left) * (width / rect.width);
            let nearest = coords[0];
            for (const point of coords) {
                if (Math.abs(point.x - pointerX) < Math.abs(nearest.x - pointerX))
                    nearest = point;
            }
            hoverLine.setAttribute("x1", String(nearest.x));
            hoverLine.setAttribute("x2", String(nearest.x));
            hoverLine.setAttribute("opacity", "1");
            hoverDot.setAttribute("cx", String(nearest.x));
            hoverDot.setAttribute("cy", String(nearest.y));
            hoverDot.setAttribute("opacity", "1");
            const extraText = extras
                .map((series, index) => {
                const point = extraCoords[index].find((candidate) => candidate.point.date === nearest.point.date);
                const dot = hoverExtraDots[index];
                if (!point) {
                    dot.setAttribute("opacity", "0");
                    return "";
                }
                dot.setAttribute("cx", String(point.x));
                dot.setAttribute("cy", String(point.y));
                dot.setAttribute("opacity", "1");
                const unit = series.unit ? ` ${series.unit}` : "";
                return ` · ${formatNumber(point.point.value, series.digits ?? 1)}${unit}`;
            })
                .join("");
            const unit = options.unit ? ` ${options.unit}` : "";
            tooltip.textContent = `${formatDateShort(nearest.point.date)} · ${formatNumber(nearest.point.value, options.digits ?? 1)}${unit}${extraText}`;
            tooltip.style.left = `${(nearest.x / width) * 100}%`;
            tooltip.style.top = `${(nearest.y / height) * 100}%`;
            tooltip.classList.add("visible");
        };
        const leave = () => {
            hoverLine.setAttribute("opacity", "0");
            hoverDot.setAttribute("opacity", "0");
            hoverExtraDots.forEach((dot) => dot.setAttribute("opacity", "0"));
            tooltip.classList.remove("visible");
        };
        overlay.addEventListener("pointermove", move);
        overlay.addEventListener("pointerleave", leave);
    };
    draw();
    if (typeof ResizeObserver !== "undefined") {
        let frame = 0;
        const observer = new ResizeObserver(() => {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(draw);
        });
        observer.observe(container);
        holder.__wybObserver = observer;
    }
}
export function sparklineMarkup(points, width = 74, height = 26) {
    if (points.length === 0)
        return "";
    const values = points.map((point) => point.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const step = points.length > 1 ? width / (points.length - 1) : 0;
    const coords = points.map((point, index) => ({
        x: points.length > 1 ? index * step : width / 2,
        y: height - 2 - ((point.value - min) / span) * (height - 4),
    }));
    const path = coords
        .map((point, index) => `${index === 0 ? "M" : "L"} ${point.x.toFixed(1)} ${point.y.toFixed(1)}`)
        .join(" ");
    const last = coords[coords.length - 1];
    return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" fill="none" aria-hidden="true"><path d="${path}" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><circle cx="${last.x.toFixed(1)}" cy="${last.y.toFixed(1)}" r="2.4" fill="currentColor"/></svg>`;
}
//# sourceMappingURL=chart.js.map