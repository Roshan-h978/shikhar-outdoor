import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, HashRouter, MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import Header from "./components/Header";
import Footer from "./components/Footer";
import CartDrawer from "./components/CartDrawer";
import ChatBot from "./components/ChatBot";
import WhatsAppButton from "./components/WhatsAppButton";
import ErrorBoundary from "./components/ErrorBoundary";
import { PageSkeleton } from "./components/PageState";
import Home from "./pages/Home";
import Shop from "./pages/Shop";
import Product from "./pages/Product";
import Help, { NotFound } from "./pages/Help";
import { AuthProvider } from "./state/auth";
import { CartProvider } from "./state/cart";
import { CatalogProvider } from "./state/catalog";
import { ToastProvider } from "./state/toast";
import { WishlistProvider } from "./state/wishlist";
import { ROUTER } from "./lib/config";

const Checkout = lazy(() => import("./pages/Checkout"));
const Login = lazy(() => import("./pages/Login"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const Account = lazy(() => import("./pages/Account"));
const Looks = lazy(() => import("./pages/Looks"));
const About = lazy(() => import("./pages/About"));
const Blog = lazy(() => import("./pages/Blog"));
const BlogPost = lazy(() => import("./pages/BlogPost"));
const Admin = lazy(() => import("./pages/Admin"));

function ScrollTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}

const Router = ROUTER === "hash" ? HashRouter : ROUTER === "memory" ? MemoryRouter : BrowserRouter;

export default function App() {
  return (
    <Router>
      <ToastProvider>
        <AuthProvider>
          <CatalogProvider>
            <CartProvider>
             <WishlistProvider>
              <ScrollTop />
              <a href="#main" className="skip">Skip to content</a>
              <Header />
              <main id="main">
                <ErrorBoundary>
                  <Suspense fallback={<PageSkeleton />}>
                    <Routes>
                      <Route path="/" element={<Home />} />
                      <Route path="/shop" element={<Shop />} />
                      <Route path="/product/:id/:slug?" element={<Product />} />
                      <Route path="/looks" element={<Looks />} />
                      <Route path="/about" element={<About />} />
                      <Route path="/blog" element={<Blog />} />
                      <Route path="/blog/:slug" element={<BlogPost />} />
                      <Route path="/checkout" element={<Checkout />} />
                      <Route path="/login" element={<Login />} />
                      <Route path="/forgot-password" element={<ResetPassword />} />
                      <Route path="/reset-password" element={<ResetPassword />} />
                      <Route path="/account" element={<Account />} />
                      <Route path="/admin" element={<Admin />} />
                      <Route path="/help/:topic" element={<Help />} />
                      <Route path="*" element={<NotFound />} />
                    </Routes>
                  </Suspense>
                </ErrorBoundary>
              </main>
              <Footer />
              <CartDrawer />
              <WhatsAppButton />
              <ChatBot />
             </WishlistProvider>
            </CartProvider>
          </CatalogProvider>
        </AuthProvider>
      </ToastProvider>
    </Router>
  );
}
