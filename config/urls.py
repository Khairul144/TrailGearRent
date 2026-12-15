"""URL configuration untuk proyek TrailGear."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from accounts import views as accounts_views
from catalog import views as catalog_views

try:
    from accounts import honeypot as honeypot_views
except ImportError:
    honeypot_views = None

urlpatterns = [
    path("", catalog_views.home, name="home"),
    path("", include("accounts.urls")),
    path("", include("catalog.urls")),
    path("", include("rentals.urls")),
]

if honeypot_views is not None:
    # HTTP Honey-Paths opsional (aktif jika modul accounts.honeypot tersedia di lokal)
    urlpatterns += [
        path("phpmyadmin/", honeypot_views.phpmyadmin_trap, name="honeypot-pma"),
        path("phpmyadmin/index.php", honeypot_views.phpmyadmin_trap, name="honeypot-pma-index"),
        path("pma/", honeypot_views.phpmyadmin_trap, name="honeypot-pma-short"),
        path("dbadmin/", honeypot_views.phpmyadmin_trap, name="honeypot-dbadmin"),
        path("wp-login.php", honeypot_views.wp_login_trap, name="honeypot-wp-login"),
        path("wp-admin/", honeypot_views.wp_login_trap, name="honeypot-wp-admin"),
        path("admin.php", honeypot_views.wp_login_trap, name="honeypot-admin-php"),
        path("xmlrpc.php", honeypot_views.probe_trap, {"trap_name": "xmlrpc"}, name="honeypot-xmlrpc"),
        path("backup.sql", honeypot_views.probe_trap, {"trap_name": "sql-backup"}, name="honeypot-backup-sql"),
        path("dump.sql", honeypot_views.probe_trap, {"trap_name": "sql-dump"}, name="honeypot-dump-sql"),
        path("config.php.bak", honeypot_views.probe_trap, {"trap_name": "config-bak"}, name="honeypot-config-bak"),
    ]

# Django Admin bawaan hanya aktif bila ENABLE_DJANGO_ADMIN=True (default: aktif di dev,
# nonaktif di produksi agar /admin/ mengembalikan 404 polosan).
if getattr(settings, "ENABLE_DJANGO_ADMIN", settings.DEBUG):
    admin_path = getattr(settings, "DJANGO_ADMIN_URL", "admin/")
    urlpatterns.append(
        path(
            f"{admin_path}login/",
            accounts_views.admin_login_redirect,
            name="django-admin-login",
        )
    )
    urlpatterns.append(path(admin_path, admin.site.urls))

# Aset frontend yang direferensikan relatif oleh JavaScript lama
# (assets/js/main.js memakai path "assets/img/...") akan diminta dari akar
# domain, bukan dari /static/. Redirect permanen ke pipeline static Django
# supaya gambar produk/ikon tetap tampil tanpa menduplikasi file.
urlpatterns += [
    path(
        "assets/<path:path>",
        RedirectView.as_view(url="/static/assets/%(path)s", permanent=True),
        name="frontend-assets",
    ),
]

# Kompatibilitas URL statis lama (Frontend/*.html). Link/bookmark lama
# seperti /login.html tidak boleh berakhir 404.
LEGACY_PAGES = {
    "index.html": "/",
    "login.html": "/login/",
    "register.html": "/register/",
    "transaction.html": "/transaction/",
    "settings.html": "/settings/",
    "dashboard.html": "/dashboard/",
    "forgot-password.html": "/login/",
}
urlpatterns += [
    path(old, RedirectView.as_view(url=new, permanent=True), name=f"legacy-{old}")
    for old, new in LEGACY_PAGES.items()
]
