// Uploaded photos can be fetched smaller: the API makes WebP copies at these widths
// (backend/shop/storage.py). The browser picks the right one from srcset, so a card
// downloads a 30 KB picture instead of the full 2000 px original.
const WIDTHS = [320, 640, 960, 1280, 1920];

const resizable = (url) => typeof url === "string" && url.includes("/media/") && !url.includes("?");

export const sized = (url, width) => (resizable(url) ? `${url}?w=${width}` : url);

export const srcSet = (url, max = 1920) =>
  resizable(url) ? WIDTHS.filter((w) => w <= max).map((w) => `${url}?w=${w} ${w}w`).join(", ") : undefined;

// How wide product photos show at each screen size (matches the shop grid).
export const CARD_SIZES = "(max-width: 600px) 50vw, (max-width: 860px) 33vw, (max-width: 1080px) 33vw, 25vw";
