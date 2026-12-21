// Live mode: talks to the Django REST API.
import { http, revokeRefresh, tokens } from "./http";
import { blogFromApi, productFromApi, orderFromApi, taxonomyFromApi, threadFromApi, userFromApi, productToForm } from "./normalize";

const seg = encodeURIComponent;

async function allPages(path) {
  const out = [];
  let url = path + (path.includes("?") ? "&" : "?") + "page_size=100";
  for (let i = 0; i < 10 && url; i++) {
    const data = await http(url);
    if (Array.isArray(data)) return data;
    out.push(...(data.results || []));
    if (!data.next) break;
    const next = new URL(data.next);
    url = next.pathname.replace(/^.*\/api\//, "") + next.search;
  }
  return out;
}

// A lost response doesn't mean a lost order. The server empties the cart in the same
// transaction that creates the order, so an empty cart means it went through, and
// reporting a failure would invite the customer to order twice.
async function submitOrder(shipping) {
  try {
    return orderFromApi(await http("orders/", { method: "POST", body: shipping }));
  } catch (e) {
    if (e.status !== 0 && e.status < 500) throw e;
    const cart = await http("cart/").catch(() => null);
    if (cart?.items?.length !== 0) throw e;
    const [latest] = await http("orders/").catch(() => []);
    if (!latest) throw e;
    return orderFromApi(latest);
  }
}

export const remote = {
  // ---- auth ----
  // Password or Google may answer "now the authenticator code" instead of signing in.
  async login(email, password) {
    const d = await http("login/", { method: "POST", auth: false, body: { username: email, password } });
    if (d.mfa_required) return { needsCode: true, mfaToken: d.mfa_token };
    tokens.set(d.access, d.refresh);
    return userFromApi(d.user);
  },
  async verifyMfa(mfaToken, code) {
    const d = await http("login/mfa/", { method: "POST", auth: false, body: { mfa_token: mfaToken, code } });
    tokens.set(d.access, d.refresh);
    return { user: userFromApi(d.user), recoveryCodesLeft: d.recovery_codes_left };
  },
  async register({ email, password, firstName, lastName }) {
    const d = await http("register/", { method: "POST", auth: false, body: { email, password, first_name: firstName, last_name: lastName } });
    if (d && d.access) { tokens.set(d.access, d.refresh); return userFromApi(d.user); }
    return remote.login(email, password);
  },
  // Forgotten password: always answers the same, whether or not the email has an account.
  async requestPasswordReset(email) {
    const d = await http("password-reset/", { method: "POST", auth: false, body: { email } });
    return d.detail;
  },
  async confirmPasswordReset(uid, token, newPassword) {
    const d = await http("password-reset/confirm/", { method: "POST", auth: false, body: { uid, token, new_password: newPassword } });
    return d.detail;
  },
  async googleLogin(credential) {
    const d = await http("google-login/", { method: "POST", auth: false, body: { token: credential } });
    if (d.mfa_required) return { needsCode: true, mfaToken: d.mfa_token };
    tokens.set(d.access, d.refresh);
    return userFromApi(d.user);
  },
  async me() {
    if (!tokens.access) return null;
    try { return userFromApi(await http("profile/")); }
    catch (e) {
      if (e.status !== 401) throw e; // a server or network problem says nothing about the session
      tokens.clear();
      return null;
    }
  },
  logout() {
    const { refresh } = tokens;
    tokens.clear(); // first, so a refresh already in flight can't write tokens back
    if (refresh) revokeRefresh(refresh);
  },
  // ---- two-step sign-in settings (admins) ----
  async mfaStatus() { return http("mfa/"); },
  async mfaSetup() { return http("mfa/setup/", { method: "POST" }); },
  async mfaEnable(code) {
    const d = await http("mfa/enable/", { method: "POST", body: { code } });
    tokens.set(d.access, d.refresh); // the old session was signed out; this one passed the code
    return { user: userFromApi(d.user), recoveryCodes: d.recovery_codes };
  },
  async mfaDisable(code) {
    const d = await http("mfa/disable/", { method: "POST", body: { code } });
    tokens.set(d.access, d.refresh);
    return userFromApi(d.user);
  },
  async mfaRecoveryCodes(code) { return (await http("mfa/recovery-codes/", { method: "POST", body: { code } })).recovery_codes; },

  async updateMe({ firstName, lastName }) {
    return userFromApi(await http("profile/", { method: "PATCH", body: { first_name: firstName, last_name: lastName } }));
  },
  async getAddress() {
    const p = await http("profile/extended/");
    return { phone: p.phone, address: p.address_line, city: p.city };
  },
  async saveAddress({ phone, address, city }) {
    await http("profile/extended/", { method: "PATCH", body: { phone, address_line: address, city, country: "Nepal" } });
  },

  // ---- home page slider ----
  async heroImages() { return http("hero-images/"); },
  async addHeroImages(files) {
    const f = new FormData();
    files.forEach((file) => f.append("images", file));
    return http("hero-images/", { method: "POST", form: f });
  },
  async deleteHeroImage(id) { return http(`hero-images/${seg(id)}/`, { method: "DELETE" }); },

  // ---- journal ----
  async blogPosts({ all } = {}) { return (await http(all ? "blog/?all=1" : "blog/")).map(blogFromApi); },
  async blogPost(slug) { return blogFromApi(await http(`blog/${seg(slug)}/`)); },
  async saveBlogPost(post, cover, removeCover) {
    const f = new FormData();
    f.append("title", post.title);
    f.append("excerpt", post.excerpt || "");
    f.append("content", post.content);
    f.append("published", post.published ? "true" : "false");
    if (cover) f.append("cover", cover);
    if (removeCover) f.append("remove_cover", "1");
    return http(post.slug ? `blog/${seg(post.slug)}/` : "blog/", { method: post.slug ? "PATCH" : "POST", form: f });
  },
  async deleteBlogPost(slug) { await http(`blog/${seg(slug)}/`, { method: "DELETE" }); },

  // ---- categories ("For"), types and sub-types ----
  async taxonomy() { return taxonomyFromApi(await http("taxonomy/")); },
  async addCategory(name) { return taxonomyFromApi(await http("categories/", { method: "POST", body: { name } })); },
  async renameCategory(id, name) { return taxonomyFromApi(await http(`categories/${seg(id)}/`, { method: "PATCH", body: { name } })); },
  async deleteCategory(id) { return taxonomyFromApi(await http(`categories/${seg(id)}/`, { method: "DELETE" })); },
  async addSection(name) { return taxonomyFromApi(await http("sections/", { method: "POST", body: { name } })); },
  async renameSection(id, name) { return taxonomyFromApi(await http(`sections/${seg(id)}/`, { method: "PATCH", body: { name } })); },
  async deleteSection(id) { return taxonomyFromApi(await http(`sections/${seg(id)}/`, { method: "DELETE" })); },
  async addSubSection(sectionId, name) { return taxonomyFromApi(await http(`sections/${seg(sectionId)}/subsections/`, { method: "POST", body: { name } })); },
  async renameSubSection(id, name) { return taxonomyFromApi(await http(`subsections/${seg(id)}/`, { method: "PATCH", body: { name } })); },
  async deleteSubSection(id) { return taxonomyFromApi(await http(`subsections/${seg(id)}/`, { method: "DELETE" })); },

  // ---- catalogue ----
  async products() { return (await allPages("products/")).map(productFromApi); },
  async product(id) { return productFromApi(await http(`products/${seg(id)}/`)); },
  async reviews(id) {
    const r = await http(`products/${seg(id)}/reviews/`);
    return r.map((x) => ({ id: x.id, author: x.author, rating: x.rating, text: x.text, date: x.date }));
  },
  async addReview(id, review) { return http(`products/${seg(id)}/reviews/`, { method: "POST", body: review }); },

  // ---- checkout & orders ----
  async placeOrder({ items, shipping }) {
    // The cart lives in the browser; copy it to the server cart, then place the order.
    await http("cart/", { method: "DELETE" });
    try {
      for (const it of items) {
        const color = it.color && !it.color.fallback ? it.color.name : undefined;
        await http("cart/items/", { method: "POST", body: { product_id: it.productId, size: it.size, color, quantity: it.qty } });
      }
      return await submitOrder(shipping);
    } catch (e) {
      // The browser bag is untouched, so the customer can fix it and try again from a clean slate.
      await http("cart/", { method: "DELETE" }).catch(() => {});
      throw e;
    }
  },
  async myOrders() { return (await http("orders/")).map(orderFromApi); },

  // ---- admin ----
  // ---- customer messages ----
  async supportSend(fields) { return threadFromApi(await http("support/", { method: "POST", body: fields })); },
  async supportThread(token) { return threadFromApi(await http("support/thread/", { method: "POST", body: { token } })); },
  async adminSupport() { return (await http("admin/support/")).map(threadFromApi); },
  async adminSupportReply(id, text) { await http(`admin/support/${seg(id)}/`, { method: "POST", body: { text } }); },
  async adminSupportRead(id) { await http(`admin/support/${seg(id)}/`, { method: "PATCH" }); },
  async adminSupportDelete(id) { await http(`admin/support/${seg(id)}/`, { method: "DELETE" }); },

  async adminOrders() { return (await allPages("admin/orders/")).map(orderFromApi); },
  async setOrderStatus(id, status) { return orderFromApi(await http(`admin/orders/${seg(id)}/`, { method: "PATCH", body: { status } })); },
  async createProduct(p, files) { return productFromApi(await http("add-product/", { method: "POST", form: productToForm(p, files) })); },
  async updateProduct(id, p, files = []) {
    const saved = await http(`products/${seg(id)}/`, { method: "PATCH", form: productToForm(p) });
    if (files.length) {
      const f = new FormData();
      files.forEach((file) => f.append("images", file));
      await http(`products/${seg(id)}/images/`, { method: "POST", form: f });
      return remote.product(id);
    }
    return productFromApi(saved);
  },
  async deleteProduct(id) { await http(`products/${seg(id)}/`, { method: "DELETE" }); },
  async deleteImage(id, imageId) { await http(`products/${seg(id)}/images/`, { method: "DELETE", body: { image_id: imageId } }); },
  async looks() {
    const list = await http("looks/");
    return list.map((l) => ({ id: l.id, title: l.title, intro: l.intro, photo: l.photo, pieces: (l.pieces || []).map((x) => ({ productId: x.product_id, color: x.color })) }));
  },
  async saveLook(look, photoFile) {
    const f = new FormData();
    f.append("title", look.title);
    f.append("intro", look.intro || "");
    f.append("pieces", JSON.stringify(look.pieces.map((x) => ({ product_id: x.productId, color: x.color }))));
    if (photoFile) f.append("photo", photoFile);
    else if (look.id && !look.photo) f.append("photo", "");
    return http(look.id ? `looks/${seg(look.id)}/` : "looks/", { method: look.id ? "PATCH" : "POST", form: f });
  },
  async deleteLook(id) { await http(`looks/${seg(id)}/`, { method: "DELETE" }); },
  async auditLog({ action = "", failed = false, page = 1 } = {}) {
    const q = new URLSearchParams({ page: String(page) });
    if (action) q.set("action", action);
    if (failed) q.set("failed", "1");
    const d = await http(`admin/audit/?${q}`);
    return {
      next: d.next, previous: d.previous,
      results: d.results.map((e) => ({ id: e.id, createdAt: e.created_at, actor: e.actor, action: e.action, target: e.target, ip: e.ip, success: e.success, details: e.details })),
    };
  },
  async deleteCustomer(id) { await http(`users/${seg(id)}/`, { method: "DELETE" }); },
  async customers() {
    return (await allPages("users/")).map((u) => ({ ...userFromApi(u), joined: u.date_joined }));
  },
};
