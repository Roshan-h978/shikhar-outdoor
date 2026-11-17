// The shop assistant. Answers come from the live catalogue, the customer's orders and
// the shop rules in data/catalog.js, so it can't drift away from what the shop really offers.
import { api } from "../api";
import { BANDS, BRAND, FREE_SHIPPING_OVER, SHIPPING_FEE, SIZE_CHART, whatsappUrl } from "../data/catalog";
import { money } from "./format";

export const STARTERS = ["Track my order", "Delivery and payment", "Find my size", "What should I wear?"];
const STOP = new Set("the and for with have you your are can show want need looking find any some what which how much does this that from".split(" "));
const hasPhone = !BRAND.phone.includes("X");

// Well-known routes and the altitude band they reach.
const TREKS = [
  ["summit", ["island peak", "mera", "lobuche", "summit", "peak climb", "expedition", "mountaineer"]],
  ["pass", ["thorong", "base camp", "everest", "ebc", "abc", "gokyo", "annapurna", "manaslu", "kala patthar", "high pass"]],
  ["trail", ["poon hill", "ghorepani", "langtang", "mardi", "tea house", "teahouse"]],
  ["valley", ["kathmandu", "valley", "day hike", "nagarkot", "chandragiri", "city", "everyday"]],
];

// Whole words only, so "hi" never matches "this". A plural counts as the same word.
const has = (text, ...words) => words.some((w) => new RegExp(`\\b${w}(s|es)?\\b`).test(text));

const contactLinks = () => [
  { team: true, label: "Message the team" },
  ...(whatsappUrl ? [{ href: whatsappUrl, label: "Chat on WhatsApp" }] : []),
  ...(hasPhone ? [{ href: `tel:${BRAND.phone.replace(/\s/g, "")}`, label: "Call us" }] : []),
  { href: BRAND.instagram, label: "Message on Instagram" },
  { href: `mailto:${BRAND.email}`, label: "Email us" },
];

function sizeFor(chest) {
  return SIZE_CHART.find((row) => chest <= row.chestMax);
}

const singular = (w) => w.replace(/s$/, "");

function matchProducts(text, products) {
  const words = text.split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !STOP.has(w));
  if (!words.length) return [];
  return products
    .map((p) => {
      const hay = `${p.name} ${p.section} ${p.category}`.toLowerCase().split(/[^a-z0-9]+/).map(singular);
      return { p, score: words.filter((w) => hay.includes(singular(w))).length };
    })
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score)
    .map((x) => x.p);
}

async function orderReply(text, user) {
  if (!user) return { text: "Sign in and I can show you where your order is.", links: [{ to: "/login?next=/account", label: "Sign in" }] };
  const orders = await api.myOrders();
  if (!orders.length) return { text: "You don't have any orders yet. When you place one, you can follow it here.", links: [{ to: "/shop", label: "Browse the shop" }] };
  const number = text.match(/skr-[a-z0-9]+/)?.[0];
  const order = number ? orders.find((o) => o.number.toLowerCase() === number) : orders[0];
  if (!order) return { text: `I can't find ${number.toUpperCase()} on your account. Check the number, or see all your orders.`, links: [{ to: "/account", label: "My orders" }] };
  return { text: `Order ${order.number} is: ${order.status}. Total ${money(order.total)}.`, links: [{ to: "/account", label: "All my orders" }] };
}

function wearReply(bandId, products) {
  const band = BANDS.find((b) => b.id === bandId);
  const picks = products.filter((p) => p.stock > 0 && (bandId === "valley" || p.altitude >= band.min)).slice(0, 3);
  const route = `That's our ${band.name} level (${band.min.toLocaleString("en-IN")}–${band.max.toLocaleString("en-IN")} m).`;
  if (!picks.length) return { text: `${route} New pieces for it are on the way.`, links: contactLinks().slice(0, 1) };
  return { text: `${route} These are a good start. Treat altitude ratings as a guide, and layer up for the season.`, products: picks, links: [{ to: `/shop?band=${bandId}`, label: "See everything for this level" }] };
}

export async function reply(raw, { products, user }) {
  const text = raw.trim().toLowerCase();

  if (has(text, "human", "person", "agent", "staff", "talk to", "speak", "call", "contact", "phone", "whatsapp", "email", "instagram")) {
    return { text: "Happy to connect you with the team.", links: contactLinks() };
  }
  if (has(text, "my address", "delivery address")) {
    return { text: "You can change your saved address in your account. For an order already placed, message the team.", links: [{ to: "/account", label: "My account" }, ...contactLinks().slice(0, 1)] };
  }
  if (has(text, "where are you", "where is your", "location", "address", "shop near", "shop in", "your shop", "map", "visit", "store")) {
    return { text: `We're at ${BRAND.address}.`, links: [{ to: "/about", label: "See the map" }] };
  }
  if (has(text, "track", "tracking", "my order", "order status", "where is my", "parcel") || /skr-[a-z0-9]+/.test(text)) return orderReply(text, user);
  if (has(text, "exchange", "return", "refund", "wrong size", "swap")) {
    return { text: "You get a 7-day size exchange. Message us within 7 days of delivery with your order number, and keep the tags on and the item unworn.", links: [{ to: "/help/shipping", label: "Delivery and returns" }] };
  }
  if (has(text, "esewa", "khalti", "card", "online payment")) {
    return { text: "Online payment with eSewa and Khalti is coming soon. For now, pay cash or by QR to the rider when your parcel arrives." };
  }
  if (has(text, "delivery", "deliver", "delivered", "shipping", "ship", "how long", "arrive", "payment", "pay", "paying", "cod", "cash", "qr")) {
    return { text: `Pay cash or by QR to the rider when your parcel arrives, so there's nothing to pay first. Kathmandu valley usually takes 1–2 working days, other cities 3–5. Delivery is ${money(SHIPPING_FEE)}, or free over ${money(FREE_SHIPPING_OVER)}.`, links: [{ to: "/help/shipping", label: "Delivery and returns" }] };
  }

  if (has(text, "size", "sizing", "fit", "chest", "measure", "measurement")) {
    const said = text.match(/(\d{2,3})\s*(inch|in\b|")?/);
    const chest = said ? Math.round(Number(said[1]) * (said[2] ? 2.54 : 1)) : null;
    if (chest >= 70 && chest <= 140) {
      const row = sizeFor(chest);
      if (row) return { text: `For a ${chest} cm chest, size ${row.size} should fit. If you're between sizes and plan to layer a fleece, size up.`, links: [{ to: "/help/sizing", label: "Full size chart" }] };
      return { text: `${chest} cm is above our largest size. Message the team and we'll help.`, links: contactLinks().slice(0, 1) };
    }
    return { text: "Tell me your chest size in cm, for example “chest 98”, and I'll suggest a size.", links: [{ to: "/help/sizing", label: "Full size chart" }] };
  }

  const trek = TREKS.find(([, names]) => has(text, ...names));
  if (trek) return wearReply(trek[0], products);
  if (has(text, "wear", "recommend", "suggest", "trek", "hike", "going to", "altitude", "cold", "warm")) {
    return { text: "Happy to help. Where are you going?", chips: ["Kathmandu walks", "Poon Hill", "Everest Base Camp", "Island Peak"] };
  }

  const found = matchProducts(text, products);
  if (found.length) {
    const live = found.filter((p) => p.stock > 0);
    if (!live.length) return { text: `${found[0].name} is sold out right now.`, links: contactLinks().slice(0, 1) };
    return { text: live.length === 1 ? "Here's what I found." : `I found ${live.length} ${live.length === 1 ? "piece" : "pieces"}.`, products: live.slice(0, 3) };
  }
  if (has(text, "product", "jacket", "shop", "buy", "price", "cost", "fleece", "pant", "glove", "beanie", "sale", "stock")) {
    return products.length
      ? { text: "I couldn't find that. Here's the full range.", links: [{ to: "/shop", label: "Browse the shop" }] }
      : { text: "New pieces are being added right now. Check back soon, or message the team.", links: contactLinks().slice(0, 1) };
  }

  if (has(text, "thank", "dhanyabad", "great", "perfect")) return { text: "You're welcome. Happy trails!" };
  if (has(text, "namaste", "hello", "hi", "hey", "good morning", "good evening")) return { text: "Namaste! What can I help you with?", chips: STARTERS };

  return { text: "I'm not sure about that one. Pick a topic, or ask the team.", chips: STARTERS, links: contactLinks().slice(0, 1) };
}
