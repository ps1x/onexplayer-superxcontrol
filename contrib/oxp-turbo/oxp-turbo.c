// SPDX-License-Identifier: GPL-2.0+
/* Super X EC button only. Leave hwmon and fan control to oxpec. */
#include <linux/acpi.h>
#include <linux/dmi.h>
#include <linux/input.h>
#include <linux/module.h>

struct acpi_ec;
extern struct acpi_ec *first_ec;
extern int acpi_ec_add_query_handler(struct acpi_ec *ec, u8 bit,
				     acpi_handle handle, int (*func)(void *), void *data);
extern void acpi_ec_remove_query_handler(struct acpi_ec *ec, u8 bit);

#define TURBO_QUERY 0x49
static acpi_handle method;
static struct input_dev *button;
static bool firmware_action = true;
module_param(firmware_action, bool, 0644);
MODULE_PARM_DESC(firmware_action, "Run the original ACPI _Q49 method");

static bool brightness;
module_param(brightness, bool, 0644);
MODULE_PARM_DESC(brightness, "Redirect built-in volume keys to brightness");

struct turbo_keyboard {
	struct input_handle handle;
	bool redirected[2];
};

static bool turbo_filter(struct input_handle *handle, unsigned int type,
			 unsigned int code, int value)
{
	struct turbo_keyboard *kbd = container_of(handle, struct turbo_keyboard, handle);
	bool up = code == KEY_VOLUMEUP;

	if (type != EV_KEY || (!up && code != KEY_VOLUMEDOWN))
		return false;

	/* Keep repeats and release on the same device if Turbo changes mid-hold. */
	if (value == 1)
		kbd->redirected[up] = READ_ONCE(brightness);
	if (!kbd->redirected[up])
		return false;
	input_event(button, EV_KEY, up ? KEY_BRIGHTNESSUP : KEY_BRIGHTNESSDOWN, value);
	input_sync(button);
	if (!value)
		kbd->redirected[up] = false;
	return true;
}

static int turbo_connect(struct input_handler *handler, struct input_dev *dev,
			 const struct input_device_id *id)
{
	struct turbo_keyboard *kbd;
	int ret;

	if (!dev->phys || strcmp(dev->phys, "isa0060/serio0/input0") ||
	    !test_bit(KEY_VOLUMEDOWN, dev->keybit) || !test_bit(KEY_VOLUMEUP, dev->keybit))
		return -ENODEV;

	kbd = kzalloc(sizeof(*kbd), GFP_KERNEL);
	if (!kbd)
		return -ENOMEM;
	kbd->handle.dev = dev;
	kbd->handle.handler = handler;
	kbd->handle.name = "oxp-turbo";
	ret = input_register_handle(&kbd->handle);
	if (!ret) {
		ret = input_open_device(&kbd->handle);
		if (!ret)
			return 0;
		input_unregister_handle(&kbd->handle);
	}
	kfree(kbd);
	return ret;
}

static void turbo_disconnect(struct input_handle *handle)
{
	struct turbo_keyboard *kbd = container_of(handle, struct turbo_keyboard, handle);

	input_close_device(handle);
	input_unregister_handle(handle);
	input_report_key(button, KEY_BRIGHTNESSDOWN, 0);
	input_report_key(button, KEY_BRIGHTNESSUP, 0);
	input_sync(button);
	kfree(kbd);
}

static const struct input_device_id keyboards[] = {
	{ .flags = INPUT_DEVICE_ID_MATCH_BUS, .bustype = BUS_I8042 },
	{ }
};

static struct input_handler turbo_handler = {
	.name = "oxp-turbo",
	.id_table = keyboards,
	.connect = turbo_connect,
	.disconnect = turbo_disconnect,
	.filter = turbo_filter,
};

static int turbo_pressed(void *data)
{
	if (READ_ONCE(firmware_action))
		acpi_evaluate_object(method, NULL, NULL, NULL);

	input_report_key(button, KEY_PROG1, 1);
	input_sync(button);
	input_report_key(button, KEY_PROG1, 0);
	input_sync(button);
	return 0;
}

static int __init turbo_init(void)
{
	int ret;

	if (!first_ec || !dmi_match(DMI_BOARD_VENDOR, "ONE-NETBOOK") ||
	    !dmi_match(DMI_BOARD_NAME, "ONEXPLAYER SUPER X"))
		return -ENODEV;

	if (ACPI_FAILURE(acpi_get_handle(NULL, "\\_SB.PCI0.SBRG.EC0._Q49", &method)))
		return -ENODEV;

	button = input_allocate_device();
	if (!button)
		return -ENOMEM;
	button->name = "OneXPlayer Super X Turbo Button";
	button->phys = "oxp-turbo/input0";
	button->id.bustype = BUS_HOST;
	input_set_capability(button, EV_KEY, KEY_PROG1);
	input_set_capability(button, EV_KEY, KEY_BRIGHTNESSDOWN);
	input_set_capability(button, EV_KEY, KEY_BRIGHTNESSUP);
	ret = input_register_device(button);
	if (ret) {
		input_free_device(button);
		return ret;
	}

	ret = input_register_handler(&turbo_handler);
	if (!ret) {
		ret = acpi_ec_add_query_handler(first_ec, TURBO_QUERY, NULL, turbo_pressed, NULL);
		if (ret)
			input_unregister_handler(&turbo_handler);
	}
	if (ret)
		input_unregister_device(button);
	return ret;
}

static void __exit turbo_exit(void)
{
	acpi_ec_remove_query_handler(first_ec, TURBO_QUERY);
	input_unregister_handler(&turbo_handler);
	input_unregister_device(button);
}

module_init(turbo_init);
module_exit(turbo_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("OneXPlayer Super X Turbo button input");
