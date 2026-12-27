// Runs before the page is drawn, so that it never flashes in the wrong colours.
{
  const chosen = JSON.parse(localStorage.getItem("settings") || "{}").theme;
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = chosen || (dark ? "dark" : "light");
}
