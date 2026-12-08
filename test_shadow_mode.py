import asyncio
import os
import types
import unittest
from unittest.mock import AsyncMock, patch

os.environ["AUTO_REPLY_ENABLED"] = "false"

import telegram_router as tr
import main as backend_main


class TestShadowModeAllChannels(unittest.TestCase):
    def test_shadow_always_on_independent_of_bot_mode(self):
        self.assertTrue(backend_main.SHADOW_CAPTURE_ALWAYS_ON)
        tr.memory_store["GLOBAL_BOT_MODE"] = "off"
        self.assertFalse(tr.is_auto_reply_enabled("telegram_12345"))
        tr.memory_store["GLOBAL_BOT_MODE"] = "auto"
        self.assertTrue(tr.is_auto_reply_enabled("telegram_12345"))
        tr.memory_store["telegram_12345_mode"] = "manual"
        self.assertFalse(tr.is_auto_reply_enabled("telegram_12345"))
        tr.memory_store.pop("telegram_12345_mode", None)
        tr.memory_store["GLOBAL_BOT_MODE"] = "off"

    def test_telegram_business_two_way_logging_without_reply(self):
        logged = []

        def fake_log(uid, platform, role, content, customer_id=None):
            logged.append((uid, platform, role, content))

        fake_chat = types.SimpleNamespace(id=777001, type="private", first_name="Ivan", last_name="Test", username="ivantest")
        fake_customer_user = types.SimpleNamespace(id=777001)
        fake_staff_user = types.SimpleNamespace(id=999000)  # khác chat.id -> nhân viên gửi

        # 1. Khách nhắn qua Telegram Business
        msg_in = types.SimpleNamespace(
            text="Xin giá 90D Bờ Y",
            chat=fake_chat,
            from_user=fake_customer_user,
            business_connection_id="bc_1",
            reply_to_message=None,
        )
        upd_in = types.SimpleNamespace(
            effective_chat=fake_chat,
            effective_user=fake_customer_user,
            message=None,
            business_message=msg_in,
            edited_business_message=None,
        )

        # 2. Nhân viên trả lời thủ công qua Telegram Business
        msg_out = types.SimpleNamespace(
            text="Dạ 3.400.000đ trọn gói ạ",
            chat=fake_chat,
            from_user=fake_staff_user,
            business_connection_id="bc_1",
            reply_to_message=None,
        )
        upd_out = types.SimpleNamespace(
            effective_chat=fake_chat,
            effective_user=fake_staff_user,
            message=None,
            business_message=msg_out,
            edited_business_message=None,
        )

        tr.memory_store["GLOBAL_BOT_MODE"] = "off"
        with patch.object(tr, "log_message", side_effect=fake_log), \
             patch.object(tr.customer_memory, "get_or_create_customer", return_value={"customer_id": 42}), \
             patch.object(tr, "process_customer_text_message", new=AsyncMock()) as mock_ai:
            asyncio.run(tr.handle_text(upd_in, None))
            asyncio.run(tr.handle_text(upd_out, None))
            mock_ai.assert_not_called()

        self.assertEqual(logged, [
            ("777001", "Telegram", "user", "Xin giá 90D Bờ Y"),
            ("777001", "Telegram", "staff", "Dạ 3.400.000đ trọn gói ạ"),
        ])

    def test_meta_and_zalo_staff_echo_logging_and_dedup(self):
        logged = []

        def fake_log(uid, platform, role, content, customer_id=None, session_id=None):
            logged.append((uid, platform, role, content, session_id))

        backend_main.memory_store.pop("fb_555", None)
        backend_main.memory_store.pop("zalo_888", None)

        with patch.object(backend_main, "log_message", side_effect=fake_log), \
             patch.object(backend_main.customer_memory, "get_or_create_customer", return_value={"customer_id": 99}):
            # Meta staff echo
            backend_main.record_omnichannel_staff_reply("Facebook", "555", "Dạ em gửi lịch xe tối nay", "fb_555")
            # Gửi trùng nội dung ngay sau đó -> phải bỏ qua chống trùng
            backend_main.record_omnichannel_staff_reply("Facebook", "555", "Dạ em gửi lịch xe tối nay", "fb_555")
            # Zalo OA staff reply (oa_send_text)
            backend_main.record_omnichannel_staff_reply("Zalo", "888", "Anh gửi ảnh hộ chiếu giúp em nhé", "zalo_888")

        self.assertEqual(logged, [
            ("555", "Facebook", "staff", "Dạ em gửi lịch xe tối nay", "fb_555"),
            ("888", "Zalo", "staff", "Anh gửi ảnh hộ chiếu giúp em nhé", "zalo_888"),
        ])

    def test_group_seatmap_isolation_blocks_ops_and_thu_topic(self):
        orig_bus = tr.BUS_GROUP_CHAT_ID
        orig_admin = tr.ADMIN_GROUP_CHAT_ID
        orig_admin_tid = tr.ADMIN_GROUP_TOPIC_ID
        try:
            tr.BUS_GROUP_CHAT_ID = "-1002646043809"
            tr.ADMIN_GROUP_CHAT_ID = "-1003887071472"
            tr.ADMIN_GROUP_TOPIC_ID = "3315"

            # Nhóm vận hành/tài chính (Easy Trip & Visa Operation - Thu 3315, Marketing 6) -> PHẢI CHẶN
            self.assertFalse(tr.is_allowed_bus_group("-1003887071472", 3315))
            self.assertFalse(tr.is_allowed_bus_group("-1003887071472", 6))
            # Nhóm lạ -> PHẢI CHẶN
            self.assertFalse(tr.is_allowed_bus_group("-1009999999999", 1))
            # Đúng nhóm xe buýt -> CHO PHÉP
            self.assertTrue(tr.is_allowed_bus_group("-1002646043809", 123))

            # Gửi ảnh bill vào topic Thu (-1003887071472 / 3315) -> bot im lặng tuyệt đối
            reply_mock = AsyncMock()
            get_file_mock = AsyncMock()
            fake_photo = types.SimpleNamespace(file_id="bill_123", get_file=get_file_mock)
            fake_chat = types.SimpleNamespace(id=-1003887071472, type="supergroup")
            fake_msg = types.SimpleNamespace(
                message_id=999,
                chat=fake_chat,
                message_thread_id=3315,
                photo=[fake_photo],
                document=None,
                caption="",
                reply_to_message=None,
                reply_text=reply_mock,
            )
            fake_update = types.SimpleNamespace(
                effective_chat=fake_chat,
                effective_message=fake_msg,
                message=fake_msg,
                business_message=None,
            )

            tr.latest_seat_maps.clear()
            asyncio.run(tr.handle_photo(fake_update, None))
            reply_mock.assert_not_called()
            get_file_mock.assert_not_called()
            self.assertEqual(tr.latest_seat_maps, {})
        finally:
            tr.BUS_GROUP_CHAT_ID = orig_bus
            tr.ADMIN_GROUP_CHAT_ID = orig_admin
            tr.ADMIN_GROUP_TOPIC_ID = orig_admin_tid


if __name__ == "__main__":
    unittest.main()
