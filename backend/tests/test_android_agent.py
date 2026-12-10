import unittest

from runner.android_agent import mask_serial, parse_devices


class AndroidAgentParsingTests(unittest.TestCase):
    def test_parses_real_adb_states_without_claiming_readiness(self):
        devices = parse_devices(
            "List of devices attached\n"
            "R58M1234567 device usb:1-2 product:foo model:Pixel_7 transport_id:3\n"
            "emulator-5554 device product:sdk_gphone model:sdk_gphone_x86 transport_id:4\n"
            "ABC unauthorized usb:1-3\n"
            "OFF offline usb:1-4\n"
        )
        self.assertEqual([item["state"] for item in devices], ["device", "device", "unauthorized", "offline"])
        self.assertTrue(all(item["executable"] is False for item in devices))
        self.assertEqual(devices[0]["model"], "Pixel_7")

    def test_masks_serials(self):
        self.assertEqual(mask_serial("R58M1234567"), "R58M••••4567")
        self.assertEqual(mask_serial("short"), "••••")


if __name__ == "__main__":
    unittest.main()
