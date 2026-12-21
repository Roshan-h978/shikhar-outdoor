from django.urls import path
from . import password_reset, views

urlpatterns = [
    # Auth
    path("health/",          views.health),
    path("token/refresh/",   views.ThrottledTokenRefreshView.as_view()),
    path("register/",        views.RegisterView.as_view()),
    path("login/",           views.LoginView.as_view()),
    path("logout/",          views.LogoutView.as_view()),
    path("google-login/",    views.GoogleLoginView.as_view()),
    path("profile/",         views.ProfileView.as_view()),
    path("profile/extended/", views.UserProfileView.as_view()),
    path("change-password/", views.ChangePasswordView.as_view()),
    path("password-reset/",          password_reset.PasswordResetRequestView.as_view()),
    path("password-reset/confirm/",  password_reset.PasswordResetConfirmView.as_view()),

    # Two-step sign-in (authenticator app)
    path("login/mfa/",          views.MfaVerifyView.as_view()),
    path("mfa/",                views.MfaStatusView.as_view()),
    path("mfa/setup/",          views.MfaSetupView.as_view()),
    path("mfa/enable/",         views.MfaEnableView.as_view()),
    path("mfa/disable/",        views.MfaDisableView.as_view()),
    path("mfa/recovery-codes/", views.MfaRecoveryCodesView.as_view()),
    path("users/",           views.UserListView.as_view()),
    path("users/<int:pk>/",  views.UserDetailView.as_view()),

    # Categories ("For"), types (sections) and sub-types
    path("taxonomy/",                     views.TaxonomyView.as_view()),
    path("categories/",                   views.CategoryListView.as_view()),
    path("categories/<int:pk>/",          views.CategoryDetailView.as_view()),
    path("sections/",                     views.SectionListView.as_view()),
    path("sections/<int:pk>/",            views.SectionDetailView.as_view()),
    path("sections/<int:pk>/subsections/", views.SubSectionListView.as_view()),
    path("subsections/<int:pk>/",         views.SubSectionDetailView.as_view()),

    # Products
    path("products/",          views.ProductListView.as_view()),
    path("add-product/",       views.AddProductView.as_view()),
    path("products/<int:pk>/", views.ProductDetailView.as_view()),
    path("products/<int:pk>/images/", views.ProductImageUploadView.as_view()),
    path("products/<int:pk>/reviews/", views.ReviewListCreateView.as_view()),

    # Cart
    path("cart/",                    views.CartView.as_view()),
    path("cart/items/",              views.CartItemListView.as_view()),

    # Orders
    path("orders/",                views.OrderListCreateView.as_view()),
    path("admin/orders/",          views.AdminOrderListView.as_view()),
    path("admin/orders/<int:pk>/", views.AdminOrderUpdateView.as_view()),

    # Home page slider
    path("hero-images/", views.HeroImageListView.as_view()),
    path("hero-images/<int:pk>/", views.HeroImageDetailView.as_view()),

    # Journal
    path("blog/", views.BlogListView.as_view()),
    path("blog/<slug:slug>/", views.BlogDetailView.as_view()),

    # Customer messages
    path("support/",                 views.SupportSendView.as_view()),
    path("support/thread/",          views.SupportThreadView.as_view()),
    path("admin/support/",           views.AdminSupportListView.as_view()),
    path("admin/support/<int:pk>/",  views.AdminSupportDetailView.as_view()),

    # Audit log (admins, read-only)
    path("admin/audit/",             views.AdminAuditLogView.as_view()),

    # Shop the look
    path("looks/",          views.LookListCreateView.as_view()),
    path("looks/<int:pk>/", views.LookDetailView.as_view()),
]