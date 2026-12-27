export type Theme = "light" | "dark" | "system";

// runs before the first paint
export const themeScript = `(() => {
  const dark = matchMedia("(prefers-color-scheme: dark)");
  window.applyTheme = () => {
    let theme;
    try { theme = localStorage.getItem("theme"); } catch {}
    const isDark = theme === "dark" || (theme !== "light" && dark.matches);
    document.documentElement.classList.toggle("dark", isDark);
    document.querySelector("meta[name=theme-color]").content = isDark ? "#000000" : "#ffffff";
  };
  applyTheme();
  dark.addEventListener("change", applyTheme);
})();`;

declare global {
  interface Window {
    applyTheme: () => void;
  }
}

export const getTheme = () => (localStorage.getItem("theme") ?? "system") as Theme;

export const setTheme = (theme: Theme) => {
  localStorage.setItem("theme", theme);
  window.applyTheme();
};
