// SPDX-License-Identifier: GPL-2.0-or-later
/* HP OMEN FourZone lighting only. Does not replace hp_wmi or handle events.
 * Protocol references: pelrun/hp-omen-linux-module, Alez22/omenkey.
 */
#include <linux/acpi.h>
#include <linux/dmi.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/platform_device.h>
#include <linux/slab.h>
#include "protocol.h"

#define HP_GUID "5FB7F034-2C63-45E9-BE91-3D44E2C707E4"
#define STATE_SIZE 128

static DEFINE_MUTEX(frame_lock);
static struct platform_device *lighting;
static bool allow_writes;
module_param(allow_writes, bool, 0600);
MODULE_PARM_DESC(allow_writes, "Enable keyboard color writes (default false)");

struct hp_request {
    __le32 signature;
    __le32 command;
    __le32 type;
    __le32 size;
    u8 data[STATE_SIZE];
};

static int lighting_query(u32 type, u8 *state)
{
    struct hp_request request = {
        .signature = cpu_to_le32(0x55434553),
        .command = cpu_to_le32(0x20009),
        .type = cpu_to_le32(type),
        .size = cpu_to_le32(STATE_SIZE),
    };
    struct acpi_buffer input = { sizeof(request), &request };
    struct acpi_buffer output = { ACPI_ALLOCATE_BUFFER, NULL };
    union acpi_object *object;
    acpi_status status;
    __le32 raw_code;
    u32 firmware_code;
    int ret = -EIO;

    memcpy(request.data, state, STATE_SIZE);
    /* Method 3 requests the 128-byte output form of HP's BIOS method. */
    status = wmi_evaluate_method(HP_GUID, 0, 3, &input, &output);
    object = output.pointer;
    if (ACPI_FAILURE(status) || !object)
        goto out;
    if (object->type != ACPI_TYPE_BUFFER || !object->buffer.pointer ||
        object->buffer.length < 8)
        goto out;
    memcpy(&raw_code, object->buffer.pointer + 4, sizeof(raw_code));
    firmware_code = le32_to_cpu(raw_code);
    if (firmware_code) {
        pr_warn_ratelimited("hpomen_light: firmware rejected lighting query %u (code %u)\n",
                            type, firmware_code);
        ret = -EOPNOTSUPP;
        goto out;
    }
    if (type == 2) {
        /* Never construct a SET from an incomplete firmware state. */
        if (object->buffer.length < 8 + STATE_SIZE) {
            ret = -EPROTO;
            goto out;
        }
        memcpy(state, object->buffer.pointer + 8, STATE_SIZE);
    }
    ret = 0;
out:
    kfree(object);
    return ret;
}

static ssize_t colors_show(struct device *dev, struct device_attribute *attr, char *buf)
{
    u8 state[STATE_SIZE] = { 0 };
    int ret;

    mutex_lock(&frame_lock);
    ret = lighting_query(2, state);
    mutex_unlock(&frame_lock);
    if (ret) return ret;
    return sysfs_emit(buf, "%02X%02X%02X %02X%02X%02X %02X%02X%02X %02X%02X%02X\n",
        state[25], state[26], state[27], state[28], state[29], state[30],
        state[31], state[32], state[33], state[34], state[35], state[36]);
}

static ssize_t colors_store(struct device *dev, struct device_attribute *attr,
                            const char *buf, size_t count)
{
    u8 rgb[12], state[STATE_SIZE] = { 0 };
    int ret;

    if (!allow_writes) return -EPERM;
    if (hpol_parse_frame(buf, count, rgb)) return -EINVAL;
    mutex_lock(&frame_lock);
    ret = lighting_query(2, state);
    if (!ret) {
        hpol_update_state(state, rgb);
        ret = lighting_query(3, state);
    }
    mutex_unlock(&frame_lock);
    return ret ? ret : count;
}
static DEVICE_ATTR_RW(colors);
static struct attribute *lighting_attrs[] = {
    &dev_attr_colors.attr,
    NULL,
};
ATTRIBUTE_GROUPS(lighting);

static int __init hpomen_light_init(void)
{
    u8 state[STATE_SIZE] = { 0 };
    int ret;

    if (!dmi_match(DMI_SYS_VENDOR, "HP") || !wmi_has_guid(HP_GUID))
        return -ENODEV;
    /* Probe reads only, including when allow_writes=1. */
    ret = lighting_query(2, state);
    if (ret) return ret;
    lighting = platform_device_alloc("hpomen_light", -1);
    if (!lighting) return -ENOMEM;
    /* Register attributes before the add uevent, so the udev permissions rule
     * cannot race against creation of the colors file during boot. */
    lighting->dev.groups = lighting_groups;
    ret = platform_device_add(lighting);
    if (ret) platform_device_put(lighting);
    else pr_info("hpomen_light: FourZone interface ready (%s)\n",
                 allow_writes ? "writes enabled" : "read only");
    return ret;
}

static void __exit hpomen_light_exit(void)
{
    platform_device_unregister(lighting);
}
module_init(hpomen_light_init);
module_exit(hpomen_light_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("HP OMEN FourZone keyboard lighting, atomic RGB frames");
MODULE_AUTHOR("HpOmenLight contributors");
