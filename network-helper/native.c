/* Thin MiniUPnPc adapter. All discovery, IGD parsing and SOAP belong to MiniUPnPc. */
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <winsock2.h>
#endif
#ifdef NH_VENDOR
#include "miniupnpc.h"
#include "upnpcommands.h"
#else
#include <miniupnpc/miniupnpc.h>
#include <miniupnpc/upnpcommands.h>
#endif
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

#if MINIUPNPC_API_VERSION < 21
#error MiniUPnPc 2.3.3 / API21 or newer is required
#endif

struct gateway {
    struct UPNPUrls urls;
    struct IGDdatas data;
    char lan[64];
};

EXPORT void nh_close(struct gateway *g) {
    if (g) { FreeUPNPUrls(&g->urls); free(g); }
#ifdef _WIN32
    WSACleanup();
#endif
}

EXPORT struct gateway *nh_discover(const char *multicast_interface, int *result) {
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa)) { *result = -101; return NULL; }
#endif
    struct gateway *g = calloc(1, sizeof(*g));
    struct UPNPDev *devices;
    char wan[64];
    int error = 0;
    if (!g) { *result = -102; nh_close(NULL); return NULL; }
    devices = upnpDiscover(2000, multicast_interface, NULL, 0, 0, 2, &error);
    if (!devices) { *result = error; nh_close(g); return NULL; }
    *result = UPNP_GetValidIGD(devices, &g->urls, &g->data,
                             g->lan, sizeof(g->lan), wan, sizeof(wan));
    freeUPNPDevlist(devices);
    /* MiniUPnPc 2.2+ distinguishes connected IGDs with private WAN addresses. */
    if ((*result != 1 && *result != 2) || !UPNPIGD_IsConnected(&g->urls, &g->data)) {
        *result = 3; nh_close(g); return NULL;
    }
    return g;
}

EXPORT const char *nh_lan(struct gateway *g) { return g->lan; }
EXPORT const char *nh_url(struct gateway *g) { return g->urls.controlURL; }

EXPORT int nh_wan(struct gateway *g, char *ip) {
    return UPNP_GetExternalIPAddress(g->urls.controlURL,
                                    g->data.first.servicetype, ip);
}

EXPORT int nh_get(struct gateway *g, int port, const char *protocol,
           char *client, char *internal, char *description,
           char *enabled, char *duration) {
    char external[6];
    snprintf(external, sizeof(external), "%d", port);
    int result = UPNP_GetSpecificPortMappingEntry(g->urls.controlURL,
        g->data.first.servicetype, external, protocol, "", client,
        internal, description, enabled, duration);
    /* Some IGDs return an empty successful SOAP body for a missing entry
       while the table is nonempty. Only a complete enumeration ending in
       713 can establish absence; all ambiguous replies remain errors. */
    if (result == UPNPCOMMAND_UNKNOWN_ERROR) {
        unsigned int i;
        for (i = 0; i < 4096; ++i) {
            char index[12], ext[6] = "", proto[4] = "", host[64] = "";
            char ic[16] = "", ip[6] = "", desc[80] = "", en[4] = "", dur[16] = "";
            char *end;
            long ext_number;
            int r;
            snprintf(index, sizeof(index), "%u", i);
            r = UPNP_GetGenericPortMappingEntryExt(g->urls.controlURL,
                g->data.first.servicetype, index, ext, ic, ip, proto, desc,
                sizeof(desc), en, host, sizeof(host), dur);
            if (r == 713) return 714;
            if (r != 0 || !ext[0] || !proto[0] || !ic[0] || !ip[0]) return result;
            ext_number = strtol(ext, &end, 10);
            if (*end || ext_number < 1 || ext_number > 65535 ||
                (strcmp(proto, "TCP") != 0 && strcmp(proto, "UDP") != 0)) return result;
            if (ext_number == port && strcmp(proto, protocol) == 0)
                return result;
        }
    }
    return result;
}

EXPORT int nh_add(struct gateway *g, int port, const char *protocol,
           const char *client, const char *description, unsigned int lease) {
    char external[6], duration[16];
    snprintf(external, sizeof(external), "%d", port);
    snprintf(duration, sizeof(duration), "%u", lease);
    return UPNP_AddPortMapping(g->urls.controlURL, g->data.first.servicetype,
        external, external, client, description, protocol, "", duration);
}

EXPORT int nh_delete(struct gateway *g, int port, const char *protocol) {
    char external[6];
    snprintf(external, sizeof(external), "%d", port);
    return UPNP_DeletePortMapping(g->urls.controlURL,
        g->data.first.servicetype, external, protocol, "");
}
