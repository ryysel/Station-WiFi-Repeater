/* Diagnostic for Linux 4.9/5.4/5.15 nl80211_set_interface on managed interfaces only.
 * MNTR_FLAGS on a non-monitor is rejected after nl80211_valid_4addr, before
 * cfg80211_change_iface. Neither request is intended to change anything.
 * Refuse to probe unless the control returns -EINVAL. */
#include <errno.h>
#include <linux/genetlink.h>
#include <linux/nl80211.h>
#include <net/if.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

struct request {
    struct nlmsghdr n;
    struct genlmsghdr g;
    unsigned char data[128];
};
static int fd;
static unsigned seq;
static void fail(const char *s) { perror(s); exit(2); }
static void add(struct request *r, unsigned type, const void *value, size_t size) {
    unsigned off = NLMSG_ALIGN(r->n.nlmsg_len);
    if (off + NLA_ALIGN(NLA_HDRLEN + size) > sizeof *r) abort();
    struct nlattr *a = (void *)((char *)r + off);
    a->nla_type = type;
    a->nla_len = NLA_HDRLEN + size;
    if (size) memcpy((char *)a + NLA_HDRLEN, value, size);
    r->n.nlmsg_len = off + NLA_ALIGN(a->nla_len);
}
static int exchange(struct request *r, int family, int cmd) {
    struct sockaddr_nl kernel = {.nl_family = AF_NETLINK};
    r->n.nlmsg_type = family;
    r->n.nlmsg_flags = NLM_F_REQUEST | (cmd == NL80211_CMD_SET_INTERFACE && family != GENL_ID_CTRL ? NLM_F_ACK : 0);
    r->n.nlmsg_seq = ++seq;
    r->g.cmd = cmd;
    r->g.version = 1;
    if (sendto(fd, r, r->n.nlmsg_len, 0, (void *)&kernel, sizeof kernel) < 0) fail("send");
    uint32_t buf[4096];
    int len = recv(fd, buf, sizeof buf, 0);
    if (len < 0) fail("recv");
    struct nlmsghdr *n = (void *)buf;
    if (!NLMSG_OK(n, len) || n->nlmsg_seq != seq) exit(2);
    if (n->nlmsg_type == NLMSG_ERROR && n->nlmsg_len >= NLMSG_LENGTH(sizeof(struct nlmsgerr)))
        return ((struct nlmsgerr *)NLMSG_DATA(n))->error;
    if (n->nlmsg_type != family) exit(2);
    unsigned off = NLMSG_HDRLEN + GENL_HDRLEN;
    while (off + NLA_HDRLEN <= n->nlmsg_len) {
        struct nlattr *a = (void *)((char *)n + off);
        if (a->nla_len < NLA_HDRLEN || off + a->nla_len > n->nlmsg_len) exit(2);
        if (family != GENL_ID_CTRL && cmd == NL80211_CMD_GET_INTERFACE &&
            a->nla_type == NL80211_ATTR_IFTYPE && a->nla_len == NLA_HDRLEN+4) {
            uint32_t type;
            memcpy(&type, (char *)a + NLA_HDRLEN, 4);
            return type == NL80211_IFTYPE_STATION ? 1 : -1;
        }
        if (family == GENL_ID_CTRL && a->nla_type == CTRL_ATTR_FAMILY_ID && a->nla_len == NLA_HDRLEN+2) {
            uint16_t id;
            memcpy(&id, (char *)a + NLA_HDRLEN, 2);
            return id;
        }
        off += NLA_ALIGN(a->nla_len);
    }
    exit(2);
}
static int managed(int family, uint32_t index) {
    struct request r = {.n.nlmsg_len = NLMSG_HDRLEN + GENL_HDRLEN};
    add(&r, NL80211_ATTR_IFINDEX, &index, sizeof index);
    return exchange(&r, family, NL80211_CMD_GET_INTERFACE) == 1;
}
static int check(int family, uint32_t index, uint8_t on) {
    struct request r = {.n.nlmsg_len = NLMSG_HDRLEN + GENL_HDRLEN};
    add(&r, NL80211_ATTR_IFINDEX, &index, sizeof index);
    add(&r, NL80211_ATTR_4ADDR, &on, sizeof on);
    add(&r, NL80211_ATTR_MNTR_FLAGS | NLA_F_NESTED, NULL, 0);
    return exchange(&r, family, NL80211_CMD_SET_INTERFACE);
}
int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "wlan0") && strcmp(argv[1], "p2p0"))) return 2;
    unsigned idx = if_nametoindex(argv[1]);
    if (!idx) fail("interface");
    fd = socket(AF_NETLINK, SOCK_RAW, NETLINK_GENERIC);
    if (fd < 0) fail("socket");
    struct timeval t = {.tv_sec=2};
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t)) fail("timeout");
    struct request r = {.n.nlmsg_len = NLMSG_HDRLEN + GENL_HDRLEN};
    add(&r, CTRL_ATTR_FAMILY_NAME, "nl80211", sizeof "nl80211");
    int family = exchange(&r, GENL_ID_CTRL, CTRL_CMD_GETFAMILY);
    if (family <= GENL_ID_CTRL || !managed(family, idx)) return 2;
    int control = check(family, idx, 0);
    printf("%s ifindex=%u control=%d", argv[1], idx, control);
    if (control != -EINVAL || !managed(family, idx)) { puts(" skipped"); return 2; }
    int enabled = check(family, idx, 1);
    printf(" guarded_4addr=%d\n", enabled);
    close(fd);
    return enabled == -EOPNOTSUPP ? 0 : enabled == -EINVAL ? 10 : 2;
}
