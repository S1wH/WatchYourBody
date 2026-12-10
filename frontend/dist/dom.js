export function h(tag, attrs, ...children) {
    const element = document.createElement(tag);
    if (attrs) {
        for (const [key, value] of Object.entries(attrs)) {
            if (value === null || value === undefined || value === false)
                continue;
            if (key === "class") {
                element.className = String(value);
            }
            else if (key === "style") {
                element.setAttribute("style", String(value));
            }
            else if (key === "dataset") {
                Object.assign(element.dataset, value);
            }
            else if (key === "html") {
                element.innerHTML = String(value);
            }
            else if (key.startsWith("on") && typeof value === "function") {
                element.addEventListener(key.slice(2).toLowerCase(), value);
            }
            else if (key in element) {
                element[key] = value;
            }
            else {
                element.setAttribute(key, String(value));
            }
        }
    }
    appendChildren(element, children);
    return element;
}
function appendChildren(parent, children) {
    for (const child of children) {
        if (child === null || child === undefined || child === false)
            continue;
        parent.append(child instanceof Node ? child : String(child));
    }
}
export function fragment(markup) {
    const template = document.createElement("template");
    template.innerHTML = markup.trim();
    return template.content;
}
export function qs(root, selector) {
    const element = root.querySelector(selector);
    if (!element)
        throw new Error(`Element not found: ${selector}`);
    return element;
}
export function qsa(root, selector) {
    return Array.from(root.querySelectorAll(selector));
}
export function clear(element) {
    element.replaceChildren();
}
export async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    }
    catch {
        const area = document.createElement("textarea");
        area.value = text;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.append(area);
        area.select();
        let copied = false;
        try {
            copied = document.execCommand("copy");
        }
        catch {
            copied = false;
        }
        area.remove();
        return copied;
    }
}
//# sourceMappingURL=dom.js.map