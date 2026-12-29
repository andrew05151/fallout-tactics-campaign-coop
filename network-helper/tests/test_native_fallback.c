/* Offline adapter regression. No discovery, router requests or writes. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define UPNP_GetSpecificPortMappingEntry mock_specific
#define UPNP_GetGenericPortMappingEntryExt mock_generic
#include "../native.c"
#undef UPNP_GetSpecificPortMappingEntry
#undef UPNP_GetGenericPortMappingEntryExt

static int scenario, generic_calls;
int mock_specific(const char *url, const char *service, const char *external,
                  const char *protocol, const char *remote, char *client,
                  char *internal, char *description, char *enabled, char *duration) {
    (void)url; (void)service; (void)description; (void)enabled; (void)duration;
    assert(strcmp(external, "54321") == 0);
    assert(strcmp(protocol, "TCP") == 0 || strcmp(protocol, "UDP") == 0);
    assert(strcmp(remote, "") == 0);
    if (scenario == 0) return 714;
    if (scenario == 5) { strcpy(client, "192.0.2.1"); strcpy(internal, "54321"); return 0; }
    if (scenario == 6) return -3;
    if (scenario == 7) return 718;
    return -1;
}
int mock_generic(const char *url, const char *service, const char *index,
                 char *ext, char *client, char *internal, char *protocol,
                 char *description, size_t desc_len, char *enabled, char *host,
                 size_t host_len, char *duration) {
    (void)url; (void)service; (void)description; (void)desc_len;
    (void)enabled; (void)host_len; (void)duration;
    assert(atoi(index) == generic_calls++);
    if (scenario == 4) return -3;
    if (scenario == 8) return 714; /* Wrong end code must remain unknown. */
    if (scenario == 9) return 713; /* Empty table, explicit end. */
    if (scenario != 10 && scenario != 16 && strcmp(index, "0") != 0) return 713;
    if (scenario == 16 && generic_calls == 3) return 713;
    strcpy(ext, scenario == 2 || scenario == 11 || (scenario == 16 && generic_calls == 2)
                ? "54321" : scenario == 3 ? "bad" : "12345");
    strcpy(client, "192.0.2.1"); strcpy(internal, "12345");
    strcpy(protocol, scenario == 11 ? "UDP" : "TCP");
    if (scenario == 12) protocol[0] = '\0';
    if (scenario == 13) client[0] = '\0';
    if (scenario == 14) internal[0] = '\0';
    if (scenario == 15) strcpy(protocol, "ICM");
    if (scenario == 17) strcpy(ext, "65536");
    if (scenario == 18) strcpy(ext, "0");
    if (scenario == 19) strcpy(ext, "12x");
    strcpy(host, "192.0.2.2"); /* Scoped matching entries still prevent absence. */
    return 0;
}
int main(void) {
    struct gateway g = {0};
    char client[40], internal[6], desc[80], enabled[4], duration[16];
    int expected[] = {714,714,-1,-1,-1,0,-3,718,-1,714,-1,714,-1,-1,-1,-1,-1,-1,-1,-1};
    for (scenario = 0; scenario < 20; ++scenario) {
        generic_calls = 0;
        assert(nh_get(&g, 54321, "TCP", client, internal, desc, enabled, duration) == expected[scenario]);
        if (scenario == 0 || scenario == 5 || scenario == 6 || scenario == 7) assert(generic_calls == 0);
        if (scenario == 5) assert(strcmp(client, "192.0.2.1") == 0 && strcmp(internal, "54321") == 0);
        if (scenario == 10) assert(generic_calls == 4096);
        if (scenario == 16) assert(generic_calls == 2);
    }
    scenario = 11; generic_calls = 0;
    assert(nh_get(&g, 54321, "UDP", client, internal, desc, enabled, duration) == -1);
    puts("Native fallback: 21 offline scenarios PASS; no router writes.");
    return 0;
}
