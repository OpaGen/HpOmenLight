#include <assert.h>
#include <string.h>
#include "../driver/protocol.h"

int main(void)
{
    unsigned char rgb[12], state[128], before[128];
    memset(rgb, 0xAA, sizeof(rgb));
    assert(hpol_parse_frame("FF0000 00ff00 0000FF FFFFFF\n", 28, rgb) == 0);
    assert(rgb[0] == 255 && rgb[1] == 0 && rgb[4] == 255 && rgb[8] == 255);
    assert(rgb[9] == 255 && rgb[10] == 255 && rgb[11] == 255);
    memset(rgb, 0xAA, sizeof(rgb));
    assert(hpol_parse_frame("FF0000 00FF00 0000FF FFFFFG\n", 28, rgb) != 0);
    for (int i = 0; i < 12; i++) assert(rgb[i] == 0xAA);
    assert(hpol_parse_frame("FF0000 00FF00 0000FF", 20, rgb) != 0);
    assert(hpol_parse_frame("FF0000x00FF00 0000FF FFFFFF", 27, rgb) != 0);
    assert(hpol_parse_frame("FF0000 00FF00 0000FF FFFFFF!", 28, rgb) != 0);
    assert(hpol_parse_frame("FF0000 00FF00 0000FF FFFFFF", 27, rgb) == 0);
    for (int i = 0; i < 128; i++) state[i] = (unsigned char)i;
    memcpy(before, state, 128);
    hpol_update_state(state, rgb);
    assert(memcmp(state + 25, rgb, 12) == 0);
    assert(memcmp(state, before, 25) == 0);
    assert(memcmp(state + 37, before + 37, 91) == 0);
    return 0;
}
