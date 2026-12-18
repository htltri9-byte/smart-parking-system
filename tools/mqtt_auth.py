"""Tài khoản MQTT cho các script trong tools/.

Đọc MQTT_USERNAME, MQTT_PASSWORD từ biến môi trường (broker đã bật xác thực).
Không có biến thì để trống để broker từ chối (không ẩn danh ngầm).
"""
import os


def apply_credentials(client) -> None:
    """Gắn user/password vào client paho trước khi connect."""
    username = os.getenv("MQTT_USERNAME") or None
    password = os.getenv("MQTT_PASSWORD") or None
    if username:
        client.username_pw_set(username, password)
