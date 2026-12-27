const number = new Intl.NumberFormat("en");

export const count = (value: number, noun: string) => `${number.format(value)} ${noun}${value === 1 ? "" : "s"}`;
export const photos = (value: number) => count(value, "photo");
export const formatNumber = (value: number) => number.format(value);

export const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();

export const hostName = (url: string) => url.replace(/^https?:\/\//, "");

export const host = (url: string) => {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
};
