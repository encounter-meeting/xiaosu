import dingtalk_stream

from im_worker import (
    XiaosuChatbotHandler,
    _callback_message_id,
    register_handlers,
)


def test_register_handlers_routes_chatbot_topic_as_callback():
    client = dingtalk_stream.DingTalkStreamClient(
        dingtalk_stream.Credential("test-client-id", "test-client-secret")
    )

    register_handlers(client)

    assert dingtalk_stream.ChatbotMessage.TOPIC in client.callback_handler_map
    assert isinstance(
        client.callback_handler_map[dingtalk_stream.ChatbotMessage.TOPIC],
        XiaosuChatbotHandler,
    )
    assert client._is_event_required is False


def test_callback_message_id_reads_sdk_headers_object():
    callback = dingtalk_stream.CallbackMessage()
    callback.headers.message_id = "callback-message-123"

    assert _callback_message_id(callback) == "callback-message-123"
