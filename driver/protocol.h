/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef HPOMENLIGHT_PROTOCOL_H
#define HPOMENLIGHT_PROTOCOL_H

static inline int hpol_hex(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

/* Validate the complete frame before touching the caller's RGB buffer. */
static inline int hpol_parse_frame(const char *buf, unsigned long count,
                                   unsigned char *rgb)
{
    unsigned char parsed[12];
    int zone, channel, hi, lo, i;

    if (count != 27 && count != 28) return -1;
    if (count == 28 && buf[27] != '\n') return -1;
    for (zone = 0; zone < 4; zone++) {
        if (zone < 3 && buf[zone * 7 + 6] != ' ') return -1;
        for (channel = 0; channel < 3; channel++) {
            hi = hpol_hex(buf[zone * 7 + channel * 2]);
            lo = hpol_hex(buf[zone * 7 + channel * 2 + 1]);
            if (hi < 0 || lo < 0) return -1;
            parsed[zone * 3 + channel] = (hi << 4) | lo;
        }
    }
    for (i = 0; i < 12; i++) rgb[i] = parsed[i];
    return 0;
}

static inline void hpol_update_state(unsigned char *state, const unsigned char *rgb)
{
    int i;
    for (i = 0; i < 12; i++) state[25 + i] = rgb[i];
}
#endif
