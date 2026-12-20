"""Verified constants, endpoints, minisign keys, and safety whitelists."""

from __future__ import annotations

APP_ID = "net.cobbleworld.LauncherLinux"
LAUNCHER_BRAND = "CobbleWorld-Linux"
COMPAT_LAUNCHER_VERSION = "1.1.6"
DEFAULT_SERVER = "cobbleworld.net"
DEFAULT_SERVER_PORT = 25565

# Official CobbleWorld manifest endpoints
LAUNCHER_MANIFEST_URL = "https://packs.cobbleworld.net/launcher/launcher.json"
LAUNCHER_MANIFEST_SIG_URL = "https://packs.cobbleworld.net/launcher/launcher.json.minisig"
PACK_BASE_URL = "https://packs.cobbleworld.net/launcher/"
DEFAULT_NEWS_URL = "https://packs.cobbleworld.net/launcher/news.json"

# Minisign public keys used to verify launcher.json and news.json signatures
MINISIGN_PUBLIC_KEYS = (
    "RWQn2sxhEOb8FwhxFYlJOdYWdJ5PSn51t13m8vLJibmAv5j8wn0ppxCA",
    "RWQHo1CCDrYbD6wHR4zq1u9VkeKc81i+pB0OcQkN9Y6PFriXj8AS4am5",
)
EXPECTED_LAUNCHER_TRUSTED_COMMENT = "cobbleworld-role:launcher.json"
EXPECTED_NEWS_TRUSTED_COMMENT = "cobbleworld-role:news.json"

# Official Adoptium API for Temurin 21 JRE (Linux)
ADOPTIUM_API_TEMPLATE = (
    "https://api.adoptium.net/v3/assets/latest/21/hotspot"
    "?architecture={arch}&image_type=jre&os=linux&vendor=eclipse"
)

# Verified Mojang / Microsoft public authentication endpoints
MS_OAUTH_AUTHORIZE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize"
MS_OAUTH_TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
MS_OAUTH_SCOPE = "XboxLive.signin offline_access"
# Default public OAuth2 PKCE client ID (can be overridden in launcher-settings.json)
DEFAULT_MS_CLIENT_ID = "37ee2347-4b59-4702-86e5-705353b00dde"
XBOX_AUTH_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTH_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_XBOX_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_ENTITLEMENTS_URL = "https://api.minecraftservices.com/entitlements/mcstore"
MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
MC_RESOURCES_BASE_URL = "https://resources.download.minecraft.net"

# Default recommended RAM (from launcher.json)
DEFAULT_RAM_MB = 6144
MIN_RAM_MB = 2048
MAX_RAM_MB = 32768
MAX_EXTRA_JVM_ARGS = 32
LOW_MEMORY_THRESHOLD_MB = 8192

# G1 periodic heap-shrinking flags removed in Launcher 1.1.5 low-memory mode
LOW_MEMORY_STRIPPED_G1_FLAGS = frozenset({
    "-XX:G1PeriodicGCInterval=15000",
    "-XX:MinHeapFreeRatio=10",
    "-XX:MaxHeapFreeRatio=30",
})

# Environment variables stripped before launching Java
BLOCKED_JAVA_ENV_VARS = (
    "JAVA_TOOL_OPTIONS",
    "JDK_JAVA_OPTIONS",
    "_JAVA_OPTIONS",
    "JDK_AOT_VM_OPTIONS",
    "CLASSPATH",
    "_JAVA_LAUNCHER_DEBUG",
    "OPENJ9_JAVA_OPTIONS",
    "IBM_JAVA_OPTIONS",
    "JAVA_OPTIONS",
)

# Allowed JVM -XX flags
ALLOWED_XX_BOOL_FLAGS = frozenset({
    "UseG1GC",
    "UseZGC",
    "ZGenerational",
    "UseShenandoahGC",
    "UseParallelGC",
    "AlwaysPreTouch",
    "UseStringDeduplication",
    "DisableExplicitGC",
    "ParallelRefProcEnabled",
    "UnlockExperimentalVMOptions",
    "UseLargePages",
    "UseNUMA",
    "PerfDisableSharedMem",
    "UseCompressedOops",
})

ALLOWED_XX_VALUE_FLAGS = frozenset({
    "MaxGCPauseMillis",
    "G1NewSizePercent",
    "G1MaxNewSizePercent",
    "G1ReservePercent",
    "G1HeapWastePercent",
    "G1MixedGCCountTarget",
    "G1MixedGCLiveThresholdPercent",
    "G1HeapRegionSize",
    "InitiatingHeapOccupancyPercent",
    "G1RSetUpdatingPauseTimePercent",
    "G1PeriodicGCInterval",
    "MinHeapFreeRatio",
    "MaxHeapFreeRatio",
    "SurvivorRatio",
    "MaxTenuringThreshold",
    "ParallelGCThreads",
    "ConcGCThreads",
    "MaxInlineLevel",
    "ReservedCodeCacheSize",
})

# Allowed download hosts for modpack/Minecraft/Java integrity
ALLOWED_HTTPS_HOSTS = frozenset({
    "packs.cobbleworld.net",
    "cdn.modrinth.com",
    "piston-data.mojang.com",
    "piston-meta.mojang.com",
    "libraries.minecraft.net",
    "resources.download.minecraft.net",
    "maven.fabricmc.net",
    "api.adoptium.net",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})

HTTP_USER_AGENT = "CobbleWorld-Launcher-Linux/1.1.6"
