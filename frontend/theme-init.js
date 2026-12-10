(() => {
  try {
    const saved = localStorage.getItem("wyb-theme");
    const theme =
      saved || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
    document.documentElement.dataset.theme = theme;
  } catch {
    document.documentElement.dataset.theme = "dark";
  }
})();
