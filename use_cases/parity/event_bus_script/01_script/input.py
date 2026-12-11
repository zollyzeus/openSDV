def on_message(msg_id, data):
    if msg_id == 0x1A0:
        bus.register_can(0x1B0, on_speed_msg)

def on_speed_msg(msg_id, data):
    pass

bus.register_signal("EngineRPM", on_message)
bus.register_timer(500, on_message)
