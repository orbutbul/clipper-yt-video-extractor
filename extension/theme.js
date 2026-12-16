const themeApi = (globalThis.browser ?? globalThis.chrome)?.theme;

function applyThemeColors(colors, scheme) {
  if (!colors) return;
  const root = document.documentElement;
  const assigned = {
    "--bg": colors.popup || colors.toolbar || colors.frame,
    "--ink": colors.popup_text || colors.toolbar_text || colors.tab_background_text,
    "--field": colors.toolbar_field || colors.ntp_background || colors.popup,
    "--line": colors.popup_border || colors.toolbar_field_border || colors.toolbar_vertical_separator,
    "--accent": colors.tab_line || colors.toolbar_field_highlight || colors.icons,
    "--accent-ink": colors.toolbar_field_highlight_text || colors.popup_highlight_text || colors.button_background_hover,
    "--panel": colors.frame || colors.toolbar || colors.popup,
  };
  for (const [name, value] of Object.entries(assigned)) {
    if (value) root.style.setProperty(name, value);
  }
  const muted = colors.toolbar_field_text || colors.popup_text;
  if (muted) root.style.setProperty("--muted", muted);
  if (scheme === "light" || scheme === "dark") {
    root.style.colorScheme = scheme;
  }
}

async function applyFirefoxTheme() {
  if (!themeApi?.getCurrent) return;
  try {
    const theme = await themeApi.getCurrent();
    applyThemeColors(theme?.colors, theme?.properties?.color_scheme);
  } catch {
    // Keep the built-in palette when the theme API is unavailable.
  }
}

if (themeApi?.onUpdated) {
  themeApi.onUpdated.addListener((update) => {
    applyThemeColors(update?.theme?.colors, update?.theme?.properties?.color_scheme);
  });
}

applyFirefoxTheme();
