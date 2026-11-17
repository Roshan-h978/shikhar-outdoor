// Brand facts, shop rules and altitude bands. Products come from the Django API.

export const BRAND = {
  name: "Shikhar Outdoor",
  tagline: "Adventure with nature",
  founder: { handle: "@pp_oudel", role: "Founder & CEO", url: "https://www.instagram.com/pp_oudel" },
  maker: { handle: "@moonlightudhyog", role: "Designed & manufactured by", url: "https://www.instagram.com/moonlightudhyog" },
  instagram: "https://www.instagram.com/shikharoutdoor",
  email: "hello@shikharoutdoor.com",
  phone: "+977 98XXXXXXXX",
  whatsapp: "", // digits with country code, like 97798XXXXXXXX; the WhatsApp links appear once this is set
  city: "Kathmandu, Nepal",
  address: "P886+J22 Kathmandu, Bagmati Province 44600",
};

export const whatsappUrl = BRAND.whatsapp
  ? `https://wa.me/${BRAND.whatsapp}?text=${encodeURIComponent("Namaste, I have a question about Shikhar Outdoor.")}`
  : "";

// Live checkout enforces its own copies in backend/shop/views.py, so change both.
export const HELP_HIDDEN_ON = ["/login", "/checkout", "/admin"]; // no floating help buttons on these pages

export const SIZE_CHART = [
  { size: "XS", chest: "84–88", waist: "68–72", height: "155–162", chestMax: 88 },
  { size: "S", chest: "88–94", waist: "72–78", height: "160–168", chestMax: 94 },
  { size: "M", chest: "94–100", waist: "78–84", height: "166–174", chestMax: 100 },
  { size: "L", chest: "100–106", waist: "84–90", height: "172–180", chestMax: 106 },
  { size: "XL", chest: "106–114", waist: "90–98", height: "178–186", chestMax: 114 },
  { size: "XXL", chest: "114–122", waist: "98–106", height: "184–192", chestMax: 122 },
];

export const FREE_SHIPPING_OVER = 5000; // NPR
export const SHIPPING_FEE = 150; // NPR inside Nepal
export const MAX_PER_PRODUCT = 10; // across all sizes and colours of one product

// Altitude bands drive the "shop by altitude" browsing.
export const BANDS = [
  { id: "valley", name: "Valley", min: 0, max: 2500, hint: "Kathmandu walks, day hikes, monsoon rain" },
  { id: "trail", name: "Trail", min: 2500, max: 4000, hint: "Tea-house treks like Poon Hill and Langtang" },
  { id: "pass", name: "High pass", min: 4000, max: 5500, hint: "Thorong La, Everest Base Camp, Gokyo" },
  { id: "summit", name: "Summit", min: 5500, max: 9000, hint: "Trekking peaks and expedition camps" },
];

export function bandFor(altitude) {
  return BANDS.find((b) => altitude >= b.min && altitude < b.max) || BANDS[0];
}

export const CATEGORIES = ["Men", "Women", "Unisex"];
export const SECTIONS = ["Jackets", "Fleece", "Base layers", "Pants", "Accessories"];

export const COLORS = {
  snow: { name: "Snow", hex: "#F3F3EF" },
  juniper: { name: "Juniper", hex: "#3D5A47" },
  crimson: { name: "Crimson", hex: "#B5142B" },
  slate: { name: "Slate", hex: "#3A4448" },
  ochre: { name: "Prayer-flag ochre", hex: "#C99A2E" },
  sky: { name: "Flag blue", hex: "#25438F" },
  stone: { name: "Moraine", hex: "#8E938C" },
  sunset: { name: "Sunset Orange", hex: "#D9601A" },
  black: { name: "Midnight Black", hex: "#232427" },
  navy: { name: "Deep Navy", hex: "#12305F" },
  olive: { name: "Forest Olive", hex: "#4F5D38" },
};
